"""Old archive: which of its pictures and videos Immich already holds.

An old picture folder, taken into Immich through MediaAssistant, is mounted
into the container at ARCHIVE_ROOT. A check reads every image and video below
a chosen folder, computes its SHA-1 — the checksum Immich keeps of every
original — and asks Immich (bulk-upload-check) whether the account holds that
content, and whether only in its trash. MediaAssistant uploads files
unchanged (tags and description go into a sidecar or through the API), so a
file the pipeline took has the same checksum in Immich. Read on the NAS, not
over the network: the Windows tool MA-InImmich did the same at the speed of
the user's network.

Deleting removes only files found in Immich and not in its trash, in packages:
right before each package every file must still be the one that was read
(size, modification time) and Immich is asked again. Each removal goes through
fileops (ledger row and system log before and after). It is permanent — a
container bypasses the Synology recycle bin; the copy in Immich is the one that
stays, the rule everywhere here: a copy goes only while another, just verified
one of the same content exists.

Only the page starts a check or a removal (routers/archive.py, behind the
login); the diagnostics API reads the summary. One check or removal at a time
(user_actions lane "archive", so the duplicate page is not held up). Rows of
earlier checks keep their checksum: a file whose size and modification time
did not change is not read again.
"""

import asyncio
import base64
import hashlib
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.sqlite import insert

import fileops
import immich_client
import storage
import user_actions
from database import async_session
from inputs.common import SUPPORTED_EXTENSIONS
from models import ArchiveFile, ImmichUser, MaintenanceResult
from system_logger import log_info, log_warning

logger = logging.getLogger("mediaassistant.archive")

LOG_SOURCE = "archive"
ARCHIVE_ROOT = "/archive"
PAGE = "archive"
LANE = "archive"
ACTION_KEY = "archive"
READ_CHUNK = 1 << 20
# Immich is asked about the files read so far after this many files or seconds.
ASK_EVERY = 200
ASK_EVERY_S = 20.0
DELETE_PACKAGE = 500
PROBLEMS_KEPT = 50

# What Immich takes as images and videos (the list of MA-InImmich), together
# with what MediaAssistant reads. A file of another type cannot be in Immich.
EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".jpe", ".png", ".heic", ".heif", ".hif", ".tif", ".tiff", ".webp", ".gif", ".bmp",
    ".avif", ".jxl", ".jp2", ".psd", ".svg", ".insp",
    ".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".sr2", ".srf", ".orf", ".ori", ".raf", ".rw2",
    ".rwl", ".pef", ".raw", ".srw", ".x3f", ".3fr", ".ari", ".cap", ".cin", ".dcr", ".erf", ".fff", ".iiq",
    ".k25", ".kdc", ".mrw",
    ".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".3gpp", ".mpg", ".mpeg", ".mpe", ".vob", ".asf", ".wmv",
    ".webm", ".flv", ".mts", ".m2ts", ".m2t", ".insv",
}) | frozenset(SUPPORTED_EXTENSIONS)
# Synology system folders (thumbnails, recycle bin, snapshots): never searched.
SYSTEM_FOLDERS = frozenset({"@eadir", ".synology", "#recycle", "#snapshot"})
JUNK_FILES = frozenset({"thumbs.db", "desktop.ini", ".ds_store"})

FINDINGS = ("in_immich", "trashed", "missing", "unreadable", "deleted")


