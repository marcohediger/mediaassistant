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

What Immich does not hold is looked up in MediaAssistant's own records
(archive_known.py): never read in, set aside as a duplicate of a similar
picture, there in another file, or still being worked on. Taking such files
over copies them into an inbox, with their folders; the archive keeps them
until a later check finds them in Immich.

Only the page starts a check, a removal or a take-over (routers/archive.py,
behind the login); the diagnostics API reads the summary. One at a time
(user_actions lane "archive", so the duplicate page is not held up). Rows of
earlier checks keep their checksum: a file whose size and modification time
did not change is not read again.
"""

import asyncio
import base64
import hashlib
import logging
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.sqlite import insert

import archive_known
import fileops
import immich_client
import storage
import user_actions
from database import async_session
from inputs.common import MAX_FILE_SIZE, SUPPORTED_EXTENSIONS
from models import ArchiveFile, ImmichUser, InboxDirectory, MaintenanceResult, ProcessingSet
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
# Taking over: contents looked up and marked together before they are copied.
TAKE_PACKAGE = 100
# What has to stay free on the inbox drive.
TAKE_RESERVE = 2 * 2**30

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

FINDINGS = ("in_immich", "trashed", *archive_known.FINDINGS, "unreadable", "deleted")


class Refused(Exception):
    """A check, removal or take-over that is not started; `code` names the message."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


@dataclass
class _Run:
    kind: str  # "check" | "delete" | "take"
    folder: str
    account: int
    action: dict
    started: float = field(default_factory=time.time)
    phase: str = "starting"  # starting, listing, reading, deleting, folders, copying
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


def _hash_blocking(path: str, size: int, mtime_ns: int, run: _Run) -> tuple[str | None, str | None, str | None]:
    """(SHA-1 as Immich keeps it, SHA-256 as the register keeps it, None) or
    (None, None, why not). All None when cancelled."""
    h, h256 = hashlib.sha1(), hashlib.sha256()
    try:
        with open(path, "rb", buffering=0) as f:
            while True:
                if run.cancel:
                    return None, None, None
                chunk = f.read(READ_CHUNK)
                if not chunk:
                    break
                h.update(chunk)
                h256.update(chunk)
                run.bytes_done += len(chunk)
            st = os.fstat(f.fileno())
    except OSError as exc:
        return None, None, _why(exc)
    if st.st_size != size or st.st_mtime_ns != mtime_ns:
        return None, None, "changed_while_reading"
    return base64.b64encode(h.digest()).decode("ascii"), h256.hexdigest(), None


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


async def _waiting_in_inbox(batch: list[dict]) -> dict[str, dict]:
    """Path -> detail of the files taken over whose copy still lies in the
    inbox, no job made yet."""
    async with async_session() as session:
        rows = (await session.execute(
            select(ArchiveFile.path, ArchiveFile.detail).where(
                ArchiveFile.path.in_([b["path"] for b in batch]), ArchiveFile.taken_at.is_not(None)))).all()
    return {path: detail for path, detail in rows
            if (detail or {}).get("copy") and await asyncio.to_thread(os.path.isfile, detail["copy"])}


