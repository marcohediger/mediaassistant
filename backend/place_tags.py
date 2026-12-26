"""Where a photo was taken, as its own job knows it — and place tags that say
something else.

A tag's name does not tell a place from a word: "Wald" (forest), "Stadt"
(town) and "Zug" (train) are Swiss towns or quarters and everyday words the
AI writes as content tags. Until 3.11.8 "Schreibweisen zusammenführen" took a flat tag for
a place as soon as one node of the places tree bore its name, and moved every
photo with it (live, 2026-11-03: 4595 photos with "Wald" into
"03 Orte/Schweiz/Wald", 945 with "Stadt" into a quarter of that name). What
decides now is the photo: the place its job found from the coordinates
(IA-03). A photo without one keeps the flat word.

``own_places``  the places and words of photos, by asset id — used by the merge
                tool (routers/tools.py) and by the repair below.
``scan``        the repair's preview: photos below a place node their own
                place contradicts, where MediaAssistant had written the word.
``repair``      takes the wrong node off and puts the word back as a flat tag:
                first the word, then the node, so no photo loses a keyword.

Reads and writes tags in Immich only. The jobs stay as they are: they still
hold the word (``immich_tags_written``), which is what the repair goes by.
"""
import asyncio
import json
from dataclasses import dataclass

from sqlalchemy import func, select

import content_language
import tag_groups as tg
from database import async_session
from system_logger import log_info, log_warning

PLACE_ROOTS = tuple(dict.fromkeys(lang.roots[2] for lang in content_language.LANGUAGES.values()))
LOOKUP = 500          # asset ids per query
READ_JOBS = 2000      # jobs per query of the full pass
# Photos per request to Immich. Live needed more than 60 s for 200 (it writes
# a sidecar per photo), so every request of the merge ran into its timeout.
CHUNK = 50
SAMPLES = 3
SETTLE_ROUNDS = 10   # ends as soon as a round finds nothing to correct
# The kinds of a repair row, in the order shown.
REASONS = ("word", "elsewhere", "no_place", "unknown")


def is_place_path(value: str) -> bool:
    return value.startswith(tuple(f"{root}/" for root in PLACE_ROOTS))


def levels(value: str) -> tuple:
    """The levels of a place path below its root, without case — the root's
    language does not matter."""
    return tuple(part.casefold() for part in value.split("/")[1:])


def leaf(value: str) -> str:
    return value.rsplit("/", 1)[-1]


@dataclass
class Own:
    """What the jobs of one photo know of it."""
    key: str             # debug key, for the preview
    places: set          # levels() of its place(s); empty without coordinates
    names: set           # country, state, city, suburb, without case
    words: set           # flat words MediaAssistant wrote for it, without case
    shown: str = ""      # its place, readable

    def within(self, node: str) -> bool:
        """The photo was taken in this node of the places tree."""
        at = levels(node)
        return any(p[:len(at)] == at for p in self.places)

    def contradicts(self, node: str) -> bool:
        """The photo has a place, and it is not in this node. A place that
        bears the node's name itself speaks against it only within the same
        country ("Thun/Dorf" for a photo in "Spiez/Dorf"): elsewhere the
        names may just be in another language."""
        if not self.places or self.within(node):
            return False
        return leaf(node).casefold() not in self.names or any(p[:1] == levels(node)[:1] for p in self.places)

    def merge(self, other: "Own") -> None:
        """A second job of the same asset: either one's place counts."""
        self.places |= other.places
        self.names |= other.names
        self.words |= other.words
        self.shown = self.shown or other.shown


