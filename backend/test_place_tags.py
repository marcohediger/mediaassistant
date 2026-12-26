"""The tool "Falsche Orte korrigieren" (place_tags.py, routers/tools.py)
against the real dev Immich.

    docker exec mediaassistant-dev python /app/test_place_tags.py [K V A X]

Up to 3.11.8 "Schreibweisen zusammenführen" moved an everyday word into the
places tree when a place had the same name (live: 4595 photos with "Wald"
into "03 Orte/Schweiz/Wald"). The state it left is built here with real
photos and tags; the jobs carry the place and the words as on live.

K  Rules without Immich: within, contradicts, a second job, the root's language.
V  Preview through the page's route: one row per node and reason, what is
   ticked, photos really taken there stay out, a photo on a lower level is
   not counted for the level above, a place named like the own canton.
A  Correcting through the page's route: the wrong node goes, the word comes
   back, the right place, the photos taken there and the unticked rows stay;
   a second preview finds only those; Immich reads its sidecar again and
   nothing returns.
X  Cancelled half way: every photo has the word or the node, the next
   preview finds the rest; an answer that comes too late costs nothing; the
   routes refuse a run without a preview and ids that were never shown.

Photos, tags and jobs of the test are deleted again.
"""
import asyncio
import os
import shutil
import sys
import time

sys.path.insert(0, "/app")
os.environ.setdefault("DATABASE_PATH", "/app/data/mediaassistant.db")

import httpx

import database
import place_tags as pt

APP = "http://localhost:8000"
TS = int(time.time())
SANDBOX = f"/app/data/__place_tags_{TS}"
LAND, TOWN, WOOD, TRAIN, CANTON = f"Prüfland{TS}", f"Stadtort{TS}", f"Wald{TS}", f"Zug{TS}", f"Kanton{TS}"
PASS, FAIL = [], []
ASSETS: dict[str, str] = {}
JOBS: list[int] = []
ROOT = ""


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f" -- {detail}" if detail and not cond else ""))


def place(city, suburb="", state=CANTON):
    return {"country": LAND, "state": state, "city": city, "suburb": suburb}


def node(*parts):
    return "/".join((ROOT, LAND, *parts))


async def immich():
    from immich_client import get_immich_config
    return await get_immich_config()


async def upload(name: str) -> str:
    from PIL import Image
    path = f"{SANDBOX}/{name}.jpg"
    Image.frombytes("RGB", (48, 32), os.urandom(48 * 32 * 3)).save(path, "JPEG")
    url, key = await immich()
    async with httpx.AsyncClient(timeout=60) as c:
        with open(path, "rb") as f:
            r = await c.post(f"{url}/api/assets", headers={"x-api-key": key},
                             data={"deviceAssetId": f"places-{TS}-{name}", "deviceId": "MA-Place-Test",
                                   "fileCreatedAt": "2025-06-15T10:00:00Z", "fileModifiedAt": "2025-06-15T10:00:00Z"},
                             files={"assetData": (os.path.basename(path), f)})
    ASSETS[name] = r.json()["id"]
    return ASSETS[name]


async def job(name: str, geo=None, words=(), suffix="") -> None:
    """The finished job of a photo: its place, the words MediaAssistant wrote."""
    from datetime import datetime
    from models import Job
    from test_support.seed import seed_results
    key = f"PLACES-{TS}-{name}{suffix}"
    async with database.async_session() as s:
        j = Job(filename=f"{key}.jpg", original_path=f"{SANDBOX}/jobs/{key}.jpg", debug_key=key, status="done",
                target_path=f"immich:{ASSETS[name]}", immich_asset_id=ASSETS[name], use_immich=True,
                completed_at=datetime.now())
        s.add(j)
        own = [f"{ROOT}/" + "/".join(p for p in (geo["country"], geo["city"], geo["suburb"]) if p)] if geo else []
        await seed_results(s, j, {
            "IA-03": {**geo, "provider": "test"} if geo else {"status": "skipped", "reason": "no GPS"},
            "IA-05": {"type": "Persönliches Foto", "tags": list(words)},
            "IA-08": {"immich_tags_written": [*words, *own]}})
        await s.commit()
        JOBS.append(j.id)


async def tag(value: str, *names) -> None:
    from immich_client import ensure_tag_path, tag_assets
    leaf = await ensure_tag_path(value)
    if names:
        await tag_assets(leaf["id"], [ASSETS[n] for n in names])


async def tags_of(name: str) -> set:
    url, key = await immich()
    async with httpx.AsyncClient(timeout=30) as c:
        info = (await c.get(f"{url}/api/assets/{ASSETS[name]}", headers={"x-api-key": key})).json()
    return {t["value"] for t in info.get("tags") or []}


