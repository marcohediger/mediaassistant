"""What MediaAssistant knows about a file of the old archive that Immich does
not hold with the same content (archive_check.py).

"Not in Immich" alone sent the user in circles (live 2027-01-02, 30 files of
one folder): every one of them had been read in, recognised as similar to
another picture and set aside. Copied into the inbox again they would end as
duplicates again. The copy register and the jobs know the content by its
SHA-256, so the check can say why it is not there:

  missing   never read in, or what was made of it is gone
  series    a picture of its own (same camera, another moment), set aside as
            a duplicate of one that looks almost the same
  version   the same picture is there in another file: larger or smaller,
            saved again, or with tags written into it
  pending   MediaAssistant still has it: inbox, queue, review, duplicates page

Reads only.
"""

import asyncio
import os
import re
from dataclasses import dataclass
from types import SimpleNamespace

from sqlalchemy import func, or_, select

import immich_client
from database import async_session
from models import FileCopy, Job
from pipeline.step_ia02_duplicates import seconds_apart

FINDINGS = ("missing", "series", "version", "pending")
# Content the page can copy into an inbox.
TAKEABLE = ("missing", "series", "version")
# Similar pictures are known for these: taken anyway, IA-02 must not set
# them aside again.
DESPITE_SIMILAR = ("series", "version")

_OPEN = ("queued", "processing", "resolving", "duplicate", "review")
_KEPT = re.compile(r"Kept: (\S+)")
_CHUNK = 400
_CHAIN = 6  # kept → itself set aside later → …


@dataclass
class Known:
    finding: str
    detail: dict | None = None


def _ia01(field: str):
    return func.json_extract(Job.step_result, f'$."IA-01".{field}')


async def _jobs(where) -> list[SimpleNamespace]:
    async with async_session() as session:
        rows = (await session.execute(select(
            Job.id, Job.debug_key, Job.filename, Job.status, Job.error_message, Job.target_path,
            Job.immich_asset_id, Job.file_hash, _ia01("width").label("width"), _ia01("height").label("height"),
            _ia01("file_size").label("bytes"), _ia01("date").label("date"), _ia01("model").label("model"),
        ).where(where, or_(Job.dry_run.is_(None), Job.dry_run.is_(False))))).all()
    return [SimpleNamespace(**r._mapping) for r in rows]


def _kept_key(job) -> str | None:
    found = _KEPT.search(job.error_message or "") if job.status == "deleted" else None
    return found.group(1) if found else None


async def _jobs_of(contents: list[str]) -> tuple[dict[str, list], set[int]]:
    """content -> the jobs that had it, newest first; and the jobs whose own
    file with that content is still registered as present."""
    async with async_session() as session:
        copies = (await session.execute(
            select(FileCopy.sha256, FileCopy.job_id, FileCopy.state)
            .where(FileCopy.sha256.in_(contents), FileCopy.kind.in_(("local", "work")),
                   FileCopy.job_id.is_not(None)))).all()
    ids: dict[int, set] = {}
    for sha, job_id, _state in copies:
        ids.setdefault(job_id, set()).add(sha)
    with_file = {job_id for _sha, job_id, state in copies if state == "present"}
    jobs = {j.id: j for j in await _jobs(Job.file_hash.in_(contents))}
    rest = [i for i in ids if i not in jobs]
    for start in range(0, len(rest), _CHUNK):
        jobs.update({j.id: j for j in await _jobs(Job.id.in_(rest[start:start + _CHUNK]))})
    wanted = set(contents)
    out: dict[str, list] = {}
    for job in sorted(jobs.values(), key=lambda j: -j.id):
        for sha in ({job.file_hash} | ids.get(job.id, set())) & wanted:
            out.setdefault(sha, []).append(job)
    return out, with_file


async def _follow_kept(jobs: list) -> dict[str, SimpleNamespace]:
    """debug key -> job, for every job kept in place of one of `jobs`, and in
    place of those again."""
    found: dict[str, SimpleNamespace] = {}
    keys = {k for k in map(_kept_key, jobs) if k}
    for _ in range(_CHAIN):
        keys = sorted(keys - found.keys())
        if not keys:
            break
        fresh = []
        for start in range(0, len(keys), _CHUNK):
            fresh += await _jobs(Job.debug_key.in_(keys[start:start + _CHUNK]))
        found.update({j.debug_key: j for j in fresh})
        keys = {k for k in map(_kept_key, fresh) if k}
    return found


def _kept_job(job, by_key: dict):
    """The job whose picture was kept instead of this one's, None if unknown."""
    for _ in range(_CHAIN):
        key = _kept_key(job)
        if key is None:
            return job
        job = by_key.get(key)
        if job is None:
            return None
    return None


def _asset_of(job) -> str | None:
    target = job.target_path or ""
    return target[len("immich:"):] if target.startswith("immich:") else job.immich_asset_id


