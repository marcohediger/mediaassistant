import asyncio
import io
import os
import subprocess
from datetime import datetime

import imagehash
from PIL import Image
from pillow_heif import register_heif_opener
from sqlalchemy import select

register_heif_opener()

import logging

from config import config_manager
from inputs.common import VIDEO_EXTENSIONS
from models import Job
from system_logger import log_info, log_warning

_orphan_logger = logging.getLogger("mediaassistant.pipeline.ia02.orphan")


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tiff", ".tif", ".webp", ".gif", ".bmp", ".dng", ".cr2", ".nef", ".arw"}
RAW_EXTENSIONS = {".dng", ".cr2", ".nef", ".arw"}


# Jobs that can be the original of a duplicate. A job in 'duplicate' status is
# itself a copy — never use it as the "original". This prevents circular
# references on retry: job A was done, poller created duplicate B of A, then
# retrying A would match B and mark A as duplicate of its own duplicate.
# Also excluded: 'orphan', 'queued', 'deleted', 'resolving', 'skipped'.
_ORIGINAL_STATES = ("done", "review", "processing", "error")

# Held while a job settles on its original (_claim_original).
_claim_lock = asyncio.Lock()


# Format quality preference for duplicate resolution.
# Higher = preferred as original. RAW > HEIC > TIFF > JPEG > others.
_FORMAT_SCORE = {
    ".dng": 5, ".cr2": 5, ".nef": 5, ".arw": 5,   # RAW
    ".heic": 4, ".heif": 4,                          # Apple native, less lossy
    ".tiff": 3, ".tif": 3,                           # lossless
    ".jpg": 2, ".jpeg": 2,                           # lossy but standard
    ".png": 1, ".webp": 1, ".gif": 1, ".bmp": 1,    # often screenshots
}


def _quality_score(job) -> tuple:
    """Compute a comparable quality score from IA-01 + IA-07 data.

    Returns a tuple that can be compared with > to determine which file
    is "better". Higher values win. The tuple elements are compared
    left-to-right (most important first):

      1. format_score   — RAW > HEIC > TIFF > JPEG > PNG/WebP
      2. pixel_count    — width × height (resolution)
      3. metadata_score — richer metadata = preferred (GPS, date, camera,
                          keywords, description). This comes BEFORE file
                          size so that a file with GPS+keywords wins over
                          a slightly larger file without metadata.
      4. file_size      — larger = less compressed (tiebreaker)

    Available at IA-02 time because IA-01 runs first. IA-07 data is
    used opportunistically (available on retries / re-evaluations but
    not on first-time processing).
    """
    sr = job.step_result or {}
    ia01 = sr.get("IA-01") or {}
    ia07 = sr.get("IA-07") or {}

    w = ia01.get("width") or 0
    h = ia01.get("height") or 0
    pixels = w * h
    size = ia01.get("file_size") or 0
    ext = os.path.splitext(job.filename)[1].lower() if job.filename else ""
    fmt = _FORMAT_SCORE.get(ext, 0)

    # Metadata richness score — counts available metadata fields.
    # A file with GPS+date+camera+keywords is clearly more valuable
    # than a bare file with the same pixels.
    meta = 0
    if ia01.get("has_exif"):
        meta += 1
    if ia01.get("gps"):
        meta += 2  # GPS is particularly valuable
    if ia01.get("date"):
        meta += 1
    if ia01.get("make") or ia01.get("model"):
        meta += 1
    # Keywords and description from IA-07 (if pipeline has run)
    kw = ia07.get("keywords_written") or []
    if len(kw) > 0:
        meta += min(len(kw), 5)  # cap at 5 to not over-weight
    if ia07.get("description_written"):
        meta += 2

    # File size is a better quality proxy than raw pixel count because
    # it accounts for BOTH resolution AND compression. A 4032x3024
    # JPEG at 100KB is heavily compressed and worse than a 2048x1536
    # JPEG at 500KB. File size comes BEFORE pixels in the score.
    #
    # Logarithmic scaling: files within ~7% of each other get the
    # same bucket (log2 * 10). This is percentage-based, so 50KB
    # difference matters at 200KB (25%) but not at 10MB (0.5%).
    import math
    size_log = int(math.log2(max(size, 1)) * 10)

    # Negative job ID: lower ID = older = processed first = preferred
    # as tiebreaker when all other scores are equal.
    job_id = -(job.id or 0)

    return (fmt, size_log, pixels, meta, job_id)