async def settled():
    from immich_client import wait_queues_idle
    await wait_queues_idle()
    await asyncio.sleep(3)


async def run(c, action: str, **data) -> dict:
    """What the page does: start the task, follow it to its end."""
    r = await c.post(f"{APP}/tools/places/{action}", data=data)
    if r.status_code != 200 or not r.json().get("ok"):
        return {"refused": r.status_code, "text": r.text[:200]}
    while True:
        p = (await c.get(f"{APP}/api/jobs/cleanup-status")).json()
        if not p.get("running"):
            return p.get("result") or {"error": p.get("error")}
        await asyncio.sleep(0.5)


def mine(result: dict) -> list[dict]:
    return [r for r in result.get("items") or [] if LAND in r["node"]]


def row(rows, value, reason):
    return next((r for r in rows if r["node"] == value and r["reason"] == reason), None)


def part_k():
    print("\n-- K: rules --")
    lang = "03 Orte/Schweiz"
    own = pt._own("K", {"country": "Schweiz", "state": "Bern", "city": "Thun", "suburb": ""},
                  ["Wald", "Teich"], ["Wald", "03 Orte/Schweiz/Thun"], None)
    check("K-01 a photo is within its own place and the levels above", own.within(f"{lang}/Thun") and own.within(lang))
    check("K-02 the root's language does not matter", own.within("03 Places/Schweiz/Thun"))
    check("K-03 not within a level below or beside it",
          not own.within(f"{lang}/Thun/Stadt") and not own.within(f"{lang}/Wald"))
    check("K-04 its place speaks against the node of a word", own.contradicts(f"{lang}/Wald"))
    check("K-05 and against the town named like its canton", own.contradicts(f"{lang}/Bern"))
    check("K-06 the same name in another country may be a translation: no contradiction",
          not own.contradicts("03 Places/Switzerland/Thun"))
    bare = pt._own("K2", {"status": "skipped", "reason": "no GPS"}, ["Wald"], None, None)
    check("K-07 without coordinates nothing is contradicted, the word is known",
          not bare.places and not bare.contradicts(f"{lang}/Wald") and "wald" in bare.words)
    bare.merge(own)
    check("K-08 a second job of the photo that knows the place counts", bare.within(f"{lang}/Thun"))
    check("K-09 a broken value in the job is no place", not pt._own("K3", "{kaputt", '["a"', 5, None).places)


async def setup():
    global ROOT
    import content_language
    ROOT = (await content_language.current()).roots[2]
    os.makedirs(SANDBOX, exist_ok=True)
    names = ("wood1", "wood2", "there", "noplace", "forest", "nojob", "canton", "quarter", "train", "zug1", "zug2",
             "zugbare", "shared")
    for start in range(0, len(names), 4):
        await asyncio.gather(*(upload(n) for n in names[start:start + 4]))
    await job("wood1", place(TOWN), [WOOD, "Teich"])
    await job("wood2", place(TOWN), [WOOD])
    await job("there", place(WOOD))
    await job("noplace", None, [WOOD])
    await job("forest", place(TOWN), [f"Forest{TS}"])
    await job("canton", place(TOWN), [CANTON])
    await job("quarter", place(TOWN), [WOOD])
    await job("train", place(TOWN), [TRAIN])
    await job("zug1", place(TRAIN))
    await job("zug2", place(TRAIN))
    await job("zugbare", None, [TRAIN])
    await job("shared", None, [WOOD])
    await job("shared", place(WOOD), [WOOD], suffix="b")
    await settled()
    # As the merge left it: the wrong node on the photo, the flat word gone.
    # Immich reads the sidecar back after a tag write, and a second write in
    # between can get lost: look again until every photo has its state.
    state = {node(TOWN): ("wood1", "wood2", "forest", "canton", "quarter", "train"),
             node(WOOD): ("wood1", "wood2", "there", "noplace", "forest", "nojob", "shared"),
             node(CANTON): ("canton",), node(WOOD, "Quartier"): ("quarter",),
             node(TRAIN): ("train", "zug1", "zug2", "zugbare")}
    todo = state
    for attempt in range(6):
        for value, photos in todo.items():
            await tag(value, *photos)
        await settled()
        have = {n: await tags_of(n) for n in names}
        todo = {v: lost for v, photos in state.items() if (lost := [n for n in photos if v not in have[n]])}
        if not todo:
            return
        print(f"     (setup, round {attempt + 1}: Immich lost {todo})")
    raise RuntimeError(f"setup: Immich does not keep {todo}")