async def _settle_batch(batch: list[dict], run: _Run, api_key: str | None) -> None:
    """Ask Immich about the files read, look up what MediaAssistant knows
    about those it does not hold, then store them."""
    hits = await immich_client.check_checksums([b["sha1"] for b in batch if b["sha1"]], api_key=api_key)
    absent = [b for b in batch if b["sha1"] and hits.get(b["sha1"]) is None]
    for b in absent:
        if b["sha256"] is None:  # checked before the register was asked (v3.12.0)
            run.bytes_total += b["size"]
            _sha1, b["sha256"], _problem = await asyncio.to_thread(
                _hash_blocking, b["path"], b["size"], b["mtime_ns"], run)
    known = await archive_known.look_up([b["sha256"] for b in absent], api_key=api_key)
    waiting = await _waiting_in_inbox(absent) if absent else {}
    now = datetime.now()
    rows = []
    for b in batch:
        hit = hits.get(b["sha1"]) if b["sha1"] else None
        detail = None
        if not b["sha1"]:
            finding = "unreadable"
        elif hit is not None:
            finding = "trashed" if hit["isTrashed"] else "in_immich"
        else:
            about = known.get(b["sha256"]) or archive_known.Known("missing")
            finding, detail = about.finding, about.detail
            if b["path"] in waiting and finding != "pending":
                finding, detail = "pending", waiting[b["path"]]
        rows.append({"path": b["path"], "size": b["size"], "mtime_ns": b["mtime_ns"], "sha1": b["sha1"],
                     "sha256": b["sha256"], "finding": finding, "detail": detail,
                     "asset_id": hit["id"] if hit else None, "account": run.account,
                     "note": b["note"], "checked_at": now, "deleted_at": None, "accept_similar": False})
    async with async_session() as session:
        stmt = insert(ArchiveFile).values(rows)
        columns = {c: stmt.excluded[c] for c in ("size", "mtime_ns", "sha1", "sha256", "finding", "detail",
                                                 "asset_id", "account", "note", "checked_at", "deleted_at")}
        # The user's choice holds for the content it was made for.
        columns["accept_similar"] = case((ArchiveFile.sha256 == stmt.excluded.sha256, ArchiveFile.accept_similar),
                                         else_=False)
        stmt = stmt.on_conflict_do_update(index_elements=[ArchiveFile.path], set_=columns)
        await session.execute(stmt)
        await session.commit()