def _load(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def _own(key, geo, ai_tags, written, keywords) -> Own:
    geo = _load(geo) if geo else None
    geo = geo if isinstance(geo, dict) else {}
    places, names, words, shown = set(), set(), set(), ""
    for lang in content_language.LANGUAGES.values():
        path = tg.place_path(geo, lang)
        if path and "/" in path:
            places.add(levels(path))
            shown = shown or path.split("/", 1)[1]
    names.update(str(geo[f]).casefold() for f in ("country", "state", "city", "suburb") if geo.get(f))
    for values in (_load(written), _load(keywords), _load(ai_tags)):
        for value in values if isinstance(values, list) else ():
            if not isinstance(value, str) or not value:
                continue
            if is_place_path(value):
                # A place MediaAssistant wrote itself (a donor's place taken
                # over with its GPS, geocoding before the last run).
                places.add(levels(value))
                shown = shown or value.split("/", 1)[1]
            elif not tg.is_grouped(value):
                words.add(tg.level(value).casefold())
    return Own(key=key, places=places, names=names, words=words, shown=shown)


def _columns():
    from models import Job
    get = lambda path: func.json_extract(Job.step_result, path)  # noqa: E731
    return (Job.immich_asset_id, Job.debug_key, get('$."IA-03"'), get('$."IA-05".tags'),
            get('$."IA-08".immich_tags_written'), get('$."IA-07".keywords_written'))


def _add(out: dict, row) -> None:
    asset, key, geo, ai_tags, written, keywords = row
    own = _own(key, geo, ai_tags, written, keywords)
    if asset in out:
        out[asset].merge(own)
    else:
        out[asset] = own


async def own_places(asset_ids) -> dict[str, Own]:
    """asset id -> what its jobs know; an asset without a job is missing."""
    from models import Job
    out: dict[str, Own] = {}
    ids = sorted(set(asset_ids))
    for start in range(0, len(ids), LOOKUP):
        async with async_session() as session:
            rows = (await session.execute(select(*_columns()).where(
                Job.immich_asset_id.in_(ids[start:start + LOOKUP]),
                Job.status.not_in(("deleted", "duplicate"))).order_by(Job.id))).all()
        for row in rows:
            _add(out, row)
    return out


async def _photos_with_words(names: set, *, progress, cancelled) -> dict[str, Own]:
    """The photos of finished jobs that got one of these words (without case)."""
    from models import Job
    out: dict[str, Own] = {}
    async with async_session() as session:
        last = (await session.execute(select(func.max(Job.id)))).scalar() or 0
    for start in range(0, last + 1, READ_JOBS):
        if cancelled():
            break
        async with async_session() as session:
            rows = (await session.execute(select(*_columns()).where(
                Job.id > start, Job.id <= start + READ_JOBS, Job.status.in_(("done", "review")),
                Job.immich_asset_id.is_not(None)))).all()
        for row in rows:
            _add(out, row)
        # Only what can matter stays in memory.
        for asset in [a for a in {r[0] for r in rows} if not out[a].words & names]:
            del out[asset]
        progress(min(start + READ_JOBS, last), last)
    return out


async def _tagged_directly(node: dict, photos: set, tags: list[dict]) -> set:
    """Those of `photos` that carry the node itself: a search for a tag also
    finds the photos of the levels below it (measured)."""
    from immich_client import get_asset_info, list_tag_assets
    children = [t for t in tags if t.get("parentId") == node["id"]]
    if not children or not photos:
        return photos
    if len(children) <= len(photos):
        below: set = set()
        for child in children:
            below |= set(await list_tag_assets(child["id"]))
        return photos - below
    sem = asyncio.Semaphore(4)

    async def carries(asset):
        async with sem:
            info = await get_asset_info(asset) or {}
        return any((t or {}).get("id") == node["id"] for t in info.get("tags") or [])
    ids = sorted(photos)
    return {a for a, yes in zip(ids, await asyncio.gather(*(carries(a) for a in ids))) if yes}


async def scan(*, phase=lambda *_a: None, progress=lambda *_a: None, cancelled=lambda: False,
               restrict=None) -> dict:
    """The preview: one row per node and reason. `restrict(node value)` limits
    the look to some nodes (a test's own).

    word       the photo's place is another one, and MediaAssistant had
               written the word as a flat tag: the node is wrong
    elsewhere  another place as well, but the word is not among the photo's
               own (it was merged from another spelling or language, or the
               user set the node)
    no_place   the word was MediaAssistant's, the photo has no coordinates
    unknown    neither: no coordinates and no such word, or no job

    `word` is ticked. `elsewhere` and `no_place` are ticked where the word
    is an everyday one: more photos with the word taken elsewhere than photos
    really taken in the node. `unknown` never is."""
    from immich_client import list_tag_assets, list_tags
    phase("reading_immich_tags")
    progress(0, 0)
    tags = await list_tags()
    nodes = {str(t.get("value") or ""): t for t in tags if is_place_path(str(t.get("value") or ""))}
    if restrict is not None:
        nodes = {v: t for v, t in nodes.items() if restrict(v)}
    by_name: dict[str, list[str]] = {}
    for value in nodes:
        by_name.setdefault(leaf(value).casefold(), []).append(value)
    # A flat tag that is there already is used as it is written.
    flat = {str(t.get("value") or "").casefold(): str(t.get("value")) for t in tags
            if not t.get("parentId") and t.get("value")}

    phase("places_reading_jobs")
    known = await _photos_with_words(set(by_name), progress=progress, cancelled=cancelled)
    suspects: dict[str, set] = {}
    for asset, own in known.items():
        for word in own.words & by_name.keys():
            for node in by_name[word]:
                if own.contradicts(node) or not own.places:
                    suspects.setdefault(node, set()).add(asset)

    phase("places_checking")
    progress(0, len(suspects))
    rows, photos = [], []
    for done, node in enumerate(sorted(suspects), 1):
        if cancelled():
            break
        listed = set(await list_tag_assets(nodes[node]["id"]))
        found = listed & suspects[node]
        if found:
            # Every job of these photos, whatever its status: one that knows
            # the place is enough to leave the photo alone.
            own = await own_places(listed)
            word = leaf(node).casefold()
            groups: dict[str, set] = {r: set() for r in REASONS}
            here = 0
            for asset in listed:
                o = own.get(asset)
                if o is not None and o.within(node):
                    here += 1
                elif o is not None and o.contradicts(node):
                    groups["word" if word in o.words else "elsewhere"].add(asset)
                elif o is not None and not o.places and word in o.words:
                    groups["no_place"].add(asset)
                elif o is None or not o.places:
                    groups["unknown"].add(asset)
            if not groups["word"]:
                # Nothing speaks against the node: only MediaAssistant's own
                # words without coordinates are worth a question.
                groups["elsewhere"], groups["unknown"] = set(), set()
            direct = await _tagged_directly(nodes[node], set().union(*groups.values()), tags)
            groups = {r: g & direct for r, g in groups.items()}
            everyday = len(groups["word"]) > here
            for reason in REASONS:
                group = groups[reason]
                if not group:
                    continue
                samples = sorted((own[a].key, own[a].shown) for a in group if a in own)[:SAMPLES]
                # The word goes back only to a photo whose own place does not
                # bear it: "Bern" for a photo of Thun was the canton.
                back = {a: a not in own or word not in own[a].names for a in group}
                rows.append({"id": len(rows), "node": node, "word": flat.get(word) or leaf(node), "reason": reason,
                             "photos": len(group), "only_remove": len(group) - sum(back.values()), "here": here,
                             "selected": reason == "word" or (everyday and reason in ("elsewhere", "no_place")),
                             "samples": [{"key": k, "place": p} for k, p in samples]})
                photos.append(back)
        progress(done, len(suspects))
    order = sorted(rows, key=lambda r: (-max(x["photos"] for x in rows if x["node"] == r["node"]), r["node"],
                                        REASONS.index(r["reason"])))
    return {"items": order, "photos": photos, "nodes": {r["node"]: nodes[r["node"]]["id"] for r in rows},
            "cancelled": cancelled()}


async def settle(adds: dict[str, set], drops: dict[str, set], gone=(), *, wait_s: float = 120) -> int:
    """Look again once Immich's queues are idle: after a tag change it writes
    the photo's sidecar and reads it back, and under load an old tag returns
    or a new one is lost (measured on 3.x). `adds`: tag -> photos that must
    carry it, `drops`: tag -> photos that must not, `gone`: tags that were
    deleted. Returns how many assignments it corrected; raises when Immich
    still loses some after the last round, so that nothing goes missing
    unnoticed."""
    from immich_client import delete_tag, ensure_tag_path, list_tag_assets, list_tags, tag_assets, untag_assets, \
        wait_queues_idle
    total = 0
    for _round in range(SETTLE_ROUNDS):
        await wait_queues_idle(timeout=wait_s)
        tags = {str(t.get("value") or ""): t for t in await list_tags()}
        fixed = 0
        for value, photos in adds.items():
            if not photos:
                continue
            node = tags.get(value) or await ensure_tag_path(value)
            missing = sorted(photos - set(await list_tag_assets(node["id"])))
            for start in range(0, len(missing), CHUNK):
                await tag_assets(node["id"], missing[start:start + CHUNK])
            fixed += len(missing)
        for value, photos in drops.items():
            if value not in tags or not photos:
                continue
            listed = set(await list_tag_assets(tags[value]["id"]))
            back = sorted(await _tagged_directly(tags[value], listed & photos, list(tags.values())))
            for start in range(0, len(back), CHUNK):
                await untag_assets(tags[value]["id"], back[start:start + CHUNK])
            fixed += len(back)
            if value in gone and not listed - photos:
                await delete_tag(tags[value]["id"])
        if not fixed:
            return total
        total += fixed
        await log_info("tools", f"Orts-Tags: Immich hat {fixed} Zuordnungen zurückgesetzt, korrigiert")
    raise RuntimeError(f"Immich setzt {fixed} Zuordnungen immer wieder zurück ({SETTLE_ROUNDS} Versuche)")


async def repair(found: dict, chosen: set[int], *, phase=lambda *_a, **_k: None, progress=lambda *_a: None,
                 cancelled=lambda: False, call=None) -> dict:
    """Carry out the chosen rows of a preview (`found`, as `scan` returned
    it). Per portion of photos first the word, then the node: a photo never
    has neither, and a run that stops in between is found again by the next
    preview. `call(label, factory)` wraps every request to Immich (the second
    try after a timeout, routers/tools._retry_once)."""
    from immich_client import ensure_tag_path, tag_assets, untag_assets

    async def direct(_label, factory):
        return await factory()
    call = call or direct
    rows = [r for r in found["items"] if r["id"] in chosen]
    total = sum(r["photos"] for r in rows)
    done, failed, last_error, results = 0, 0, "", []
    adds: dict[str, set] = {}
    drops: dict[str, set] = {}
    progress(0, total)
    for row in rows:
        if cancelled():
            break
        node, word, photos = row["node"], row["word"], found["photos"][row["id"]]
        node_id, ids = found["nodes"][node], sorted(photos)
        phase("places_repairing", name=node)
        await log_info("tools", f"Falscher Ort „{node}“ wird von {len(ids)} Bildern entfernt",
                       f"„{word}“ wird wieder normales Tag; Grund {row['reason']}, Tag-ID {node_id}")
        changed = 0
        try:
            word_id = (await call(f"„{word}“ anlegen", lambda: ensure_tag_path(word)))["id"] \
                if any(photos.values()) else None
            for start in range(0, len(ids), CHUNK):
                if cancelled():
                    break
                chunk = ids[start:start + CHUNK]
                back = [a for a in chunk if photos[a]]
                if back:
                    await call(f"„{word}“ setzen", lambda b=back: tag_assets(word_id, b))
                    adds.setdefault(word, set()).update(back)
                await call(f"„{node}“ entfernen", lambda c=chunk: untag_assets(node_id, c))
                drops.setdefault(node, set()).update(chunk)
                changed += len(chunk)
                done += len(chunk)
                progress(done, total)
        except Exception as exc:
            left = len(ids) - changed
            failed += left
            last_error = f"{type(exc).__name__}: {exc}"[:200]
            await log_warning("tools", f"Falscher Ort „{node}“: {left} Bilder nicht korrigiert", last_error)
        await log_info("tools", f"Falscher Ort „{node}“ von {changed} Bildern entfernt",
                       f"„{word}“ wieder als normales Tag gesetzt" + (", abgebrochen" if cancelled() else ""))
        results.append({"node": node, "word": word, "photos": changed, "failed": len(ids) - changed})
    repaired = 0
    if drops:
        phase("merge_verifying")
        progress(0, 0)
        try:
            repaired = await settle(adds, drops, wait_s=900)
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"[:200]
            await log_warning("tools", "Falsche Orte: Nachkontrolle in Immich fehlgeschlagen", last_error)
    return {"photos": done, "failed": failed, "error": last_error, "rows": results, "repaired": repaired,
            "cancelled": cancelled()}