async def part_v(c):
    print("\n-- V: preview --")
    before = {n: await tags_of(n) for n in ASSETS}
    began = time.monotonic()
    result = await run(c, "scan")
    rows = mine(result)
    print(f"     ({time.monotonic() - began:.1f} s, {len(result.get('items') or [])} rows on dev, {len(rows)} of the test)")
    r = row(rows, node(WOOD), "word")
    check("V-01 word: the two photos taken elsewhere, ticked, back to the flat word",
          r and r["photos"] == 2 and r["selected"] and r["word"] == WOOD and r["only_remove"] == 0, f"{r}")
    check("V-02 the photos really taken there are counted, not proposed (a second job knows the place)",
          r and r["here"] == 2, f"{r}")
    check("V-03 a sample names the job and its right place",
          r and {"key": f"PLACES-{TS}-wood1", "place": f"{LAND}/{TOWN}"} in r["samples"], f"{r and r['samples']}")
    r = row(rows, node(WOOD), "elsewhere")
    check("V-04 elsewhere: a word merged from another language, a row of its own", r and r["photos"] == 1, f"{r}")
    r = row(rows, node(WOOD), "no_place")
    check("V-05 no coordinates, the word was MediaAssistant's: a row of its own", r and r["photos"] == 1, f"{r}")
    r = row(rows, node(WOOD), "unknown")
    check("V-06 no job: shown, never ticked", r and r["photos"] == 1 and not r["selected"], f"{r}")
    r = row(rows, node(CANTON), "word")
    check("V-07 a town named like the photo's canton: only the wrong place goes",
          r and r["photos"] == 1 and r["only_remove"] == 1, f"{r}")
    r = row(rows, node(TRAIN), "word")
    check("V-08 a real place with more photos than the word: the photo taken elsewhere is ticked",
          r and r["photos"] == 1 and r["here"] == 2 and r["selected"], f"{r}")
    r = row(rows, node(TRAIN), "no_place")
    check("V-09 … the one without coordinates is left to the user", r and r["photos"] == 1 and not r["selected"], f"{r}")
    check("V-10 a photo on a lower level is not counted for the level above, the right places have no row",
          {x["node"] for x in rows} == {node(WOOD), node(CANTON), node(TRAIN)}, f"{sorted(x['node'] for x in rows)}")
    check("V-11 the preview changes nothing", {n: await tags_of(n) for n in ASSETS} == before)
    return rows


async def part_a(c, rows):
    print("\n-- A: correcting --")
    chosen = [r["id"] for r in rows if r["selected"] or r["reason"] in ("elsewhere", "no_place") and r["node"] == node(WOOD)]
    out = await run(c, "apply", selected=",".join(map(str, chosen)))
    check("A-01 six photos corrected, none failed", out.get("photos") == 6 and not out.get("failed"), f"{out}")
    await settled()
    have = {n: await tags_of(n) for n in ASSETS}
    check("A-02 taken elsewhere: the word is back, the wrong place gone, the right one there",
          have["wood1"] == have["wood2"] == have["forest"] == {WOOD, node(TOWN)}, f"{have['wood1']} {have['forest']}")
    check("A-03 no coordinates: only the word", have["noplace"] == {WOOD}, f"{have['noplace']}")
    check("A-04 taken there: untouched", have["there"] == have["shared"] == {node(WOOD)}, f"{have['there']} {have['shared']}")
    check("A-05 no job, not ticked: untouched", have["nojob"] == {node(WOOD)}, f"{have['nojob']}")
    check("A-06 named like its canton: only its own place, no flat canton", have["canton"] == {node(TOWN)}, f"{have['canton']}")
    check("A-07 the real place with the word's name: its photos stay, the other one is a word again",
          have["zug1"] == have["zug2"] == have["zugbare"] == {node(TRAIN)} and have["train"] == {TRAIN, node(TOWN)},
          f"{have['zug1']} {have['train']}")
    url, key = await immich()
    async with httpx.AsyncClient(timeout=30) as ic:
        await ic.post(f"{url}/api/assets/jobs", headers={"x-api-key": key},
                      json={"assetIds": [ASSETS["wood1"]], "name": "refresh-metadata"})
    await settled()
    check("A-08 Immich reads its sidecar again: the wrong place does not return",
          await tags_of("wood1") == {WOOD, node(TOWN)}, f"{await tags_of('wood1')}")
    left = mine(await run(c, "scan"))
    check("A-09 the next preview has nothing ticked left", not [r for r in left if r["selected"]], f"{left}")