async def _held(jobs: list, api_key: str | None) -> dict[int, str]:
    """job id -> where its picture is now ("immich" or "local"), for the jobs
    that still have it: Immich is asked, a file is looked for."""
    out: dict[int, str] = {}
    assets = {j.id: _asset_of(j) for j in jobs}
    wanted = sorted({a for a in assets.values() if a})
    checksums: dict[str, str | None] = {}
    locked = set()
    async with async_session() as session:
        for start in range(0, len(wanted), _CHUNK):
            for location, checksum, state in (await session.execute(
                    select(FileCopy.location, FileCopy.checksum, FileCopy.state).where(
                        FileCopy.kind == "immich", FileCopy.location.in_(wanted[start:start + _CHUNK]),
                        FileCopy.state.in_(("present", "locked"))))).all():
                checksums[location] = checksum
                if state == "locked":
                    locked.add(location)  # Immich's locked folder: the API does not show it
    hits = await immich_client.check_checksums([c for c in checksums.values() if c], api_key=api_key)
    there = set(locked)
    for asset in wanted:
        checksum = checksums.get(asset)
        if checksum:
            hit = hits.get(checksum)
            if hit and hit["id"] == asset and not hit["isTrashed"]:
                there.add(asset)
        elif asset not in locked and \
                await immich_client.get_asset_state(asset, api_key=api_key) == immich_client.ASSET_PRESENT:
            there.add(asset)
    for job in jobs:
        if assets[job.id]:
            if assets[job.id] in there:
                out[job.id] = "immich"
        elif job.target_path and await asyncio.to_thread(os.path.isfile, job.target_path):
            out[job.id] = "local"
    return out


def _measures(job) -> dict:
    return {"width": job.width, "height": job.height, "bytes": job.bytes}


def _classify(jobs: list, by_key: dict, held: dict[int, str], with_file: set[int]) -> Known:
    for job in jobs:
        if (job.status in _OPEN and job.id not in held) or (job.status == "error" and job.id in with_file):
            return Known("pending", {"state": job.status, "job": job.debug_key})
    for job in jobs:
        if job.id in held:
            return Known("version", {"state": "processed", "job": job.debug_key,
                                     "asset": _asset_of(job) if held[job.id] == "immich" else None})
    gone = None
    for job in jobs:
        if _kept_key(job) is None:
            continue
        kept = _kept_job(job, by_key)
        if kept is not None and kept.id in held:
            apart = seconds_apart(vars(job), vars(kept))
            return Known("series" if apart else "version", {
                "state": "aside", "job": job.debug_key, "kept": kept.debug_key, "name": kept.filename,
                "asset": _asset_of(kept) if held[kept.id] == "immich" else None,
                "apart": apart, "own": _measures(job), "other": _measures(kept)})
        if kept is not None and kept.status in _OPEN:
            return Known("pending", {"state": kept.status, "job": kept.debug_key})
        gone = gone or Known("missing", {"state": "kept_gone", "job": job.debug_key,
                                         "kept": kept.debug_key if kept else _kept_key(job)})
    if gone:
        return gone
    return Known("missing", {"state": "gone", "job": jobs[0].debug_key}) if jobs else Known("missing")


async def look_up(contents, *, api_key: str | None = None) -> dict[str, Known]:
    """SHA-256 -> what MediaAssistant knows about that content, for content
    Immich does not hold. Raises when Immich cannot answer."""
    contents = sorted({c for c in contents if c})
    out: dict[str, Known] = {}
    for start in range(0, len(contents), _CHUNK):
        chunk = contents[start:start + _CHUNK]
        jobs, with_file = await _jobs_of(chunk)
        every = list({j.id: j for js in jobs.values() for j in js}.values())
        by_key = await _follow_kept(every)
        ends = {j.id: j for j in [*every, *by_key.values()] if j.status in ("done", "review")}
        held = await _held(list(ends.values()), api_key) if ends else {}
        for sha in chunk:
            out[sha] = _classify(jobs.get(sha, []), by_key, held, with_file)
    return out


async def open_contents(contents) -> set[str]:
    """Those of the contents a job has in hand now (queue, review, duplicates
    page): taking them over would only make another duplicate."""
    contents = sorted({c for c in contents if c})
    out = set()
    for start in range(0, len(contents), _CHUNK):
        jobs, with_file = await _jobs_of(contents[start:start + _CHUNK])
        out |= {sha for sha, js in jobs.items()
                if any(j.status in _OPEN or (j.status == "error" and j.id in with_file) for j in js)}
    return out


# ---------------------------------------------------------------------------
# In words
# ---------------------------------------------------------------------------

def _fill(text: str, **values) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def _size(measures: dict) -> str:
    return f"{measures['width']} × {measures['height']}" if measures.get("width") and measures.get("height") else ""


def _bytes(n) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def describe(detail: dict | None, texts: dict) -> str:
    """The detail of a row in the words of the page (i18n section `archive`)."""
    if not detail:
        return ""
    state = detail.get("state")
    if state != "aside":
        return _fill(texts.get(f"known_{state}") or texts.get("known_open") or "", job=detail.get("job") or "",
                     kept=detail.get("kept") or "", inbox=detail.get("inbox") or "")
    values = {"name": detail.get("name") or "", "kept": detail.get("kept") or ""}
    apart = detail.get("apart")
    if apart:
        n = abs(apart)
        unit, n = ("seconds", n) if n < 120 else ("minutes", round(n / 60)) if n < 7200 else ("hours", round(n / 3600))
        return _fill(texts["known_later" if apart > 0 else "known_earlier"],
                     time=_fill(texts[unit], n=n), **values)
    own, other = detail.get("own") or {}, detail.get("other") or {}
    here, there = _size(own), _size(other)
    if here and there and here != there:
        return _fill(texts["known_other_size"], here=here, there=there, **values)
    if own.get("bytes") and other.get("bytes"):
        here, there = _bytes(own["bytes"]), _bytes(other["bytes"])
        if here != there:
            return _fill(texts["known_other_size"], here=here, there=there, **values)
    return _fill(texts["known_same_size"], **values)