class Refused(Exception):
    """A check or removal that is not started; `code` names the message."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


@dataclass
class _Run:
    kind: str  # "check" | "delete"
    folder: str
    account: int
    action: dict
    started: float = field(default_factory=time.time)
    phase: str = "starting"  # starting, listing, reading, deleting, folders
    files_total: int = 0
    files_done: int = 0
    bytes_total: int = 0
    bytes_done: int = 0
    reading_since: float | None = None
    current: str = ""
    cancel: bool = False


_run: _Run | None = None


# ---------------------------------------------------------------------------
# Folders
# ---------------------------------------------------------------------------

def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def relative(path: str) -> str:
    """A path as the page shows it: relative to ARCHIVE_ROOT, "" for the root."""
    rel = os.path.relpath(path, ARCHIVE_ROOT)
    return "" if rel == "." else rel


def mounted() -> bool:
    return os.path.isdir(ARCHIVE_ROOT)


async def resolve_folder(rel: str) -> str:
    """The folder below ARCHIVE_ROOT for a path relative to it; Refused when
    it leaves ARCHIVE_ROOT (also through a link), is missing, or is a folder
    MediaAssistant works in."""
    if not mounted():
        raise Refused("not_mounted", root=ARCHIVE_ROOT)
    path = os.path.normpath(os.path.join(ARCHIVE_ROOT, (rel or "").strip().lstrip("/")))
    real = await asyncio.to_thread(os.path.realpath, path)
    if not _inside(path, ARCHIVE_ROOT) or not _inside(real, os.path.realpath(ARCHIVE_ROOT)):
        raise Refused("outside", folder=rel)
    if not await asyncio.to_thread(os.path.isdir, path):
        raise Refused("folder_missing", folder=relative(path))
    if await storage.managed(real) or await asyncio.to_thread(
            os.path.exists, os.path.join(path, storage.MARKER)):
        raise Refused("managed", folder=relative(path))
    return path


async def _managed_roots() -> list[str]:
    """The folders MediaAssistant works in: inboxes, library base paths, its data."""
    return [*await storage._roots(active_only=False), storage._DB_DIR]


def _managed_by(path: str, roots: list[str]) -> bool:
    path = os.path.normpath(path)
    return any(_inside(path, root) or _inside(root, path) for root in roots)


def _list_folders_blocking(path: str) -> list[dict]:
    out = []
    with os.scandir(path) as it:
        for e in it:
            if e.is_dir(follow_symlinks=False) and e.name.lower() not in SYSTEM_FOLDERS:
                managed = os.path.exists(os.path.join(e.path, storage.MARKER))
                out.append({"name": e.name, "path": relative(e.path), "managed": managed})
    return sorted(out, key=lambda f: f["name"].casefold())


async def folders(rel: str) -> dict:
    """The subfolders of a folder below ARCHIVE_ROOT, for choosing one."""
    if not mounted():
        return {"mounted": False, "root": ARCHIVE_ROOT, "path": "", "folders": []}
    path = os.path.normpath(os.path.join(ARCHIVE_ROOT, (rel or "").strip().lstrip("/")))
    if not _inside(path, ARCHIVE_ROOT) or not await asyncio.to_thread(os.path.isdir, path):
        path = ARCHIVE_ROOT
    try:
        subfolders = await asyncio.to_thread(_list_folders_blocking, path)
        error = None
    except OSError as exc:
        subfolders, error = [], _why(exc)
    roots = await _managed_roots()
    for f in subfolders:
        f["managed"] = f["managed"] or _managed_by(os.path.join(ARCHIVE_ROOT, f["path"]), roots)
    rel_path = relative(path)
    return {"mounted": True, "root": ARCHIVE_ROOT, "path": rel_path,
            "parent": None if not rel_path else relative(os.path.dirname(path)),
            "managed": _managed_by(path, roots), "folders": subfolders, "error": error}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

@dataclass
class _Listing:
    files: list = field(default_factory=list)  # (path, size, mtime_ns)
    other_files: int = 0
    other_bytes: int = 0
    skipped_files: int = 0    # empty, system files, links
    skipped_folders: int = 0  # Synology system folders, links
    managed_folders: list = field(default_factory=list)
    problems: list = field(default_factory=list)  # (path, why)


def _why(exc: OSError) -> str:
    return exc.strerror or type(exc).__name__


def _list_blocking(root: str, managed_ids: set, cancelled) -> _Listing:
    """Every image and video below root. Links are not followed; folders with
    MediaAssistant's marker, or that are one of its folders mounted a second
    time (same device and inode), are left out."""
    out = _Listing()
    stack = [root]
    while stack and not cancelled():
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except OSError as exc:
            out.problems.append((folder, _why(exc)))
            continue
        if folder != root and any(e.name == storage.MARKER for e in entries):
            out.managed_folders.append(folder)
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    if e.is_dir():
                        out.skipped_folders += 1
                    else:
                        out.skipped_files += 1
                    continue
                if e.is_dir(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    if e.name.lower() in SYSTEM_FOLDERS:
                        out.skipped_folders += 1
                    elif (st.st_dev, st.st_ino) in managed_ids:
                        out.managed_folders.append(e.path)
                    else:
                        stack.append(e.path)
                    continue
                if not e.is_file(follow_symlinks=False):
                    out.skipped_files += 1
                    continue
                name = e.name.lower()
                if name in JUNK_FILES or name.startswith("._") or name == storage.MARKER:
                    out.skipped_files += 1
                    continue
                st = e.stat(follow_symlinks=False)
                if os.path.splitext(name)[1] not in EXTENSIONS:
                    out.other_files += 1
                    out.other_bytes += st.st_size
                elif st.st_size == 0:
                    out.skipped_files += 1
                else:
                    out.files.append((e.path, st.st_size, st.st_mtime_ns))
            except OSError as exc:
                out.problems.append((e.path, _why(exc)))
    out.files.sort()
    return out


def _sha1_blocking(path: str, size: int, mtime_ns: int, run: _Run) -> tuple[str | None, str | None]:
    """(checksum, None) or (None, why not). None, None when cancelled."""
    h = hashlib.sha1()
    try:
        with open(path, "rb", buffering=0) as f:
            while True:
                if run.cancel:
                    return None, None
                chunk = f.read(READ_CHUNK)
                if not chunk:
                    break
                h.update(chunk)
                run.bytes_done += len(chunk)
            st = os.fstat(f.fileno())
    except OSError as exc:
        return None, _why(exc)
    if st.st_size != size or st.st_mtime_ns != mtime_ns:
        return None, "changed_while_reading"
    return base64.b64encode(h.digest()).decode("ascii"), None


async def _managed_ids() -> set:
    """(device, inode) of every folder MediaAssistant works in."""
    roots = await _managed_roots()

    def ids():
        found = set()
        for root in roots:
            try:
                st = os.stat(root)
                found.add((st.st_dev, st.st_ino))
            except OSError:
                pass
        return found
    return await asyncio.to_thread(ids)


def _under(folder: str):
    """SQL filter: the rows of files below folder."""
    prefix = folder.rstrip("/") + "/"
    return func.substr(ArchiveFile.path, 1, len(prefix)) == prefix


async def _settle_batch(batch: list[dict], run: _Run, api_key: str | None) -> None:
    """Ask Immich about the files read, then store them."""
    hits = await immich_client.check_checksums([b["sha1"] for b in batch if b["sha1"]], api_key=api_key)
    now = datetime.now()
    rows = []
    for b in batch:
        hit = hits.get(b["sha1"]) if b["sha1"] else None
        if not b["sha1"]:
            finding = "unreadable"
        elif hit is None:
            finding = "missing"
        else:
            finding = "trashed" if hit["isTrashed"] else "in_immich"
        rows.append({"path": b["path"], "size": b["size"], "mtime_ns": b["mtime_ns"], "sha1": b["sha1"],
                     "finding": finding, "asset_id": hit["id"] if hit else None, "account": run.account,
                     "note": b["note"], "checked_at": now, "deleted_at": None})
    async with async_session() as session:
        stmt = insert(ArchiveFile).values(rows)
        stmt = stmt.on_conflict_do_update(index_elements=[ArchiveFile.path], set_={
            c: stmt.excluded[c] for c in ("size", "mtime_ns", "sha1", "finding", "asset_id", "account",
                                          "note", "checked_at", "deleted_at")})
        await session.execute(stmt)
        await session.commit()


async def _check(run: _Run, api_key: str | None) -> dict:
    folder = run.folder
    run.phase = "listing"
    listing = await asyncio.to_thread(_list_blocking, folder, await _managed_ids(), lambda: run.cancel)
    async with async_session() as session:
        known = {p: (s, m, h) for p, s, m, h in (await session.execute(
            select(ArchiveFile.path, ArchiveFile.size, ArchiveFile.mtime_ns, ArchiveFile.sha1)
            .where(_under(folder), ArchiveFile.sha1.is_not(None), ArchiveFile.finding != "deleted"))).all()}
    run.files_total = len(listing.files)
    run.bytes_total = sum(s for p, s, m in listing.files if known.get(p, (None, None))[:2] != (s, m))
    run.phase, run.reading_since = "reading", time.time()
    reused = unreadable = 0
    batch: list[dict] = []
    asked_at = time.monotonic()
    for path, size, mtime_ns in listing.files:
        if run.cancel:
            break
        run.current = relative(path)
        cached = known.get(path)
        note = None
        if cached and cached[:2] == (size, mtime_ns):
            sha1 = cached[2]
            reused += 1
        else:
            sha1, note = await asyncio.to_thread(_sha1_blocking, path, size, mtime_ns, run)
            if sha1 is None and note is None:
                break
            if sha1 is None:
                unreadable += 1
        batch.append({"path": path, "size": size, "mtime_ns": mtime_ns, "sha1": sha1, "note": note})
        run.files_done += 1
        user_actions.progress(run.action, run.files_done, run.files_total)
        if len(batch) >= ASK_EVERY or time.monotonic() - asked_at > ASK_EVERY_S:
            await _settle_batch(batch, run, api_key)
            batch, asked_at = [], time.monotonic()
    if batch:
        await _settle_batch(batch, run, api_key)
    gone = 0
    if not run.cancel:
        # Files below the folder that are no longer there (deleted, moved).
        seen = {p for p, _s, _m in listing.files}
        async with async_session() as session:
            stale = [i for i, p in (await session.execute(
                select(ArchiveFile.id, ArchiveFile.path).where(_under(folder)))).all() if p not in seen]
            for start in range(0, len(stale), 500):
                await session.execute(delete(ArchiveFile).where(ArchiveFile.id.in_(stale[start:start + 500])))
            await session.commit()
            gone = len(stale)
    return {"mode": "check", "files": len(listing.files), "reused": reused, "read_bytes": run.bytes_done,
            "unreadable": unreadable, "other_files": listing.other_files, "other_bytes": listing.other_bytes,
            "skipped_files": listing.skipped_files, "skipped_folders": listing.skipped_folders,
            "managed_folders": [relative(p) for p in listing.managed_folders],
            "problems": [{"path": relative(p), "why": w} for p, w in listing.problems[:PROBLEMS_KEPT]],
            "problems_total": len(listing.problems), "rows_removed": gone}


# ---------------------------------------------------------------------------
# Deleting
# ---------------------------------------------------------------------------

def _unchanged_blocking(path: str, size: int, mtime_ns: int) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return st.st_size == size and st.st_mtime_ns == mtime_ns and os.path.isfile(path) and not os.path.islink(path)


async def _deletable(folder: str, account: int) -> list[ArchiveFile]:
    async with async_session() as session:
        return list((await session.execute(
            select(ArchiveFile).where(_under(folder), ArchiveFile.finding == "in_immich",
                                      ArchiveFile.account == account)
            .order_by(ArchiveFile.path))).scalars().all())


async def _store_rows(changes: dict[int, dict]) -> None:
    if not changes:
        return
    async with async_session() as session:
        for row_id, values in changes.items():
            row = await session.get(ArchiveFile, row_id)
            if row is not None:
                for k, v in values.items():
                    setattr(row, k, v)
        await session.commit()


async def _delete(run: _Run, api_key: str | None, prune: bool) -> dict:
    rows = await _deletable(run.folder, run.account)
    run.phase, run.reading_since = "deleting", time.time()
    run.files_total, run.bytes_total = len(rows), sum(r.size for r in rows)
    packages = [rows[i:i + DELETE_PACKAGE] for i in range(0, len(rows), DELETE_PACKAGE)]
    deleted = deleted_bytes = 0
    kept: dict[str, int] = {}
    emptied = set()
    for number, package in enumerate(packages, 1):
        if run.cancel:
            break
        await log_info(LOG_SOURCE, f"Alte Ablage: Paket {number} von {len(packages)} wird gelöscht",
                       f"{len(package)} Dateien in {run.folder}")
        changes: dict[int, dict] = {}
        ready = []
        for r in package:
            if await asyncio.to_thread(_unchanged_blocking, r.path, r.size, r.mtime_ns):
                ready.append(r)
            else:
                changes[r.id] = {"note": "changed"}
                kept["changed"] = kept.get("changed", 0) + 1
                run.files_done += 1
                run.bytes_done += r.size
        # Immich again, right before the package: a failure stops everything.
        hits = await immich_client.check_checksums([r.sha1 for r in ready], api_key=api_key)
        done_here = 0
        for r in ready:
            if run.cancel:
                break
            run.current = relative(r.path)
            run.files_done += 1
            run.bytes_done += r.size
            user_actions.progress(run.action, run.files_done, run.files_total)
            hit = hits.get(r.sha1)
            if hit is None or hit["isTrashed"]:
                why = "gone_from_immich" if hit is None else "trashed_in_immich"
                changes[r.id] = {"finding": "missing" if hit is None else "trashed", "note": why,
                                 "asset_id": hit["id"] if hit else None}
                kept[why] = kept.get(why, 0) + 1
                continue
            try:
                await fileops.remove_archive_file(
                    r.path, size=r.size, mtime_ns=r.mtime_ns, sha1=r.sha1, asset_id=hit["id"],
                    actor="user:archive", reason=f"gleicher Inhalt in Immich, Asset {hit['id']} (eben geprüft)")
            except fileops.FileOpError as exc:
                changes[r.id] = {"note": str(exc)[:300]}
                kept["failed"] = kept.get("failed", 0) + 1
                continue
            changes[r.id] = {"finding": "deleted", "deleted_at": datetime.now(), "asset_id": hit["id"],
                             "note": None}
            emptied.add(os.path.dirname(r.path))
            deleted += 1
            done_here += 1
            deleted_bytes += r.size
        await _store_rows(changes)
        skipped_here = sum(1 for r in package if r.id in changes) - done_here
        await log_info(LOG_SOURCE, f"Alte Ablage: Paket {number} von {len(packages)}: {done_here} gelöscht",
                       f"{skipped_here} übersprungen (geändert, nicht mehr oder nur im Papierkorb von Immich, "
                       f"fehlgeschlagen){'; abgebrochen' if run.cancel else ''}")
    removed = []
    if prune and emptied:
        run.phase = "folders"
        removed = await fileops.remove_empty_archive_dirs(emptied, stop_at=run.folder, actor="user:archive")
    return {"mode": "delete", "deleted": deleted, "deleted_bytes": deleted_bytes, "kept": kept,
            "candidates": len(rows), "folders_removed": len(removed)}


# ---------------------------------------------------------------------------
# Starting, status
# ---------------------------------------------------------------------------

async def accounts() -> list[dict]:
    """The Immich accounts to ask: 0 = the key in Settings, then the users."""
    async with async_session() as session:
        users = (await session.execute(select(ImmichUser.id, ImmichUser.label).where(ImmichUser.active)
                                       .order_by(ImmichUser.id))).all()
    return [{"id": 0, "label": None}] + [{"id": i, "label": label} for i, label in users]


async def _api_key(account: int) -> str | None:
    if not account:
        return None
    key = await immich_client.get_user_api_key(account)
    if not key:
        raise Refused("account_missing")
    return key


async def _store_result(kind: str, run: _Run, result: dict | None, error: str | None) -> None:
    async with async_session() as session:
        await session.merge(MaintenanceResult(
            key=f"archive:{kind}", task="archive", started_at=datetime.fromtimestamp(run.started),
            finished_at=datetime.now(), error=error,
            result={**(result or {}), "folder": relative(run.folder), "account": run.account,
                    "cancelled": run.cancel, "counts": await counts(run.folder)}))
        await session.commit()


async def _work(run: _Run, prune: bool):
    global _run
    _run = run
    what = "Prüfung" if run.kind == "check" else "Löschen"
    await log_info(LOG_SOURCE, f"Alte Ablage: {what} beginnt: {relative(run.folder) or '/'}",
                   f"{run.folder}, Konto {run.account or 'Einstellungen'}")
    result = error = None
    try:
        api_key = await _api_key(run.account)
        # A wrong key or an Immich that does not answer shows before hours of reading.
        await immich_client.check_checksums(["A" * 27 + "="], api_key=api_key)
        result = await (_check(run, api_key) if run.kind == "check" else _delete(run, api_key, prune))
    except Refused as exc:
        error = exc.code
    except Exception as exc:
        logger.exception("archive %s failed", run.kind)
        error = f"{type(exc).__name__}: {exc}"
    finally:
        _run = None
    await _store_result(run.kind, run, result, error)
    took = f"{time.time() - run.started:.0f} s"
    if error:
        await log_warning(LOG_SOURCE, f"Alte Ablage: {what} abgebrochen: {relative(run.folder) or '/'}",
                          f"{error}; {took}")
        return user_actions.note(f"{run.kind}_failed", "error", detail=error)
    if run.kind == "check":
        await log_info(LOG_SOURCE, f"Alte Ablage: Prüfung {'abgebrochen' if run.cancel else 'fertig'}: "
                                   f"{relative(run.folder) or '/'}",
                       f"{result['files']} Bilder und Videos, {result['reused']} ohne neues Lesen, "
                       f"{result['read_bytes'] // 2**20} MB gelesen, {result['unreadable']} nicht lesbar; {took}")
        found = (await counts(run.folder)).get("in_immich", {}).get("files", 0)
        return user_actions.note("check_cancelled" if run.cancel else "check_done", "info" if run.cancel else "success",
                                 files=result["files"], found=found)
    await log_info(LOG_SOURCE, f"Alte Ablage: Löschen {'abgebrochen' if run.cancel else 'fertig'}: "
                               f"{relative(run.folder) or '/'}",
                   f"{result['deleted']} von {result['candidates']} gelöscht "
                   f"({result['deleted_bytes'] // 2**20} MB), {result['folders_removed']} leere Ordner entfernt, "
                   f"übersprungen {result['kept'] or 0}; {took}")
    return user_actions.note("delete_cancelled" if run.cancel else "delete_done", "info" if run.cancel else "success",
                             deleted=result["deleted"], kept=sum(result["kept"].values()))


def _busy() -> bool:
    return _run is not None or user_actions.held([ACTION_KEY]) is not None


async def start_check(rel: str, account: int) -> dict:
    if _busy():
        raise Refused("busy")
    folder = await resolve_folder(rel)
    await _api_key(account)
    action = user_actions.new(PAGE, "archive_check", relative(folder) or "/", [ACTION_KEY], lane=LANE)
    run = _Run("check", folder, account, action)
    return user_actions.start(action, lambda: _work(run, False))


async def start_delete(rel: str, account: int, expected: int, prune: bool) -> dict:
    if _busy():
        raise Refused("busy")
    folder = await resolve_folder(rel)
    await _api_key(account)
    found = len(await _deletable(folder, account))
    if not found:
        raise Refused("nothing_to_delete")
    if found != expected:
        raise Refused("changed", expected=expected, found=found)
    action = user_actions.new(PAGE, "archive_delete", relative(folder) or "/", [ACTION_KEY], lane=LANE)
    run = _Run("delete", folder, account, action)
    return user_actions.start(action, lambda: _work(run, prune))


def cancel() -> bool:
    if _run is None:
        return False
    _run.cancel = True
    return True


def progress() -> dict | None:
    run = _run
    if run is None:
        return None
    rate = None
    if run.reading_since and run.bytes_done and time.time() - run.reading_since > 2:
        rate = run.bytes_done / (time.time() - run.reading_since)
    left = (run.bytes_total - run.bytes_done) / rate if rate else None
    return {"kind": run.kind, "folder": relative(run.folder), "account": run.account, "phase": run.phase,
            "files_done": run.files_done, "files_total": run.files_total, "bytes_done": run.bytes_done,
            "bytes_total": run.bytes_total, "bytes_per_s": round(rate) if rate else None,
            "seconds_left": round(left) if left is not None else None, "current": run.current,
            "cancelling": run.cancel, "started": datetime.fromtimestamp(run.started).isoformat(timespec="seconds")}


async def counts(folder: str) -> dict:
    """Files and bytes per finding below the folder."""
    async with async_session() as session:
        rows = (await session.execute(
            select(ArchiveFile.finding, func.count(), func.coalesce(func.sum(ArchiveFile.size), 0))
            .where(_under(folder)).group_by(ArchiveFile.finding))).all()
    return {f: {"files": n, "bytes": b} for f, n, b in rows}


async def last_results() -> dict:
    async with async_session() as session:
        rows = (await session.execute(select(MaintenanceResult).where(MaintenanceResult.task == "archive"))
                ).scalars().all()
    return {r.key.split(":", 1)[1]: {"finished": r.finished_at.isoformat(timespec="seconds") if r.finished_at else None,
                                    "error": r.error, **(r.result or {})} for r in rows}


async def status() -> dict:
    return {"mounted": mounted(), "root": ARCHIVE_ROOT, "running": progress(), "last": await last_results()}


SORTS = {"path": ArchiveFile.path, "size": ArchiveFile.size}


async def files_page(rel: str, finding: str, page: int, per_page: int = 100, sort: str = "path",
                     desc: bool = False) -> dict:
    """One page of the files below a folder, of one finding or all."""
    folder = os.path.normpath(os.path.join(ARCHIVE_ROOT, (rel or "").strip().lstrip("/")))
    if not _inside(folder, ARCHIVE_ROOT):
        folder = ARCHIVE_ROOT
    where = [_under(folder)]
    if finding in FINDINGS:
        where.append(ArchiveFile.finding == finding)
    column = SORTS.get(sort, ArchiveFile.path)
    async with async_session() as session:
        total = (await session.execute(select(func.count()).select_from(ArchiveFile).where(*where))).scalar() or 0
        pages = max(1, -(-total // per_page))
        page = min(max(1, page), pages)
        rows = (await session.execute(
            select(ArchiveFile).where(*where).order_by(column.desc() if desc else column, ArchiveFile.path)
            .offset((page - 1) * per_page).limit(per_page))).scalars().all()
    web = await immich_client.get_immich_web_url()
    return {"folder": relative(folder), "finding": finding if finding in FINDINGS else "", "page": page,
            "pages": pages, "total": total, "counts": await counts(folder),
            "files": [{"path": os.path.relpath(r.path, folder), "size": r.size, "finding": r.finding,
                       "note": r.note, "asset_url": f"{web}/photos/{r.asset_id}" if r.asset_id and web else None,
                       "checked": r.checked_at.isoformat(timespec="seconds") if r.checked_at else None,
                       "deleted": r.deleted_at.isoformat(timespec="seconds") if r.deleted_at else None}
                      for r in rows]}


async def csv_rows(rel: str, finding: str):
    """All files below a folder (of one finding or all), for the CSV export."""
    folder = os.path.normpath(os.path.join(ARCHIVE_ROOT, (rel or "").strip().lstrip("/")))
    if not _inside(folder, ARCHIVE_ROOT):
        folder = ARCHIVE_ROOT
    where = [_under(folder)]
    if finding in FINDINGS:
        where.append(ArchiveFile.finding == finding)
    async with async_session() as session:
        result = await session.stream(select(ArchiveFile).where(*where).order_by(ArchiveFile.path))
        async for row in result.scalars():
            yield row


async def summary() -> dict:
    """For the diagnostics API: read only, no paths of single files."""
    last = await last_results()
    for entry in last.values():
        entry.pop("problems", None)
        entry.pop("managed_folders", None)
    return {"mounted": mounted(), "running": progress(), "last": last}