async def part_x(c):
    print("\n-- X: interrupted, late answers, refusals --")
    from routers import tools
    import immich_client
    await tag(node(WOOD), "wood1", "wood2", "noplace")
    await settled()
    ours = lambda value: LAND in value  # noqa: E731
    found = await pt.scan(restrict=ours)
    ids = {r["id"] for r in found["items"] if r["node"] == node(WOOD) and r["reason"] in ("word", "no_place")}
    chunk, pt.CHUNK = pt.CHUNK, 1
    seen = []

    def stop():
        return len(seen) >= 1
    try:
        out = await pt.repair(found, ids, progress=lambda done, total: seen.append(done) if done else None, cancelled=stop)
    finally:
        pt.CHUNK = chunk
    await settled()
    have = [await tags_of(n) for n in ("wood1", "wood2", "noplace")]
    check("X-01 cancelled after one photo: that one is done, every photo still has the word or the place",
          out["photos"] == 1 and out["cancelled"] and sum(node(WOOD) in h for h in have) == 2
          and all({WOOD, node(WOOD)} & h for h in have), f"{out} {have}")
    found = await pt.scan(restrict=ours)
    rest = [r for r in found["items"] if r["node"] == node(WOOD) and r["reason"] in ("word", "no_place")]
    check("X-02 the next preview finds the other two", sum(r["photos"] for r in rest) == 2, f"{rest}")
    real, late = immich_client.untag_assets, []

    async def slow(*args, **kw):
        # Immich takes the tag off but answers after the client gave up.
        await real(*args, **kw)
        late.append(1)
        if len(late) == 1:
            raise httpx.ReadTimeout("")
    immich_client.untag_assets = slow
    try:
        out = await pt.repair(found, {r["id"] for r in rest}, call=tools._retry_once)
    finally:
        immich_client.untag_assets = real
    await settled()
    have = [await tags_of(n) for n in ("wood1", "wood2", "noplace")]
    check("X-03 an answer that comes too late: tried again, nothing failed",
          len(late) >= 2 and out["photos"] == 2 and not out["failed"]
          and have == [{WOOD, node(TOWN)}, {WOOD, node(TOWN)}, {WOOD}], f"{out} {have}")
    # Immich loses a fresh assignment now and then (setup() sees it as well).
    real, real_wait, calls = immich_client.tag_assets, immich_client.wait_queues_idle, []

    async def forgetful(*args, **kw):
        calls.append(1)
        if len(calls) > lost:
            await real(*args, **kw)

    async def at_once(**_kw):
        await asyncio.sleep(2 if len(calls) > lost else 0)
    immich_client.tag_assets, immich_client.wait_queues_idle = forgetful, at_once
    try:
        lost = 4
        await pt.settle({WOOD: {ASSETS["nojob"]}}, {})
        check("X-06 Immich loses an assignment four times: the check goes on until it stays",
              WOOD in await tags_of("nojob"), f"{len(calls)} tries, {await tags_of('nojob')}")
        lost, calls[:] = 10 ** 6, []
        try:
            await pt.settle({f"Teich{TS}": {ASSETS["nojob"]}}, {})
            told = ""
        except RuntimeError as exc:
            told = str(exc)
        check("X-07 it never stays: said, not kept quiet", "1 Zuordnung" in told, told)
    finally:
        immich_client.tag_assets, immich_client.wait_queues_idle = real, real_wait
    scan = await run(c, "scan")
    r = await c.post(f"{APP}/tools/places/apply", data={"selected": str(len(scan.get("items") or []) + 5)})
    check("X-04 an id that was never shown: refused", r.status_code == 409, f"{r.status_code}")
    r = await c.post(f"{APP}/tools/places/apply", data={"selected": ""})
    check("X-05 nothing chosen: refused", r.status_code == 409, f"{r.status_code}")


async def cleanup():
    from immich_client import delete_asset, delete_tag, list_tags
    from test_support.invariants import delete_test_jobs
    for asset in ASSETS.values():
        try:
            await delete_asset(asset, force=True)
        except Exception as exc:
            print(f"  cleanup: asset {asset}: {exc}")
    await asyncio.sleep(3)
    try:
        for t in await list_tags():
            if t["value"] == f"{ROOT}/{LAND}" or (str(TS) in t["value"] and "/" not in t["value"]):
                await delete_tag(t["id"])
    except Exception as exc:
        print(f"  cleanup: tags: {exc}")
    await delete_test_jobs(JOBS, locations=list(ASSETS.values()), prefixes=[SANDBOX])
    shutil.rmtree(SANDBOX, ignore_errors=True)


async def main():
    wanted = {a.upper() for a in sys.argv[1:]} or set("KVAX")
    print("=" * 60)
    print("Falsche Orte korrigieren")
    print("=" * 60)
    if "K" in wanted:
        part_k()
    if wanted & set("VAX"):
        try:
            await setup()
            async with httpx.AsyncClient(timeout=120) as c:
                rows = await part_v(c)
                if "A" in wanted or "X" in wanted:
                    await part_a(c, rows)
                if "X" in wanted:
                    await part_x(c)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            FAIL.append(f"crashed: {type(exc).__name__}: {exc}")
        finally:
            await cleanup()
    print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} PASS")
    for f in FAIL:
        print(f"  FAIL: {f}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    asyncio.run(main())