def _capture_time(ia01: dict) -> datetime | None:
    try:
        return datetime.strptime(str(ia01.get("date") or "")[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def seconds_apart(a: dict, b: dict) -> int | None:
    """How much later `a` was taken than `b` (IA-01 results), in seconds, when
    the same camera took both at different moments: two pictures, however
    alike they look. None when it does not say so — another or no camera, no
    date, or the same second. Live 2026-12-18: 146 shots of a series were
    set aside because the one before looked the same (pHash distance 0)."""
    if not a.get("model") or a.get("model") != b.get("model"):
        return None
    taken_a, taken_b = _capture_time(a), _capture_time(b)
    if taken_a is None or taken_b is None:
        return None
    return int((taken_a - taken_b).total_seconds()) or None


async def _accepted_from_archive(job, session) -> bool:
    """The user took this content from the old archive although a similar
    picture is there (archive_check.start_take): compare content only."""
    if not job.file_hash:
        return False
    from models import ArchiveFile
    return (await session.execute(select(ArchiveFile.id).where(
        ArchiveFile.sha256 == job.file_hash, ArchiveFile.accept_similar.is_(True)).limit(1))).first() is not None


def _compute_phash(filepath: str) -> str | None:
    """Compute perceptual hash for an image file.

    HEIC/HEIF is supported via pillow-heif. For RAW formats (DNG, CR2, NEF, ARW)
    the embedded PreviewImage is extracted via ExifTool as fallback.
    """
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        return None
    try:
        img = Image.open(filepath)
        return str(imagehash.phash(img))
    except Exception:
        # Fallback for RAW formats: extract preview via ExifTool
        if ext in RAW_EXTENSIONS:
            return _phash_from_preview(filepath)
        return None


def _compute_video_phash(frame_paths: list[str]) -> str | None:
    """Compute average perceptual hash from video frame images.

    Each frame gets its own pHash (8x8 bool matrix). The average is computed
    by majority vote across all frames: a bit is set if >50% of frames have it set.
    """
    import numpy as np
    if not frame_paths:
        return None
    hash_arrays = []
    for path in frame_paths:
        try:
            img = Image.open(path)
            h = imagehash.phash(img)
            hash_arrays.append(h.hash.astype(float))
        except Exception:
            continue
    if not hash_arrays:
        return None
    avg = np.mean(hash_arrays, axis=0) > 0.5
    return str(imagehash.ImageHash(avg))


def _phash_from_preview(filepath: str) -> str | None:
    """Extract embedded PreviewImage via ExifTool and compute pHash from it."""
    try:
        result = subprocess.run(
            ["exiftool", "-b", "-PreviewImage", filepath],
            capture_output=True, timeout=15,
        )
        if result.stdout:
            img = Image.open(io.BytesIO(result.stdout))
            return str(imagehash.phash(img))
    except Exception:
        pass
    return None


async def _file_exists(job_entry) -> bool:
    """Does the job still have its file (on disk or in Immich)? A file at its
    path counts only if the register does not give that place to another job
    the job does not share it with: a file read in again belongs to the new
    job (fileops takes the place over), the old job has nothing left there.
    Live 2026-12-07: the new job became a duplicate of its own file."""
    path = job_entry.target_path or job_entry.original_path
    if path and path.startswith("immich:"):
        from immich_client import asset_exists
        asset_id = path[7:]
        return await asset_exists(asset_id)
    if not path or not os.path.exists(path):
        return False
    from database import async_session
    from file_operations import present_owners
    from models import AssetRef
    location = os.path.abspath(os.path.normpath(path))
    owner = (await present_owners([location])).get(location)
    if owner is None or owner == job_entry.id:
        return True
    async with async_session() as session:
        return (await session.execute(select(AssetRef.id).where(
            AssetRef.location == location, AssetRef.job_id == job_entry.id))).first() is not None


async def _claim_original(job, candidate) -> bool:
    """Settle on `candidate` as the original of `job` — False if it is on its
    way to become a duplicate itself. Its status says so only when its file
    has arrived in the duplicate folder, which takes many seconds on a busy
    disk. Without this, two equal files processed at the same moment became
    duplicates of each other and none was filed (live MA-2026-125015 /
    -125016). One job settles at a time, so the first one is the duplicate
    and the other goes on. The note goes with the job's run, after its status
    is committed: whoever finds no note reads the committed status."""
    import pipeline
    from database import async_session
    async with _claim_lock:
        if pipeline.duplicate_of(candidate.id) is not None:
            return False
        async with async_session() as session:
            status = (await session.execute(
                select(Job.status).where(Job.id == candidate.id))).scalar_one_or_none()
        if status not in _ORIGINAL_STATES:
            return False
        pipeline.note_duplicate_of(job.id, candidate.id)
        return True


async def _become_duplicate(job, session, candidate, match_type: str, distance: int = 0) -> dict | None:
    """Make `job` a duplicate of `candidate`; the IA-02 result, or None if
    `candidate` cannot be the original (no file, or a duplicate itself)."""
    if not await _file_exists(candidate):
        # Likely because it is being retried right now (path in transition
        # from /library/error to /app/data/reprocess) or the user deleted the
        # file manually. Operational noise, not a real issue → DEBUG-level
        # only, not the system_logs WARNING level that surfaces in the UI.
        _orphan_logger.debug("Orphan candidate %s for job %s: file missing at %s",
                             candidate.debug_key, job.debug_key, candidate.target_path or candidate.original_path)
        return None
    if not await _claim_original(job, candidate):
        return None
    try:
        folder = await _handle_duplicate(job, session, candidate, match_type, distance)
    except BaseException:
        if job.status != "duplicate":
            # The job goes on as an original (or stops): others may match it.
            import pipeline
            pipeline.note_duplicate_of(job.id, None)
        raise
    return {
        "status": "duplicate",
        "match_type": match_type,
        **({"phash_distance": distance} if match_type == "similar" else {}),
        "original_debug_key": candidate.debug_key,
        "original_path": candidate.target_path or candidate.original_path,
        **folder,
    }


async def execute(job, session) -> dict:
    """IA-02: Duplikat-Erkennung — SHA256 (exakt) + pHash (ähnlich)."""
    if not await config_manager.is_module_enabled("duplikat_erkennung"):
        return {"status": "skipped", "reason": "module disabled", **await _folder_record(job)}

    image_path = job.original_path

    # --- Stage 1: SHA256 exact match ---
    # Auch gegen fehlerhafte Jobs matchen → landet im Duplikat-Review
    file_hash = job.file_hash
    if file_hash:
        # Use indexed file_hash column — fast lookup even with 150k+ jobs
        result = await session.execute(
            select(Job).where(
                Job.file_hash == file_hash,
                Job.id != job.id,
                Job.status.in_(_ORIGINAL_STATES),
            ).limit(10)
        )
        candidates = result.scalars().all()
        for existing in candidates:
            found = await _become_duplicate(job, session, existing, "exact")
            if found:
                return found

    if await _accepted_from_archive(job, session):
        # Its pHash is recorded all the same: later pictures are compared with it.
        phash_str = await asyncio.to_thread(_compute_phash, image_path)
        if phash_str:
            job.phash = phash_str
            await session.commit()
        await log_info("IA-02", f"{job.debug_key} Ähnliche Bilder nicht verglichen",
                       "vom Benutzer aus der alten Ablage übernommen, obwohl ein ähnliches Bild da ist")
        return {"status": "ok", "phash": phash_str, "similar_accepted": True, **await _folder_record(job)}

    # --- Stage 1.5: JPG+RAW Paar-Erkennung ---
    # Wenn raw_jpg_keep_both=True → beide Dateien unabhängig verarbeiten (kein Duplikat)
    # Wenn raw_jpg_keep_both=False → Paar als Duplikat erkennen → landet im Review
    raw_jpg_keep_both = await config_manager.get("duplikat.raw_jpg_pair", True)
    if not raw_jpg_keep_both:
        basename = os.path.splitext(job.filename)[0]
        ext = os.path.splitext(job.filename)[1].lower()
        jpg_exts = {".jpg", ".jpeg"}
        is_raw = ext in RAW_EXTENSIONS
        is_jpg = ext in jpg_exts

        if is_raw or is_jpg:
            # Suche nach Job mit gleichem Basisnamen aber anderer Endung (JPG↔RAW)
            result = await session.execute(
                select(Job).where(
                    Job.id != job.id,
                    Job.status.in_(_ORIGINAL_STATES),
                    Job.filename.like(f"{basename}.%"),
                )
            )
            for candidate in result.scalars().all():
                cand_ext = os.path.splitext(candidate.filename)[1].lower()
                # JPG sucht RAW-Partner und umgekehrt
                if (is_jpg and cand_ext in RAW_EXTENSIONS) or (is_raw and cand_ext in jpg_exts):
                    found = await _become_duplicate(job, session, candidate, "raw_jpg_pair")
                    if found:
                        return found

    # --- Stage 2: Perceptual hash (pHash) similarity ---
    phash_str = await asyncio.to_thread(_compute_phash, image_path)
    if phash_str:
        job.phash = phash_str
        await session.commit()

        threshold = int(await config_manager.get("duplikat.phash_threshold", 3))
        current_hash = imagehash.hex_to_hash(phash_str)

        # Only compare within the same media type: images vs images,
        # videos vs videos. A video frame thumbnail and a photo can
        # have similar pHash values but are fundamentally different files.
        current_ext = os.path.splitext(job.filename)[1].lower() if job.filename else ""
        current_is_video = current_ext in VIDEO_EXTENSIONS

        # Query only necessary columns for pHash comparison (not full Job objects)
        # Process in batches to avoid loading 150k+ rows into memory at once
        BATCH_SIZE = 5000
        offset = 0
        found_duplicate = None

        while not found_duplicate:
            result = await session.execute(
                select(Job.id, Job.phash, Job.debug_key, Job.target_path, Job.original_path, Job.immich_asset_id, Job.filename).where(
                    Job.phash.isnot(None),
                    Job.id != job.id,
                    Job.status.in_(_ORIGINAL_STATES),
                ).offset(offset).limit(BATCH_SIZE)
            )
            rows = result.all()
            if not rows:
                break

            for row in rows:
                try:
                    candidate_hash = imagehash.hex_to_hash(row.phash)
                    distance = int(current_hash - candidate_hash)
                except Exception:
                    continue

                if distance <= threshold:
                    # Skip cross-media-type matches (image vs video)
                    cand_ext = os.path.splitext(row.filename or "")[1].lower()
                    cand_is_video = cand_ext in VIDEO_EXTENSIONS
                    if current_is_video != cand_is_video:
                        continue

                    # Load full Job object only for the match
                    candidate = await session.get(Job, row.id)
                    if candidate:
                        found_duplicate = await _become_duplicate(job, session, candidate, "similar", distance)
                        if found_duplicate:
                            break

            offset += BATCH_SIZE

        if found_duplicate:
            return found_duplicate


    return {"status": "ok", "phash": phash_str, **await _folder_record(job)}


async def execute_video_phash(job, session) -> dict | None:
    """Post-IA-04 video pHash check: compute average pHash from extracted frames
    and check for similar duplicates. Returns duplicate result or None."""
    if not await config_manager.is_module_enabled("duplikat_erkennung"):
        return None

    # Only for videos that don't have a pHash yet
    ext = os.path.splitext(job.filename)[1].lower()
    if ext not in VIDEO_EXTENSIONS or job.phash:
        return None

    # Get frame paths from IA-04 result
    step_results = job.step_result or {}
    ia04 = step_results.get("IA-04", {})
    frame_paths = ia04.get("temp_paths") or []
    if not frame_paths:
        single = ia04.get("temp_path")
        if single:
            frame_paths = [single]
    if not frame_paths:
        return None

    # Compute average pHash from frames
    phash_str = await asyncio.to_thread(_compute_video_phash, frame_paths)
    if not phash_str:
        return None

    job.phash = phash_str
    await session.commit()
    if await _accepted_from_archive(job, session):
        return None

    # Check against existing pHashes — only compare videos with videos
    threshold = int(await config_manager.get("duplikat.phash_threshold", 3))
    current_hash = imagehash.hex_to_hash(phash_str)

    BATCH_SIZE = 5000
    offset = 0

    while True:
        result = await session.execute(
            select(Job.id, Job.phash, Job.debug_key, Job.target_path, Job.original_path, Job.immich_asset_id, Job.filename).where(
                Job.phash.isnot(None),
                Job.id != job.id,
                Job.status.in_(_ORIGINAL_STATES),
            ).offset(offset).limit(BATCH_SIZE)
        )
        rows = result.all()
        if not rows:
            break

        for row in rows:
            try:
                candidate_hash = imagehash.hex_to_hash(row.phash)
                distance = int(current_hash - candidate_hash)
            except Exception:
                continue

            if distance <= threshold:
                # Only compare videos with videos (not with images)
                cand_ext = os.path.splitext(row.filename or "")[1].lower()
                if cand_ext not in VIDEO_EXTENSIONS:
                    continue

                candidate = await session.get(Job, row.id)
                if candidate:
                    found = await _become_duplicate(job, session, candidate, "similar", distance)
                    if found:
                        return found

        offset += BATCH_SIZE

    return None



async def _folder_record(job) -> dict:
    """The raw folder below the inbox, recorded as step_result['IA-02']
    ['folder_path'] while the path still shows it (the file may move to the
    duplicate folder or to reprocess/ later). Tags and albums are derived
    from it when they are written (folder_path.py), so a set's options and
    later rule changes apply to it."""
    from folder_path import folder_path_of
    rel = await folder_path_of(job, {})
    return {"folder_path": rel} if rel else {}


async def _handle_duplicate(job, session, original, match_type: str, distance: int) -> dict:
    """Move duplicate file to duplicates/ directory and write .log file.

    Returns the folder record (_folder_record) taken before the move, for
    the caller's step result.
    """
    original_path = original.target_path or original.original_path
    if match_type == "exact":
        desc = f"Exact duplicate of: {original_path} ({original.debug_key})"
    else:
        desc = f"Similar to: {original_path} ({original.debug_key}, pHash distance: {distance})"

    # Record the folder before the file moves (the path breaks after the
    # move). Only the raw folder: whether it becomes tags or albums is
    # decided by the set's options when they are written.
    folder = await _folder_record(job)

    # Dry-run: detect but don't move
    if job.dry_run:
        job.status = "duplicate"
        # Clear any pre-existing warning message left over from a prior
        # run (e.g. retry where the previous run had a soft warning) —
        # a duplicate aborts the pipeline before the steps that produce
        # warnings, so the message is no longer truthful.
        job.error_message = None
        await log_info("IA-02", f"{job.debug_key} [dry-run] {desc}")
        return folder

    # Move through fileops: the name in duplicates/ is reserved atomically
    # (never overwrites, R-06), the content is verified before the source
    # goes, and the register records where the file is now. The caller's
    # session holds no uncommitted writes here; the job fields below are set
    # in memory and committed by run_pipeline.
    import fileops
    from file_operations import get_duplicate_dir
    dup_dir = await get_duplicate_dir(job)
    source_path = job.original_path
    if os.path.dirname(os.path.abspath(source_path)) == os.path.abspath(dup_dir):
        # Resumed: an earlier run already moved it (reprocess.follow_duplicate_move).
        dup_path = source_path
    else:
        await log_info(
            "IA-02",
            f"{job.debug_key} Verschieben in den Duplikat-Ordner beginnt",
            f"src={source_path} dst={dup_dir}",
        )
        try:
            moved = await fileops.move(job, source_path, dup_dir + os.sep, actor="IA-02", kind="local")
        except Exception as exc:
            await log_warning(
                "IA-02",
                f"{job.debug_key} Verschieben in den Duplikat-Ordner fehlgeschlagen",
                f"src={source_path} error={type(exc).__name__}: {exc}",
            )
            raise
        dup_path = moved.location
        await log_info(
            "IA-02",
            f"{job.debug_key} In den Duplikat-Ordner verschoben",
            f"dst={dup_path} (fileops #{moved.op_id})",
        )

    # Write .log file
    log_lines = [
        f"Debug-Key: {job.debug_key}",
        f"File: {job.filename}",
        f"Original: {source_path}",
        f"Duplicate type: {match_type}",
        f"Reference: {desc}",
        f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    log_path = dup_path + ".log"
    await asyncio.to_thread(_write_log, log_path, "\n".join(log_lines))

    # Update job status. original_path follows the file as well: it names
    # where the file is, never the inbox path it left (R-01/R-02).
    job.status = "duplicate"
    job.target_path = dup_path
    job.original_path = dup_path
    # Clear any pre-existing warning message — a duplicate aborts the
    # pipeline before the steps that produce warnings, so the message
    # would otherwise outlive its referent.
    job.error_message = None

    await log_info("IA-02", f"{job.debug_key} {desc}"
                   + (f" [Ordner: {folder['folder_path']}]" if folder else ""))

    # Clean up empty parent directories in inbox (best-effort, file is already moved)
    try:
        if job.source_inbox_path:
            from pipeline.step_ia08_sort import _cleanup_empty_dirs
            source_dir = os.path.dirname(source_path)
            await asyncio.to_thread(_cleanup_empty_dirs, source_dir, job.source_inbox_path)
    except Exception as e:
        await log_warning("IA-02", f"{job.debug_key} Cleanup nach Duplikat-Move fehlgeschlagen: {e}")

    return folder


def _write_log(path: str, content: str):
    """Write the companion .log; never overwrite one that is already there
    (it describes another file that had this name before)."""
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(content)
    except FileExistsError:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n\n" + content)