async def _check(run: _Run, api_key: str | None) -> dict:
    folder = run.folder
    run.phase = "listing"
    listing = await asyncio.to_thread(_list_blocking, folder, await _managed_ids(), lambda: run.cancel)
    async with async_session() as session:
        known = {p: (s, m, h, h256) for p, s, m, h, h256 in (await session.execute(
            select(ArchiveFile.path, ArchiveFile.size, ArchiveFile.mtime_ns, ArchiveFile.sha1, ArchiveFile.sha256)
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
            sha1, sha256 = cached[2:]
            reused += 1
        else:
            sha1, sha256, note = await asyncio.to_thread(_hash_blocking, path, size, mtime_ns, run)
            if sha1 is None and note is None:
                break
            if sha1 is None:
                unreadable += 1
        batch.append({"path": path, "size": size, "mtime_ns": mtime_ns, "sha1": sha1, "sha256": sha256, "note": note})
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
# Taking over into an inbox
# ---------------------------------------------------------------------------

def _can_take(path: str, size: int) -> bool:
    """Would an inbox read this file? Anything else would lie there forever."""
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTENSIONS and size <= MAX_FILE_SIZE


async def _takeable(folder: str, account: int, finding: str, ids: list[int] | None) -> list[ArchiveFile]:
    where = [_under(folder), ArchiveFile.finding == finding, ArchiveFile.account == account]
    async with async_session() as session:
        rows = (await session.execute(select(ArchiveFile).where(*where).order_by(ArchiveFile.path))).scalars().all()
    chosen = None if ids is None else set(ids)
    return [r for r in rows if _can_take(r.path, r.size) and r.sha256 and (chosen is None or r.id in chosen)]


async def inboxes() -> list[dict]:
    """The folders a file can be taken over into: active inboxes of active sets."""
    async with async_session() as session:
        rows = (await session.execute(
            select(InboxDirectory.id, InboxDirectory.path, InboxDirectory.label, ProcessingSet.name)
            .join(ProcessingSet, ProcessingSet.id == InboxDirectory.set_id)
            .where(InboxDirectory.active, ProcessingSet.active)
            .order_by(ProcessingSet.position, InboxDirectory.id))).all()
    return [{"id": i, "path": path, "label": label, "set": name} for i, path, label, name in rows]


def _inbox_dir(inbox: str, folder: str, path: str) -> str:
    """Where a file goes: the folders below the chosen one, its own name
    included — "old/Trips" checked, "Trips/Lake/x.jpg" in the inbox. Tags
    and albums from folders come out as if it had been copied by hand."""
    top = "" if folder == ARCHIVE_ROOT else os.path.basename(folder)
    below = os.path.relpath(os.path.dirname(path), folder)
    return os.path.normpath(os.path.join(inbox, top, below))


async def _take(run: _Run, rows: list[ArchiveFile], finding: str, inbox: dict) -> dict:
    run.phase, run.reading_since = "copying", time.time()
    run.files_total, run.bytes_total = len(rows), sum(r.size for r in rows)
    despite = finding in archive_known.DESPITE_SIMILAR
    taken = taken_bytes = 0
    kept: dict[str, int] = {}
    seen: set[str] = set()
    for start in range(0, len(rows), TAKE_PACKAGE):
        if run.cancel:
            break
        package = rows[start:start + TAKE_PACKAGE]
        busy = await archive_known.open_contents([r.sha256 for r in package])
        # Before the copies are there: the inbox may be read at any moment.
        await _store_rows({r.id: {"accept_similar": despite} for r in package if r.sha256 not in busy})
        for r in package:
            if run.cancel:
                break
            run.current = relative(r.path)
            run.files_done += 1
            run.bytes_done += r.size
            user_actions.progress(run.action, run.files_done, run.files_total)
            if r.sha256 in busy or r.sha256 in seen:
                # In hand already, or the same picture a second time in this folder.
                kept["in_hand"] = kept.get("in_hand", 0) + 1
                await _store_rows({r.id: {"finding": "pending", "detail": {"state": "in_hand"}, "note": None}})
                continue
            if not await asyncio.to_thread(_unchanged_blocking, r.path, r.size, r.mtime_ns):
                kept["changed"] = kept.get("changed", 0) + 1
                await _store_rows({r.id: {"note": "changed_not_taken", "accept_similar": False}})
                continue
            try:
                copied = await fileops.copy_from_archive(
                    r.path, _inbox_dir(inbox["path"], run.folder, r.path), sha256=r.sha256, actor="user:archive",
                    reason="aus der alten Ablage übernommen")
            except fileops.StorageUnavailable:
                raise
            except fileops.FileOpError as exc:
                kept["failed"] = kept.get("failed", 0) + 1
                await _store_rows({r.id: {"note": str(exc)[:300], "accept_similar": False}})
                continue
            seen.add(r.sha256)
            await _store_rows({r.id: {"finding": "pending", "taken_at": datetime.now(), "note": None,
                                      "detail": {"state": "inbox", "copy": copied.location}}})
            taken += 1
            taken_bytes += r.size
    return {"mode": "take", "taken": taken, "taken_bytes": taken_bytes, "kept": kept, "candidates": len(rows),
            "finding": finding, "inbox": inbox["path"]}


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


async def _work(run: _Run, job):
    """Carry out `job(api_key)`: the check, the removal or the take-over."""
    global _run
    _run = run
    what = {"check": "Prüfung", "delete": "Löschen", "take": "Übernehmen in den Eingang"}[run.kind]
    await log_info(LOG_SOURCE, f"Alte Ablage: {what} beginnt: {relative(run.folder) or '/'}",
                   f"{run.folder}, Konto {run.account or 'Einstellungen'}")
    result = error = None
    try:
        api_key = await _api_key(run.account)
        # A wrong key or an Immich that does not answer shows before hours of reading.
        await immich_client.check_checksums(["A" * 27 + "="], api_key=api_key)
        result = await job(api_key)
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
    if run.kind == "take":
        await log_info(LOG_SOURCE, f"Alte Ablage: Übernehmen {'abgebrochen' if run.cancel else 'fertig'}: "
                                   f"{relative(run.folder) or '/'}",
                       f"{result['taken']} von {result['candidates']} nach {result['inbox']} kopiert "
                       f"({result['taken_bytes'] // 2**20} MB), übersprungen {result['kept'] or 0}; {took}")
        return user_actions.note("take_cancelled" if run.cancel else "take_done", "info" if run.cancel else "success",
                                 taken=result["taken"], kept=sum(result["kept"].values()), inbox=result["inbox"])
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
    return user_actions.start(action, lambda: _work(run, lambda api_key: _check(run, api_key)))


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
    return user_actions.start(action, lambda: _work(run, lambda api_key: _delete(run, api_key, prune)))


async def start_take(rel: str, account: int, finding: str, ids: list[int] | None, expected: int,
                     inbox_id: int) -> dict:
    """Copy files of the last check into an inbox: those of `ids`, or all of
    one finding. Refused when their number is no longer the one shown."""
    if _busy():
        raise Refused("busy")
    folder = await resolve_folder(rel)
    await _api_key(account)
    if finding not in archive_known.TAKEABLE:
        raise Refused("nothing_to_take")
    inbox = next((i for i in await inboxes() if i["id"] == inbox_id), None)
    if inbox is None:
        raise Refused("inbox_missing")
    problem = await storage.unavailable([inbox["path"]])
    if problem is not None or not await asyncio.to_thread(os.path.isdir, inbox["path"]):
        raise Refused("inbox_unavailable", inbox=inbox["path"])
    rows = await _takeable(folder, account, finding, ids)
    if not rows:
        raise Refused("nothing_to_take")
    if len(rows) != expected:
        raise Refused("changed", expected=expected, found=len(rows))
    free = (await asyncio.to_thread(shutil.disk_usage, inbox["path"])).free
    if free < sum(r.size for r in rows) + TAKE_RESERVE:
        raise Refused("no_space", inbox=inbox["path"])
    action = user_actions.new(PAGE, "archive_take", relative(folder) or "/", [ACTION_KEY], lane=LANE)
    run = _Run("take", folder, account, action)
    return user_actions.start(action, lambda: _work(run, lambda _key: _take(run, rows, finding, inbox)))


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
    out = {r.key.split(":", 1)[1]: {"finished": r.finished_at.isoformat(timespec="seconds") if r.finished_at else None,
                                    "error": r.error, **(r.result or {})} for r in rows}
    if "check" in out and out["check"].get("folder") is not None:
        # As of now: deleting and taking over change what the check found.
        folder = os.path.normpath(os.path.join(ARCHIVE_ROOT, out["check"]["folder"]))
        out["check"].update(counts=await counts(folder), recheck=await old_rows(folder))
    return out


async def old_rows(folder: str) -> int:
    """Files of an earlier version's check that say "missing" without the
    register having been asked: a new check looks them up."""
    async with async_session() as session:
        return (await session.execute(select(func.count()).select_from(ArchiveFile).where(
            _under(folder), ArchiveFile.finding == "missing", ArchiveFile.sha256.is_(None)))).scalar() or 0


async def status() -> dict:
    return {"mounted": mounted(), "root": ARCHIVE_ROOT, "running": progress(), "last": await last_results()}


SORTS = {"path": ArchiveFile.path, "size": ArchiveFile.size}


async def files_page(rel: str, finding: str, page: int, per_page: int = 100, sort: str = "path",
                     desc: bool = False, texts: dict | None = None) -> dict:
    """One page of the files below a folder, of one finding or all. `texts`:
    the page's i18n section, for what is known about a file."""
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
        sizes = (await session.execute(select(ArchiveFile.path, ArchiveFile.size).where(
            *where, ArchiveFile.sha256.is_not(None)))).all() if finding in archive_known.TAKEABLE else []
    web = await immich_client.get_immich_web_url()

    def asset_url(r):
        asset = r.asset_id or (r.detail or {}).get("asset")
        return f"{web}/photos/{asset}" if asset and web and r.finding != "missing" else None

    take = [size for path, size in sizes if _can_take(path, size)]
    return {"folder": relative(folder), "finding": finding if finding in FINDINGS else "", "page": page,
            "pages": pages, "total": total, "counts": await counts(folder),
            "take": {"files": len(take), "bytes": sum(take)},
            "files": [{"id": r.id, "path": os.path.relpath(r.path, folder), "size": r.size, "finding": r.finding,
                       "note": r.note, "known": archive_known.describe(r.detail, texts or {}),
                       "take": r.finding in archive_known.TAKEABLE and bool(r.sha256) and _can_take(r.path, r.size),
                       "asset_url": asset_url(r),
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
