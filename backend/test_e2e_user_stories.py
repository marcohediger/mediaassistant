"""E2E User-Story Tests — Release-Gate fuer MediaAssistant.

Jede Story schickt eine ECHTE Datei durch den GANZEN Flow gegen das
Dev-System (echtes Immich, echte Pipeline, echte DB) und verifiziert
das Endergebnis.

PFLICHT vor jedem Release:
  docker exec mediaassistant-dev python /app/test_e2e_user_stories.py

Alle Stories muessen PASS sein. Ein FAIL blockiert den Release.

Stories:
  US-1:  Inbox → Immich (volle Pipeline)
  US-2:  Inbox → Lokale Ablage
  US-3:  Immich-Poller (Handy-Upload simuliert)
  US-4:  Poller ignoriert eigene MA-Uploads (Register + Upload-Marker, R-24)
  US-5:  Duplikat Keep (zwei verschiedene Assets)
  US-6:  Duplikat Keep Shared-Asset (gleiche immich_asset_id)
  US-7:  Batch-Clean
  US-8:  Kein Duplikat → volle Pipeline
  US-9:  Retry nach Fehler
  US-10: Folder-Tags → Album in Immich
  US-11 … US-14: pHash-Duplikat, Keep mit Tag-Merge, Batch-Clean
  US-15: Neu ausführen: Geocoding neu → Immich-Tags (API), US-15b gleicher Ort
  US-16: Neu ausführen: Immich-Job ohne lokale Kopie (Arbeitskopie), Variante "ersetzen"
  US-17: Neu ausführen: Ablage, Geocoding neu, Vorlage mit {CITY}
  US-18 … US-20: Ausführung nach Abhängigkeiten (parallel, Grenzen, kein doppelter Lauf)
  US-21: Tag-Gruppen: Datei aus einem Unterordner mit GPS → fünf Wurzeln als Baum in Immich
  US-22: Tag-Gruppen nachträglich eingeschaltet → Neu ausführen IA-07+IA-08 (API) ersetzt MAs flache Tags
  US-23 … US-27: Dienst bzw. Laufwerk fehlt → Pipeline pausiert, Job wartet
  US-28: Ausgewählte Jobs löschen (Job-Liste, auch „Alle Treffer“)
  US-29: Fehler quittieren (Dashboard, Filter, Aufheben, erneut gescheitert)
  US-30: Sprache der Inhalte: Deutsch (Schweiz) ohne ß, dann Englisch; alter Job veraltet
  US-36: Duplikat-Gruppe ganz löschen („Alle löschen“): nur die gezeigten Dateien, alles in einen Papierkorb
  US-37: Datenbank ausgelastet → Job wartet, Pipeline pausiert, kein Fehler
  US-38: Datei eines Fehler-Jobs neu eingelesen → kein Duplikat des Fehler-Jobs
  US-39: Duplikat-Gruppe mit Original ohne Datei → Empfehlung und Bereinigen nur mit Datei
  US-40: Knöpfe im Hintergrund: Antwort sofort, eine Aktion nach der anderen, doppelter Klick abgelehnt
  US-41: Videos ohne Schreibzugriff (.mts, .wmv, .webm, .m2ts) → eingelesen, KI-Bilder, Tags in Immich bzw. Sidecar
  US-42: Zwei Spender teilen eine Datei im Duplikat-Ordner → Auflösen lässt keinen Rest ohne Job liegen
  US-43: Alte Ablage: Original eines Bilds in Immich erkannt und gelöscht, die anderen bleiben
  US-44: Duplikat-Seite nennt Dauer, Bildrate und weitere Angaben zweier ähnlicher Videos
  US-45: Immich antwortet beim Upload zu spät (grosses Video) -> Job fertig, Retry schickt nichts doppelt
  US-46: Ein Wort, das auch ein Ort ist → „Schreibweisen zusammenführen“ lässt es, „Falsche Orte korrigieren“
  US-47: Hängender Job, dessen Datei MediaAssistant schon verschoben hat → läuft zu Ende
  US-48: Gleiche Dateien gleichzeitig verarbeitet → genau eine wird abgelegt, die anderen sind ihre Duplikate
"""
import asyncio, contextlib, sys, os, time, shutil, random, hashlib, itertools
sys.path.insert(0, "/app")
os.environ.setdefault("DATABASE_PATH", "/app/data/mediaassistant.db")

PASS, FAIL = [], []
CLEANUP_ASSETS = []
CLEANUP_FILES = []
CLEANUP_JOBS = []

TS = int(time.time())
# Test files live where no filewatcher scans (AGENTS.md): a scan of /inbox
# during the run turned the stories' copies into jobs of the Default Inbox.
# The filewatcher module is switched off as well, but another test running
# at the same time may switch it back on.
E2E_ROOT = f"/app/data/__e2e_{TS}"
INBOX = f"{E2E_ROOT}/inbox"


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f" -- {detail}" if detail else ""))


_IMG_COUNTER = 0

def make_unique_jpg(path, w=640, h=480):
    """Create a structurally unique JPEG (unique SHA256 AND unique pHash).

    Each call produces a visually distinct image by using different
    geometric patterns, colors, and large text. This ensures both
    SHA256 (exact) and pHash (perceptual) are unique across calls.
    """
    global _IMG_COUNTER
    _IMG_COUNTER += 1
    from PIL import Image, ImageDraw
    # Distinct base color per image (spread across hue space)
    hue_offset = (_IMG_COUNTER * 37) % 256
    bg = ((hue_offset + 50) % 256, (hue_offset + 130) % 256, (hue_offset + 200) % 256)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    # Random block layout and colours. A pure counter repeats the same
    # sequence in every run, so a later run produced images with pHash
    # distance 0 to files of earlier runs still in the dev DB/Immich.
    rng = random.Random()
    block_w, block_h = w // 4, h // 4
    for i in range(4):
        for j in range(4):
            if rng.random() < 0.5:
                c = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
                draw.rectangle([i * block_w, j * block_h,
                                (i + 1) * block_w, (j + 1) * block_h], fill=c)
    for _ in range(rng.randint(1, 5)):
        c = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        draw.line([(rng.randint(0, w), 0), (w, rng.randint(0, h))], fill=c, width=15)

    # Large unique text (affects pHash significantly)
    draw.text((20, 20), f"E2E-{_IMG_COUNTER}\n{os.path.basename(path)}\n{time.time()}",
              fill=(255, 255, 255))
    draw.text((w // 2, h // 2), f"#{_IMG_COUNTER}", fill=(0, 0, 0))

    # Random salt for SHA256 uniqueness
    for _ in range(100):
        img.putpixel((random.randint(0, w - 1), random.randint(0, h - 1)),
                     (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)))
    img.save(path, "JPEG", quality=85)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


async def get_job(job_id):
    from database import async_session
    from models import Job
    async with async_session() as session:
        result = await session.execute(
            __import__("sqlalchemy").select(Job).where(Job.id == job_id))
        return result.scalar()


async def asset_exists(asset_id):
    from immich_client import asset_exists as _ae
    return await _ae(asset_id)


async def get_immich_tags(asset_id):
    from immich_client import get_immich_config
    import httpx
    url, key = await get_immich_config()
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{url}/api/assets/{asset_id}", headers={"x-api-key": key})
        if r.status_code != 200:
            return []
        return [t.get("value", "") for t in r.json().get("tags", [])]


async def get_immich_albums(asset_id):
    from immich_client import get_asset_albums
    return await get_asset_albums(asset_id)


_JOB_NO = itertools.count(1)


async def create_and_run_job(filename, original_path, *, use_immich=True,
                             source_inbox_path=INBOX, folder_tags=False,
                             immich_user_id=None, set_id=None):
    """Create a job and run the full pipeline. Returns job_id."""
    from database import async_session
    from models import Job
    from pipeline import run_pipeline

    file_hash = sha256(original_path)

    async with async_session() as session:
        job = Job(
            filename=filename,
            original_path=original_path,
            source_inbox_path=source_inbox_path,
            source_label="E2E-Test",
            status="queued",
            use_immich=use_immich,
            immich_user_id=immich_user_id,
            folder_tags=folder_tags,
            file_hash=file_hash,
            set_id=set_id,
            # A counter, not a random number: two random keys of one run collided.
            debug_key=f"E2E-{TS}-{next(_JOB_NO):04d}",
        )
        session.add(job)
        await session.commit()
        job_id = job.id
        CLEANUP_JOBS.append(job_id)

    await run_pipeline(job_id)
    return job_id


_SAVED_SET_FOLDER_TAGS = []
# What the folder stories (US-10, US-12) leave in Immich besides assets:
# nested tags under "Ordner/" and albums, removed by restore_set_folder_tags.
_FOLDER_STORIES = {"assets": [], "tags": [], "albums": [], "root_existed": None}


async def enable_set_folder_tags():
    """The folder options (tag mode, albums) belong to the processing set.
    Jobs without set_id run under the first set, so it gets nested tags and
    albums, without tag groups (the stories check the "Ordner" tree);
    main() restores what it had."""
    from database import async_session
    from immich_client import list_tags
    from sets import get_set
    if _FOLDER_STORIES["root_existed"] is None:
        _FOLDER_STORIES["root_existed"] = any(t.get("value") == "Ordner" for t in await list_tags())
    async with async_session() as session:
        ps = await get_set(session, None)
        if not _SAVED_SET_FOLDER_TAGS:
            _SAVED_SET_FOLDER_TAGS.append((ps.id, ps.folder_tag_mode, ps.folder_albums, ps.tag_groups))
        ps.folder_tag_mode = "nested"
        ps.folder_albums = True
        ps.tag_groups = False
        await session.commit()
        return ps


async def restore_set_folder_tags():
    """Restore the first set's folder options, then remove the folder
    stories' assets first (a tag deleted while its asset lives would come
    back from the file's TagsList), then their tags and albums."""
    import httpx
    from database import async_session
    from immich_client import delete_asset, delete_tag, get_immich_config, list_tags
    from models import ProcessingSet
    for set_id, mode, albums, groups in _SAVED_SET_FOLDER_TAGS:
        async with async_session() as session:
            ps = await session.get(ProcessingSet, set_id)
            if ps:
                ps.folder_tag_mode, ps.folder_albums, ps.tag_groups = mode, albums, groups
                await session.commit()
    for aid in dict.fromkeys(_FOLDER_STORIES["assets"]):
        try:
            await delete_asset(aid, force=True)
        except Exception as exc:
            print(f"  cleanup: asset {aid}: {exc}")
    try:
        tags = await list_tags()
        for t in tags:
            if t.get("value") in _FOLDER_STORIES["tags"]:
                await delete_tag(t["id"])
        tags = await list_tags()
        root = next((t for t in tags if t.get("value") == "Ordner"), None)
        if root and _FOLDER_STORIES["root_existed"] is False \
                and not any(t.get("parentId") == root["id"] for t in tags):
            await delete_tag(root["id"])
        url, key = await get_immich_config()
        async with httpx.AsyncClient(timeout=30) as c:
            for a in (await c.get(f"{url}/api/albums", headers={"x-api-key": key})).json():
                if a.get("albumName") in _FOLDER_STORIES["albums"]:
                    await c.delete(f"{url}/api/albums/{a['id']}", headers={"x-api-key": key})
    except Exception as exc:
        print(f"  cleanup: folder tags/albums: {exc}")


async def cleanup():
    """Remove what the stories created: Immich assets, jobs with their
    register rows (file_copies, asset_refs; the append-only ledger stays),
    the files those rows name (library, duplicates, trash) with .xmp/.log
    companions, and the sandbox."""
    import fileops
    from database import async_session
    from immich_client import delete_asset
    from models import Job
    from sqlalchemy import or_, select
    from test_support.invariants import delete_test_jobs

    for aid in dict.fromkeys(CLEANUP_ASSETS):
        try:
            await delete_asset(aid, force=True)
        except Exception:
            pass
    async with async_session() as session:
        ids = set(CLEANUP_JOBS) | set((await session.execute(select(Job.id).where(or_(
            Job.debug_key.like(f"E2E-%{TS}%"), Job.original_path.like(f"{E2E_ROOT}/%"))))).scalars().all())
    paths = await delete_test_jobs(ids, locations=list(dict.fromkeys(CLEANUP_ASSETS)),
                                   prefixes=[E2E_ROOT, STORAGE_ROOT])
    for f in list(dict.fromkeys(CLEANUP_FILES + paths)):
        for p in (f, f + ".xmp", f + ".log"):
            try:
                if os.path.isfile(p):
                    os.remove(p)
            except Exception as exc:
                print(f"  cleanup: {p}: {exc}")
        parts = f.split(os.sep)
        if fileops.TRASH_DIRNAME in parts:
            trash_root = os.sep.join(parts[:parts.index(fileops.TRASH_DIRNAME) + 1])
            fileops.prune_empty_dirs_blocking(os.path.dirname(f), trash_root)
    shutil.rmtree(E2E_ROOT, ignore_errors=True)
    shutil.rmtree(STORAGE_ROOT, ignore_errors=True)
    import storage
    from config import config_manager
    await config_manager.set(storage.MARKED_KEY, [r for r in await config_manager.get(storage.MARKED_KEY, []) or []
                                                  if not r.startswith(STORAGE_ROOT)])


async def phone_upload(path, tag):
    """Upload as a phone would: no MediaAssistant marker. Returns the asset id."""
    from immich_client import get_immich_config
    import httpx
    url, key = await get_immich_config()
    async with httpx.AsyncClient(timeout=60) as client:
        with open(path, "rb") as f:
            resp = await client.post(
                f"{url}/api/assets", headers={"x-api-key": key},
                data={"deviceAssetId": f"e2e-{tag}-{TS}", "deviceId": "iPhone-E2E-Test",
                      "fileCreatedAt": "2025-06-15T10:00:00Z", "fileModifiedAt": "2025-06-15T10:00:00Z"},
                files={"assetData": (os.path.basename(path), f)},
            )
    asset_id = resp.json().get("id", "") if resp.status_code in (200, 201) else ""
    if asset_id:
        CLEANUP_ASSETS.append(asset_id)
    return asset_id


async def asset_json(asset_id):
    """The asset as the poller's search returns it (same fields as GET /api/assets/<id>)."""
    from immich_client import get_immich_config
    import httpx
    url, key = await get_immich_config()
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{url}/api/assets/{asset_id}", headers={"x-api-key": key})
    return r.json() if r.status_code == 200 else None


async def insert_job(filename, original_path, debug_key, **fields):
    from database import async_session
    from models import Job
    async with async_session() as session:
        job = Job(filename=filename, original_path=original_path, debug_key=debug_key,
                  source_label="E2E-Test", **fields)
        session.add(job)
        await session.commit()
        CLEANUP_JOBS.append(job.id)
        return job.id


# ══════════════════════════════════════════════════════════════
# US-1: Inbox → Immich (volle Pipeline)
# ══════════════════════════════════════════════════════════════
async def test_us1_inbox_to_immich():
    print("\n-- US-1: Inbox -> Immich --")

    path = f"{INBOX}/__e2e_us1_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    job_id = await create_and_run_job(f"__e2e_us1_{TS}.jpg", path, use_immich=True)
    job = await get_job(job_id)

    check("US1-01 Status done", job.status == "done", f"status={job.status}")
    check("US1-02 immich_asset_id gesetzt",
          job.immich_asset_id is not None, f"asset={job.immich_asset_id}")

    if job.immich_asset_id:
        CLEANUP_ASSETS.append(job.immich_asset_id)
        exists = await asset_exists(job.immich_asset_id)
        check("US1-03 Asset existiert in Immich", exists)

        tags = await get_immich_tags(job.immich_asset_id)
        check("US1-04 Tags in Immich geschrieben", len(tags) > 0, f"tags={tags}")

    sr = job.step_result or {}
    check("US1-05 IA-01 gelaufen", "IA-01" in sr)
    check("US1-06 IA-05 gelaufen (AI)", "IA-05" in sr)
    check("US1-07 IA-07 gelaufen (EXIF write)", "IA-07" in sr)
    check("US1-08 IA-08 gelaufen (Sort/Upload)", "IA-08" in sr)
    check("US1-09 Quelldatei entfernt", not os.path.exists(path))


# ══════════════════════════════════════════════════════════════
# US-2: Inbox → Lokale Ablage
# ══════════════════════════════════════════════════════════════
async def test_us2_inbox_to_local():
    print("\n-- US-2: Inbox -> Lokale Ablage --")

    path = f"{INBOX}/__e2e_us2_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    job_id = await create_and_run_job(f"__e2e_us2_{TS}.jpg", path, use_immich=False)
    job = await get_job(job_id)

    check("US2-01 Status done", job.status == "done", f"status={job.status}")
    target = job.target_path or ""
    check("US2-02 target_path gesetzt (lokal)", bool(target) and not target.startswith("immich:"),
          f"target={target}")
    if target and not target.startswith("immich:"):
        check("US2-03 Zieldatei existiert", os.path.exists(target))
        CLEANUP_FILES.append(target)

    check("US2-04 Quelldatei entfernt", not os.path.exists(path))


# ══════════════════════════════════════════════════════════════
# US-3: Immich-Poller (Handy-Upload simuliert)
# ══════════════════════════════════════════════════════════════
async def test_us3_poller_handy_upload():
    print("\n-- US-3: Immich-Poller (Handy-Upload simuliert) --")

    # Upload direkt zu Immich (simuliert Handy-Upload)
    path = f"/tmp/__e2e_us3_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    from immich_client import get_immich_config
    import httpx
    url, key = await get_immich_config()
    stat = os.stat(path)

    # Upload mit deviceId "iPhone" (nicht "MediaAssistant")
    async with httpx.AsyncClient(timeout=60) as client:
        with open(path, "rb") as f:
            resp = await client.post(
                f"{url}/api/assets",
                headers={"x-api-key": key},
                data={
                    "deviceAssetId": f"e2e-handy-{TS}",
                    "deviceId": "iPhone-E2E-Test",
                    "fileCreatedAt": "2025-06-15T10:00:00Z",
                    "fileModifiedAt": "2025-06-15T10:00:00Z",
                },
                files={"assetData": (f"__e2e_us3_{TS}.jpg", f)},
            )

    check("US3-01 Upload zu Immich OK", resp.status_code in (200, 201),
          f"HTTP {resp.status_code}")
    asset_id = resp.json().get("id", "")
    CLEANUP_ASSETS.append(asset_id)

    # What the poller does now: enqueue the asset id only; the worker
    # downloads the original when it starts the job (worker._run_job).
    if asset_id:
        from database import async_session
        from models import Job
        from inputs.common import IMMICH_PENDING
        from worker import _run_job

        async with async_session() as session:
            job = Job(
                filename=f"__e2e_us3_{TS}.jpg",
                original_path=f"{IMMICH_PENDING}{asset_id}",
                source_label="Immich",
                status="queued",
                use_immich=True,
                immich_asset_id=asset_id,
                debug_key=f"E2E-US3-{TS}",
            )
            session.add(job)
            await session.commit()
            job_id = job.id
            CLEANUP_JOBS.append(job_id)

        await _run_job(job_id, f"__e2e_us3_{TS}.jpg", f"E2E-US3-{TS}")
        job = await get_job(job_id)
        dl_path = job.original_path or ""
        check("US3-02a Worker hat das Original geladen (file_hash = Upload)",
              job.file_hash == sha256(path) and dl_path.startswith("/tmp/ma_immich_"),
              f"path={dl_path}")

        check("US3-02 Status done", job.status == "done", f"status={job.status}")
        check("US3-03 immich_asset_id erhalten",
              job.immich_asset_id is not None, f"asset={job.immich_asset_id}")

        if job.immich_asset_id:
            exists = await asset_exists(job.immich_asset_id)
            check("US3-04 Asset existiert in Immich", exists)
            tags = await get_immich_tags(job.immich_asset_id)
            check("US3-05 Tags in Immich geschrieben", len(tags) > 0, f"tags={tags}")
            if job.immich_asset_id != asset_id:
                CLEANUP_ASSETS.append(job.immich_asset_id)

        check("US3-06 IA-10 hat die heruntergeladene Kopie entfernt", not os.path.exists(dl_path),
              dl_path)


# ══════════════════════════════════════════════════════════════
# US-4: Poller ignoriert eigene MA-Uploads (Register + Upload-Marker, R-24)
# ══════════════════════════════════════════════════════════════
async def test_us4_poller_skips_own():
    print("\n-- US-4: Poller ignoriert eigene MA-Uploads (Register + Upload-Marker) --")
    # Immich 3.x has no deviceId any more. The poller's filter (inputs.immich.
    # new_assets, the function poll_set uses) recognises MediaAssistant's
    # uploads by the copy register and by the metadata marker upload_asset()
    # sets; deviceId only where Immich still returns it (2.x).
    import uuid
    import fileops
    from immich_client import MA_DEVICE_ID, get_immich_config, has_upload_marker, upload_asset
    from inputs.immich import _known_asset_ids, new_assets
    from test_support.invariants import sha1_b64_file
    _url, key = await get_immich_config()

    # (1) the real path: inbox -> pipeline -> Immich
    path = f"{INBOX}/__e2e_us4_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)
    pipe_id = (await get_job(await create_and_run_job(f"__e2e_us4_{TS}.jpg", path))).immich_asset_id
    if pipe_id:
        CLEANUP_ASSETS.append(pipe_id)
    # (2) upload_asset alone: no job, nothing in the register, only the marker tells
    m_path = f"/tmp/__e2e_us4m_{TS}.jpg"
    make_unique_jpg(m_path)
    CLEANUP_FILES.append(m_path)
    m_id = (await upload_asset(m_path)).get("id", "")
    if m_id:
        CLEANUP_ASSETS.append(m_id)
    # (3) an asset without the marker that a job holds in the copy register
    r_path = f"/tmp/__e2e_us4r_{TS}.jpg"
    make_unique_jpg(r_path)
    CLEANUP_FILES.append(r_path)
    r_id = await phone_upload(r_path, "us4reg")
    if r_id:
        holder = await insert_job(os.path.basename(r_path), r_path, f"E2E-US4-REG-{TS}",
                                  status="done", use_immich=True)
        await fileops.register_existing(holder, "immich", r_id)
    # (4) a phone upload: nobody's
    p_path = f"/tmp/__e2e_us4p_{TS}.jpg"
    make_unique_jpg(p_path)
    CLEANUP_FILES.append(p_path)
    p_id = await phone_upload(p_path, "us4phone")
    if not (pipe_id and m_id and r_id and p_id):
        check("US4-00 Vorbereitung: vier Assets in Immich", False, f"{pipe_id} {m_id} {r_id} {p_id}")
        return

    assets = [a for a in [await asset_json(i) for i in (pipe_id, m_id, r_id, p_id)] if a]
    fresh = {a["id"] for a in await new_assets(assets, api_key=key)}
    check("US4-01 Pipeline-Upload uebersprungen", pipe_id not in fresh, f"asset={pipe_id}")
    check("US4-02 Upload ohne Job am Upload-Marker erkannt, uebersprungen", m_id not in fresh, f"asset={m_id}")
    check("US4-03 Asset ohne Marker, im Register eines Jobs: uebersprungen", r_id not in fresh, f"asset={r_id}")
    m_info = await asset_json(m_id) or {}
    marked = await has_upload_marker(m_id, api_key=key)
    check("US4-04 MA-Upload traegt den Metadaten-Marker 'mediaassistant' (deviceId gibt es in Immich 3.x nicht)",
          marked or m_info.get("deviceId") == MA_DEVICE_ID,
          f"marker={marked} deviceId={m_info.get('deviceId', '(fehlt)')}")
    check("US4-05 Handy-Upload verarbeitet", p_id in fresh, f"asset={p_id}")

    # (5) the window between Immich's answer and the register entry: MA's
    # upload is cut short right after the request (fileops crash point
    # 'uploaded'). Only the open ledger intent knows the asset then.
    w_path = f"{INBOX}/__e2e_us4w_{TS}.jpg"
    make_unique_jpg(w_path)
    CLEANUP_FILES.append(w_path)
    w_job = await insert_job(os.path.basename(w_path), w_path, f"E2E-US4-WIN-{TS}", status="done",
                             use_immich=True, file_hash=sha256(w_path))
    fileops._CRASH_AT = "uploaded"
    try:
        await fileops.upload(w_job, w_path, actor="e2e:us4")
        crashed = False
    except fileops._SimulatedCrash:
        crashed = True
    finally:
        fileops._CRASH_AT = None
    from immich_client import find_asset_by_checksum
    hit = await find_asset_by_checksum(sha1_b64_file(w_path), api_key=key)
    w_id = (hit or {}).get("id", "")
    if w_id:
        CLEANUP_ASSETS.append(w_id)
    w_asset = await asset_json(w_id) if w_id else None
    if not (crashed and w_asset):
        check("US4-06 Vorbereitung: Upload nach der Anfrage abgebrochen", False, f"crashed={crashed} asset={w_id}")
        return
    unregistered = not [c for c in await fileops.copies(w_job, states=("present", "trashed", "missing"))
                        if c.kind == "immich"]
    check("US4-06 Upload offen (Asset in Immich, noch nicht im Register): Asset gilt als bekannt",
          unregistered and w_id in await _known_asset_ids([w_asset]),
          f"asset={w_id}, im Register: {not unregistered}")
    settled = await fileops.reconcile_open_intents(job_ids=[w_job])
    registered = [c for c in await fileops.copies(w_job) if c.kind == "immich" and c.location == w_id]
    check("US4-07 nach dem Abgleich im Register und weiter bekannt",
          bool(registered) and w_id in await _known_asset_ids([w_asset]),
          f"Abgleich={[(r['op'], r['state']) for r in settled]}")

    # (6) Immich 2.x still returns deviceId: it decides, no marker is read
    fake = [{"id": str(uuid.uuid4()), "deviceId": MA_DEVICE_ID, "originalFileName": "a.jpg"},
            {"id": str(uuid.uuid4()), "deviceId": "iPhone15", "originalFileName": "b.jpg"}]
    fresh2 = [a["id"] for a in await new_assets(fake, api_key=key)]
    check("US4-08 Immich 2.x: deviceId MediaAssistant uebersprungen, Handy verarbeitet",
          fresh2 == [fake[1]["id"]], f"neu={fresh2}")


# ══════════════════════════════════════════════════════════════
# US-5: Duplikat Keep (verschiedene Assets)
# ══════════════════════════════════════════════════════════════
async def test_us5_duplicate_keep():
    print("\n-- US-5: Duplikat Keep --")

    # Erstelle zwei verschiedene Dateien mit gleichem Inhalt
    path1 = f"{INBOX}/__e2e_us5a_{TS}.jpg"
    make_unique_jpg(path1)
    CLEANUP_FILES.append(path1)

    # Kopie fuer zweiten Job (gleicher Inhalt = SHA256 Match)
    path2 = f"{INBOX}/__e2e_us5b_{TS}.jpg"
    shutil.copy2(path1, path2)
    CLEANUP_FILES.append(path2)

    # Erster Job: normal verarbeiten
    job1_id = await create_and_run_job(f"__e2e_us5a_{TS}.jpg", path1, use_immich=True)
    job1 = await get_job(job1_id)
    check("US5-01 Erster Job done", job1.status == "done")
    asset1 = job1.immich_asset_id
    if asset1:
        CLEANUP_ASSETS.append(asset1)

    # Zweiter Job: sollte als Duplikat erkannt werden
    job2_id = await create_and_run_job(f"__e2e_us5b_{TS}.jpg", path2, use_immich=True)
    job2 = await get_job(job2_id)
    check("US5-02 Zweiter Job duplicate", job2.status == "duplicate",
          f"status={job2.status}")

    if job2.status == "duplicate":
        # Keep via _resolve_duplicate_group
        from database import async_session
        from models import Job
        from sqlalchemy import select
        from routers.duplicates import _resolve_duplicate_group

        async with async_session() as session:
            r1 = await session.execute(select(Job).where(Job.id == job1_id))
            r2 = await session.execute(select(Job).where(Job.id == job2_id))
            j1, j2 = r1.scalar(), r2.scalar()

        # The resolution writes in sessions of its own; the caller only reads.
        _, deleted, _, _problems = await _resolve_duplicate_group(
            j1, [j1, j2], source="e2e-us5", user_kept=True,
        )

        check("US5-03 Donor geloescht", deleted == 1)

        if asset1:
            exists = await asset_exists(asset1)
            check("US5-04 Kept Asset existiert in Immich", exists)


# ══════════════════════════════════════════════════════════════
# US-6: Duplikat Keep Shared-Asset (gleiche immich_asset_id)
# ══════════════════════════════════════════════════════════════
async def test_us6_shared_asset_keep():
    print("\n-- US-6: Shared-Asset Keep (Datenverlust-Praevention) --")

    path = f"{INBOX}/__e2e_us6_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    # Erster Job: Inbox → Immich
    job1_id = await create_and_run_job(f"__e2e_us6_{TS}.jpg", path, use_immich=True)
    job1 = await get_job(job1_id)
    asset_id = job1.immich_asset_id

    check("US6-01 Erster Job done mit Asset", job1.status == "done" and asset_id is not None,
          f"status={job1.status} asset={asset_id}")

    if not asset_id:
        return
    CLEANUP_ASSETS.append(asset_id)

    # Zweiter Job: simuliert Poller (gleiche asset_id)
    from database import async_session
    from models import Job
    from sqlalchemy import select
    from test_support.seed import seed_results

    dup_dir = "/library/error/duplicates"
    os.makedirs(dup_dir, exist_ok=True)
    dup_path = f"{dup_dir}/__e2e_us6_dup_{TS}.jpg"
    jpeg = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00' + b'\x00' * 100 + b'\xff\xd9'
    with open(dup_path, 'wb') as f:
        f.write(jpeg)
    CLEANUP_FILES.append(dup_path)

    async with async_session() as session:
        poller_job = Job(
            filename=f"__e2e_us6_dup_{TS}.jpg",
            original_path=dup_path, source_label="Immich",
            status="duplicate", target_path=dup_path,
            immich_asset_id=asset_id,  # GLEICHE asset_id!
            debug_key=f"E2E-US6-DUP-{TS}",
            # The donor's hash is that of its own file: the resolution moves
            # a donor's file to the trash only when its content checks out.
            file_hash=sha256(dup_path),
        )
        session.add(poller_job)
        await seed_results(session, poller_job, {
            "IA-01": {"file_type": "JPEG", "file_size": 100},
            "IA-02": {"status": "duplicate", "match_type": "exact",
                      "original_debug_key": job1.debug_key},
        })
        await session.commit()
        poller_id = poller_job.id
        CLEANUP_JOBS.append(poller_id)

    # Keep inbox job → Donor hat gleiche asset_id → DARF NICHT geloescht werden
    from routers.duplicates import _resolve_duplicate_group

    async with async_session() as session:
        r1 = await session.execute(select(Job).where(Job.id == job1_id))
        r2 = await session.execute(select(Job).where(Job.id == poller_id))
        j1, j2 = r1.scalar(), r2.scalar()

    _, _, _, _problems = await _resolve_duplicate_group(
        j1, [j1, j2], source="e2e-us6", user_kept=True,
    )

    # KRITISCH: Asset muss noch in Immich existieren
    exists = await asset_exists(asset_id)
    check("US6-02 Asset existiert NACH Keep (kein Datenverlust)", exists,
          f"asset={asset_id}")

    # Donor-Job muss aufgeraeumt sein
    donor = await get_job(poller_id)
    check("US6-03 Donor hash cleared", donor.file_hash is None)
    check("US6-04 Donor target cleared", donor.target_path is None)


# ══════════════════════════════════════════════════════════════
# US-7: Batch-Clean
# ══════════════════════════════════════════════════════════════
async def test_us7_batch_clean():
    print("\n-- US-7: Batch-Clean --")

    path1 = f"{INBOX}/__e2e_us7a_{TS}.jpg"
    make_unique_jpg(path1)
    CLEANUP_FILES.append(path1)

    path2 = f"{INBOX}/__e2e_us7b_{TS}.jpg"
    shutil.copy2(path1, path2)
    CLEANUP_FILES.append(path2)

    job1_id = await create_and_run_job(f"__e2e_us7a_{TS}.jpg", path1, use_immich=True)
    job2_id = await create_and_run_job(f"__e2e_us7b_{TS}.jpg", path2, use_immich=True)

    job1 = await get_job(job1_id)
    job2 = await get_job(job2_id)

    check("US7-01 Job1 done", job1.status == "done")
    check("US7-02 Job2 duplicate", job2.status == "duplicate",
          f"status={job2.status}")

    if job1.immich_asset_id:
        CLEANUP_ASSETS.append(job1.immich_asset_id)

    if job2.status == "duplicate":
        from database import async_session
        from models import Job
        from sqlalchemy import select
        from pipeline.step_ia02_duplicates import _quality_score
        from routers.duplicates import _resolve_duplicate_group

        async with async_session() as session:
            r1 = await session.execute(select(Job).where(Job.id == job1_id))
            r2 = await session.execute(select(Job).where(Job.id == job2_id))
            j1, j2 = r1.scalar(), r2.scalar()
            members = [j1, j2]
            best = max(members, key=lambda j: _quality_score(j))

        _, deleted, errors, _problems = await _resolve_duplicate_group(
            best, members, source="e2e-us7-batch",
        )

        check("US7-03 Donor geloescht", deleted == 1)
        check("US7-04 Keine Errors", errors == 0)

        if job1.immich_asset_id:
            exists = await asset_exists(job1.immich_asset_id)
            check("US7-05 Best-Asset existiert in Immich", exists)


# ══════════════════════════════════════════════════════════════
# US-8: Kein Duplikat → volle Pipeline
# ══════════════════════════════════════════════════════════════
async def test_us8_not_duplicate():
    print("\n-- US-8: Kein Duplikat -> volle Pipeline --")

    path1 = f"{INBOX}/__e2e_us8a_{TS}.jpg"
    make_unique_jpg(path1)
    CLEANUP_FILES.append(path1)

    path2 = f"{INBOX}/__e2e_us8b_{TS}.jpg"
    shutil.copy2(path1, path2)
    CLEANUP_FILES.append(path2)

    job1_id = await create_and_run_job(f"__e2e_us8a_{TS}.jpg", path1, use_immich=True)
    job2_id = await create_and_run_job(f"__e2e_us8b_{TS}.jpg", path2, use_immich=True)

    job1 = await get_job(job1_id)
    job2 = await get_job(job2_id)

    if job1.immich_asset_id:
        CLEANUP_ASSETS.append(job1.immich_asset_id)

    check("US8-01 Job2 duplicate", job2.status == "duplicate")

    if job2.status == "duplicate":
        # "Kein Duplikat" action
        from database import async_session
        from models import Job
        from sqlalchemy import select
        from test_support.seed import seed_results
        from pipeline.reprocess import prepare_job_for_reprocess
        from pipeline import run_pipeline

        async with async_session() as session:
            result = await session.execute(select(Job).where(Job.id == job2_id))
            job = result.scalar()

            sr = dict(job.step_result or {})
            sr["IA-02"] = {"status": "skipped", "reason": "not a duplicate (e2e)"}
            await seed_results(session, job, sr)
            # The seed holds SQLite's write lock; fileops (in the reprocess
            # below) writes in sessions of its own.
            await session.commit()

            dup_path = job.target_path or job.original_path
            if dup_path and not dup_path.startswith("immich:") and os.path.exists(dup_path):
                await prepare_job_for_reprocess(
                    session, job, keep_steps={"IA-01", "IA-02"}, move_file=True, commit=False)

            job.status = "queued"
            await session.commit()

        await run_pipeline(job2_id)
        job2 = await get_job(job2_id)

        check("US8-02 Nach 'Kein Duplikat': status done",
              job2.status == "done", f"status={job2.status}")
        check("US8-03 immich_asset_id gesetzt",
              job2.immich_asset_id is not None)

        if job2.immich_asset_id:
            CLEANUP_ASSETS.append(job2.immich_asset_id)
            exists = await asset_exists(job2.immich_asset_id)
            check("US8-04 Asset existiert in Immich", exists)


# ══════════════════════════════════════════════════════════════
# US-9: Retry nach Fehler
# ══════════════════════════════════════════════════════════════
async def test_us9_retry_after_error():
    print("\n-- US-9: Retry nach Fehler --")

    path = f"{INBOX}/__e2e_us9_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    job_id = await create_and_run_job(f"__e2e_us9_{TS}.jpg", path, use_immich=True)
    job = await get_job(job_id)

    check("US9-01 Erster Lauf done", job.status == "done")

    if job.immich_asset_id:
        CLEANUP_ASSETS.append(job.immich_asset_id)
        first_asset = job.immich_asset_id

        # Simuliere Retry (reset + re-run)
        from pipeline import reset_job_for_retry, run_pipeline
        ok = await reset_job_for_retry(job_id)
        check("US9-02 Reset OK", ok)

        if ok:
            await run_pipeline(job_id)
            job = await get_job(job_id)

            check("US9-03 Nach Retry: status done",
                  job.status == "done", f"status={job.status}")
            check("US9-04 immich_asset_id erhalten",
                  job.immich_asset_id is not None)

            if job.immich_asset_id and job.immich_asset_id != first_asset:
                CLEANUP_ASSETS.append(job.immich_asset_id)

            if job.immich_asset_id:
                exists = await asset_exists(job.immich_asset_id)
                check("US9-05 Asset existiert nach Retry", exists)


# ══════════════════════════════════════════════════════════════
# US-10: Folder-Tags → Album in Immich
# ══════════════════════════════════════════════════════════════
async def test_us10_folder_tags_album():
    print("\n-- US-10: Folder-Tags -> Album in Immich --")

    std = await enable_set_folder_tags()

    # Erstelle Subfolder-Struktur
    album_name = f"E2E_Album_{TS}"
    inbox_sub = f"{INBOX}/{album_name}"
    os.makedirs(inbox_sub, exist_ok=True)
    CLEANUP_FILES.append(inbox_sub)

    path = f"{inbox_sub}/__e2e_us10_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)

    _FOLDER_STORIES["tags"].append(f"Ordner/{album_name}")
    _FOLDER_STORIES["albums"].append(album_name)
    job_id = await create_and_run_job(
        f"__e2e_us10_{TS}.jpg", path,
        use_immich=True, source_inbox_path=INBOX,
        folder_tags=(std.folder_tag_mode or "none") != "none" or bool(std.folder_albums),
    )
    job = await get_job(job_id)

    check("US10-01 Status done", job.status == "done", f"status={job.status}")

    if job.immich_asset_id:
        CLEANUP_ASSETS.append(job.immich_asset_id)
        _FOLDER_STORIES["assets"].append(job.immich_asset_id)

        albums = await get_immich_albums(job.immich_asset_id)
        check("US10-02 Album in Immich erstellt (Name wie bisher: der Ordner)",
              album_name in albums, f"albums={albums}")

        tags = await get_immich_tags(job.immich_asset_id)
        check("US10-03 Ordner als verschachteltes Tag",
              f"Ordner/{album_name}" in tags, f"tags={tags}")
        check("US10-04 keine flachen Ordner-Wörter mehr", album_name not in tags, f"tags={tags}")

        from immich_client import list_tags
        by_value = {t.get("value"): t for t in await list_tags()}
        leaf, root = by_value.get(f"Ordner/{album_name}"), by_value.get("Ordner")
        check("US10-05 Eltern-Tag „Ordner“ listet das Kind",
              bool(leaf and root) and leaf.get("parentId") == root.get("id"),
              f"leaf={bool(leaf)} root={bool(root)}")

    # Cleanup subfolder
    if os.path.isdir(inbox_sub) and not os.listdir(inbox_sub):
        os.rmdir(inbox_sub)


# ══════════════════════════════════════════════════════════════
# US-11: pHash-Duplikat (gleiches Bild, verschiedene Kompression)
# ══════════════════════════════════════════════════════════════
async def test_us11_phash_duplicate():
    print("\n-- US-11: pHash-Duplikat --")

    from PIL import Image, ImageDraw

    # Gleiches Bild, zwei Kompressionen → verschiedener SHA256, gleicher pHash
    img = Image.new("RGB", (800, 600), (80, 120, 160))
    draw = ImageDraw.Draw(img)
    for i in range(8):
        for j in range(6):
            c = ((i * 30 + TS) % 256, (j * 50 + TS // 2) % 256, (i + j + TS // 3) % 256)
            draw.rectangle([i * 100, j * 100, (i + 1) * 100, (j + 1) * 100], fill=c)
    draw.text((100, 200), f"US11-{TS}", fill=(255, 255, 255))

    path_a = f"{INBOX}/__e2e_us11a_{TS}.jpg"
    path_b = f"{INBOX}/__e2e_us11b_{TS}.jpg"
    img.save(path_a, "JPEG", quality=85)
    img.save(path_b, "JPEG", quality=92)
    CLEANUP_FILES.extend([path_a, path_b])

    job1_id = await create_and_run_job(f"__e2e_us11a_{TS}.jpg", path_a, use_immich=True)
    job2_id = await create_and_run_job(f"__e2e_us11b_{TS}.jpg", path_b, use_immich=True)

    job1 = await get_job(job1_id)
    job2 = await get_job(job2_id)

    if job1.immich_asset_id:
        CLEANUP_ASSETS.append(job1.immich_asset_id)
    if job2.immich_asset_id and job2.immich_asset_id != job1.immich_asset_id:
        CLEANUP_ASSETS.append(job2.immich_asset_id)

    check("US11-01 Erster Job done", job1.status == "done")
    check("US11-02 Zweiter Job duplicate (pHash)", job2.status == "duplicate",
          f"status={job2.status}")

    sr2 = (job2.step_result or {}).get("IA-02", {})
    check("US11-03 Match-Type similar", sr2.get("match_type") == "similar",
          f"match={sr2.get('match_type')}")
    check("US11-04 Kein quality_swap", sr2.get("quality_swap") is None,
          f"swap={sr2.get('quality_swap')}")
    check("US11-05 Nur 1 Asset in Immich",
          job2.immich_asset_id is None,
          f"job2 asset={job2.immich_asset_id}")

    if job1.immich_asset_id:
        exists = await asset_exists(job1.immich_asset_id)
        check("US11-06 Original-Asset existiert in Immich", exists)


# ══════════════════════════════════════════════════════════════
# US-12: Duplikat Keep mit Folder-Tags + Keywords Merge
# ══════════════════════════════════════════════════════════════
async def test_us12_keep_with_tag_merge():
    print("\n-- US-12: Keep mit Folder-Tags Merge --")

    await enable_set_folder_tags()

    # Zwei Ordner mit verschiedenen Folder-Tags
    folder_a = f"{INBOX}/Ferien_US12_{TS}"
    folder_b = f"{INBOX}/Backup_US12_{TS}"
    os.makedirs(folder_a, exist_ok=True)
    os.makedirs(folder_b, exist_ok=True)
    CLEANUP_FILES.extend([folder_a, folder_b])

    path_a = f"{folder_a}/__e2e_us12_{TS}.jpg"
    path_b = f"{folder_b}/__e2e_us12_{TS}.jpg"

    # Gleiches Bild, exakte Kopie (SHA256 Match)
    make_unique_jpg(path_a)
    shutil.copy2(path_a, path_b)
    CLEANUP_FILES.extend([path_a, path_b])

    folder_a_name = f"Ferien_US12_{TS}"
    folder_b_name = f"Backup_US12_{TS}"
    _FOLDER_STORIES["tags"] += [f"Ordner/{folder_a_name}", f"Ordner/{folder_b_name}"]
    _FOLDER_STORIES["albums"] += [folder_a_name, folder_b_name]
    job1_id = await create_and_run_job(
        f"__e2e_us12_{TS}.jpg", path_a, use_immich=True,
        source_inbox_path=INBOX, folder_tags=True)
    job2_id = await create_and_run_job(
        f"__e2e_us12_{TS}.jpg", path_b, use_immich=True,
        source_inbox_path=INBOX, folder_tags=True)

    job1 = await get_job(job1_id)
    job2 = await get_job(job2_id)

    if job1.immich_asset_id:
        CLEANUP_ASSETS.append(job1.immich_asset_id)
        _FOLDER_STORIES["assets"].append(job1.immich_asset_id)

    check("US12-01 Job1 done", job1.status == "done")
    check("US12-02 Job2 duplicate", job2.status == "duplicate")

    if job2.status == "duplicate":
        from database import async_session
        from models import Job
        from sqlalchemy import select
        from routers.duplicates import _resolve_duplicate_group

        async with async_session() as session:
            r1 = await session.execute(select(Job).where(Job.id == job1_id))
            r2 = await session.execute(select(Job).where(Job.id == job2_id))
            j1, j2 = r1.scalar(), r2.scalar()

        merge_notes, _, _, _problems = await _resolve_duplicate_group(
            j1, [j1, j2], source="e2e-us12", user_kept=True,
        )

        check("US12-03 Ordner gemergt",
              any(n.startswith("folders(") for n in merge_notes),
              f"merged={merge_notes}")

        if job1.immich_asset_id:
            tags = await get_immich_tags(job1.immich_asset_id)
            check("US12-04 FolderA-Tag in Immich",
                  f"Ordner/{folder_a_name}" in tags, f"tags={tags}")
            check("US12-05 FolderB-Tag in Immich (gemergt)",
                  f"Ordner/{folder_b_name}" in tags, f"tags={tags}")
            albums = await get_immich_albums(job1.immich_asset_id)
            check("US12-06 Alben beider Ordner (gemergt)",
                  folder_a_name in albums and folder_b_name in albums, f"albums={albums}")

    # Cleanup
    for d in [folder_a, folder_b]:
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)


# ══════════════════════════════════════════════════════════════
# US-13: Batch-Clean Alle (mehrere Gruppen)
# ══════════════════════════════════════════════════════════════
async def test_us13_batch_clean_all():
    print("\n-- US-13: Batch-Clean Alle (mehrere Gruppen) --")

    from pipeline.step_ia02_duplicates import _quality_score
    from routers.duplicates import _resolve_duplicate_group, _build_group_index

    # 3 Duplikat-Paare erstellen
    pairs = []
    for i in range(3):
        path_a = f"{INBOX}/__e2e_us13_{i}a_{TS}.jpg"
        path_b = f"{INBOX}/__e2e_us13_{i}b_{TS}.jpg"
        make_unique_jpg(path_a)
        shutil.copy2(path_a, path_b)
        CLEANUP_FILES.extend([path_a, path_b])

        j1_id = await create_and_run_job(f"__e2e_us13_{i}a_{TS}.jpg", path_a, use_immich=True)
        j2_id = await create_and_run_job(f"__e2e_us13_{i}b_{TS}.jpg", path_b, use_immich=True)
        j1 = await get_job(j1_id)
        j2 = await get_job(j2_id)
        if j1.immich_asset_id:
            CLEANUP_ASSETS.append(j1.immich_asset_id)
        if j2.immich_asset_id and j2.immich_asset_id != (j1.immich_asset_id or ""):
            CLEANUP_ASSETS.append(j2.immich_asset_id)
        pairs.append((j1_id, j2_id, j1.status, j2.status))

    dup_count = sum(1 for _, _, s1, s2 in pairs if s2 == "duplicate")
    check(f"US13-01 {dup_count}/3 Paare als Duplikat erkannt", dup_count == 3,
          f"statuses={[(s1,s2) for _,_,s1,s2 in pairs]}")

    # Batch-Clean via _resolve_duplicate_group (wie der Endpoint)
    from database import async_session
    from models import Job
    from sqlalchemy import select

    total_kept = 0
    total_deleted = 0
    for j1_id, j2_id, _, _ in pairs:
        async with async_session() as session:
            r1 = await session.execute(select(Job).where(Job.id == j1_id))
            r2 = await session.execute(select(Job).where(Job.id == j2_id))
            j1, j2 = r1.scalar(), r2.scalar()
            if j1 and j2 and (j1.status == "duplicate" or j2.status == "duplicate"):
                members = [j1, j2]
                best = max(members, key=lambda j: _quality_score(j))
            else:
                continue
        # The resolution writes in sessions of its own; the caller only reads.
        _, d, _, _problems = await _resolve_duplicate_group(best, members, source="e2e-us13-batch")
        total_kept += 1
        total_deleted += d

    check("US13-02 3 Gruppen aufgeloest", total_kept == 3, f"kept={total_kept}")
    check("US13-03 3 Donors geloescht", total_deleted == 3, f"deleted={total_deleted}")

    # Assets pruefen
    surviving = 0
    for j1_id, _, _, _ in pairs:
        j = await get_job(j1_id)
        if j.immich_asset_id and await asset_exists(j.immich_asset_id):
            surviving += 1
    check("US13-04 3 Assets in Immich", surviving == 3, f"surviving={surviving}")


# ══════════════════════════════════════════════════════════════
# US-14: Batch-Clean diese Seite
# ══════════════════════════════════════════════════════════════
async def test_us14_batch_clean_page():
    print("\n-- US-14: Batch-Clean diese Seite --")

    from routers.duplicates import _build_group_index, _run_batch_clean, _batch_progress

    # 2 Duplikat-Paare erstellen
    dup_ids = []
    for i in range(2):
        path_a = f"{INBOX}/__e2e_us14_{i}a_{TS}.jpg"
        path_b = f"{INBOX}/__e2e_us14_{i}b_{TS}.jpg"
        make_unique_jpg(path_a)
        shutil.copy2(path_a, path_b)
        CLEANUP_FILES.extend([path_a, path_b])

        j1_id = await create_and_run_job(f"__e2e_us14_{i}a_{TS}.jpg", path_a, use_immich=True)
        j2_id = await create_and_run_job(f"__e2e_us14_{i}b_{TS}.jpg", path_b, use_immich=True)
        j1 = await get_job(j1_id)
        if j1.immich_asset_id:
            CLEANUP_ASSETS.append(j1.immich_asset_id)
        dup_ids.append(j2_id)

    # Count duplicates before
    from database import async_session
    from models import Job
    from sqlalchemy import select, func
    async with async_session() as s:
        r = await s.execute(select(func.count()).where(Job.status == "duplicate"))
        before = r.scalar()

    # Batch-clean the page (10 groups) holding this test's groups. Page 1
    # alone depended on whatever else the dev DB holds: with many older
    # groups, the new pairs were elsewhere and nothing got cleaned.
    # The two pairs can straddle a page boundary: clean the page of whichever
    # own group is left, until none is (the index shifts after each run).
    own_keys = {(await get_job(i)).debug_key for i in dup_ids}
    for _ in range(len(dup_ids)):
        group_index, _ = await _build_group_index()
        pos = next((n for n, g in enumerate(group_index) if own_keys & set(g["member_keys"])), None)
        if pos is None:
            break
        await _run_batch_clean(pos // 10 + 1)

    async with async_session() as s:
        r = await s.execute(select(func.count()).where(Job.status == "duplicate"))
        after = r.scalar()

    cleaned = before - after
    still_dup = [i for i in dup_ids if (await get_job(i)).status == "duplicate"]
    check("US14-01 Batch-Clean Page hat Duplikate aufgeloest",
          cleaned > 0 and not still_dup, f"before={before} after={after} cleaned={cleaned} own_left={len(still_dup)}")
    check("US14-02 Progress done",
          _batch_progress["done"] is True, f"progress={_batch_progress}")


# ══════════════════════════════════════════════════════════════
# Neu ausführen (US-15 … US-17): helpers
# ══════════════════════════════════════════════════════════════
E2E_SETS: list[int] = []
E2E_RERUNS: list[int] = []
E2E_TAGS: list[str] = []
E2E_ALBUMS: list[str] = []


async def e2e_set(name, *, target_mode, write_mode, template=None, base=None):
    """A processing set of the stories' own (base path in the sandbox, or `base`).
    `template` ("{key}" = category key) replaces every category's path."""
    from database import async_session
    from models import LibraryCategory, ProcessingSet
    from sets import seed_set_defaults
    from sqlalchemy import select
    async with async_session() as s:
        ps = ProcessingSet(name=f"E2E {name} {TS}", description="test_e2e_user_stories", active=False,
                           position=9700 + len(E2E_SETS), schedule_mode="manual", folder_tags=False,
                           dry_run=False, ocr_enabled=False, metadata_write_mode=write_mode, google_json=False,
                           target_mode=target_mode, library_base_path=base or f"{E2E_ROOT}/lib_{name}",
                           immich_input=False, immich_poll=False)
        s.add(ps)
        await s.flush()
        seed_set_defaults(s, ps.id)
        await s.flush()
        if template:
            for cat in (await s.execute(select(LibraryCategory).where(LibraryCategory.set_id == ps.id))).scalars():
                cat.path_template = template.replace("{key}", cat.key)
        await s.commit()
        E2E_SETS.append(ps.id)
        return ps.id


async def set_write_mode(set_id, mode):
    from database import async_session
    from models import ProcessingSet
    async with async_session() as s:
        ps = await s.get(ProcessingSet, set_id)
        ps.metadata_write_mode = mode
        await s.commit()


def add_gps(path, lat=46.948, lon=7.447):
    """GPS and a camera in the file, so IA-03 has something to do."""
    import subprocess
    subprocess.run(["exiftool", "-overwrite_original", "-q", f"-GPSLatitude={lat}", "-GPSLatitudeRef=N",
                    f"-GPSLongitude={lon}", "-GPSLongitudeRef=E", "-Make=E2E", "-Model=Rerun",
                    "-DateTimeOriginal=2025:06:15 10:00:00", path], check=True, capture_output=True)


class FakeGeo:
    """Geocoding answers without Nominatim: the town the story wants."""

    def __init__(self, city):
        self.city = city
        self.calls = 0
        self._saved = {}

    async def _answer(self, *args, **kwargs):
        self.calls += 1
        return {"country": "Schweiz", "state": self.city, "city": self.city, "suburb": "",
                "display_name": f"{self.city}, Schweiz"}

    def __enter__(self):
        from pipeline import step_ia03_geocoding as geo
        for name in ("_reverse_nominatim", "_reverse_photon", "_reverse_google"):
            self._saved[name] = getattr(geo, name)
            setattr(geo, name, self._answer)
        geo._geo_cache.clear()
        return self

    def __exit__(self, *exc):
        from pipeline import step_ia03_geocoding as geo
        for name, fn in self._saved.items():
            setattr(geo, name, fn)
        geo._geo_cache.clear()


async def rerun_job(job_id, modules, **options):
    """What the feeder and the worker do for a single-job request: create
    it, prepare it, run the job. Returns (request id, item, prepared)."""
    import reruns
    from database import async_session
    from models import RerunItem
    from pipeline import rerun as rerun_plan, run_pipeline
    from sqlalchemy import select
    job = await get_job(job_id)
    res = await reruns.create({"modules": modules, "target": {"kind": "jobs", "keys": [job.debug_key]},
                               "options": options})
    rid = res["rerun_id"]
    E2E_RERUNS.append(rid)
    async with async_session() as s:
        item_id = (await s.execute(select(RerunItem.id).where(RerunItem.rerun_id == rid))).scalar()
    await rerun_plan._set_item(item_id, "pending", state="preparing")
    prepared = await rerun_plan.prepare(item_id)
    if prepared.state == "queued":
        await run_pipeline(job_id)
    async with async_session() as s:
        item = await s.get(RerunItem, item_id)
    return rid, item, prepared


async def current_runs_of(job_id):
    import runs
    from database import async_session
    async with async_session() as s:
        return {m: runs.snapshot(r) for m, r in (await runs.current_runs(s, job_id)).items()}


async def rerun_state(rid):
    from database import async_session
    from models import Rerun
    async with async_session() as s:
        return (await s.get(Rerun, rid)).state


def file_keywords(path):
    import json as _json
    import subprocess
    out = subprocess.run(["exiftool", "-json", "-Keywords", "-Subject", "-TagsList", "-ImageDescription", path],
                         capture_output=True)
    data = (_json.loads(out.stdout or b"[]") or [{}])[0]
    words = []
    for k in ("Keywords", "Subject", "TagsList"):
        v = data.get(k)
        words += [str(x) for x in (v if isinstance(v, list) else [v] if v else [])]
    return words, str(data.get("ImageDescription") or "")


async def asset_description(asset_id):
    info = await asset_json(asset_id) or {}
    return ((info.get("exifInfo") or {}).get("description") or "")


async def ledger_ops(job_id, since_id=0):
    from database import async_session
    from models import FileOp
    from sqlalchemy import select
    async with async_session() as s:
        return list((await s.execute(select(FileOp).where(FileOp.job_id == job_id, FileOp.id > since_id)
                                     .order_by(FileOp.id))).scalars().all())


async def last_op_id():
    from database import async_session
    from models import FileOp
    from sqlalchemy import func, select
    async with async_session() as s:
        return (await s.execute(select(func.coalesce(func.max(FileOp.id), 0)))).scalar()


class RerunStage:
    """Pipeline paused (the app's worker and feeder keep out) and geocoding
    on for a rerun story; restored afterwards."""

    async def __aenter__(self):
        from config import config_manager
        self.paused = await config_manager.get("pipeline.paused", False)
        self.geo = await config_manager.is_module_enabled("geocoding")
        await config_manager.set("pipeline.paused", True)
        await config_manager.set_module_enabled("geocoding", True)
        return self

    async def __aexit__(self, *exc):
        from config import config_manager
        await config_manager.set("pipeline.paused", self.paused)
        await config_manager.set_module_enabled("geocoding", self.geo)


# ══════════════════════════════════════════════════════════════
# US-15 / US-15b: Geocoding neu → Immich-Tags über die API
# ══════════════════════════════════════════════════════════════
async def test_us15_rerun_geocoding_immich():
    print("\n-- US-15: Neu ausführen: Geocoding neu -> Immich-Tags (API) --")
    from immich_client import tag_asset
    from pipeline import rerun as rerun_plan
    from test_support.invariants import check_no_file_lost
    import job_view
    async with RerunStage():
        set_id = await e2e_set("us15", target_mode="immich", write_mode="direct")
        path = f"{INBOX}/__e2e_us15_{TS}.jpg"
        make_unique_jpg(path)
        add_gps(path)
        CLEANUP_FILES.append(path)
        with FakeGeo("Bern"):
            job_id = await create_and_run_job(f"__e2e_us15_{TS}.jpg", path, use_immich=True, set_id=set_id)
        job = await get_job(job_id)
        check("US15-01 Erstlauf done, Asset in Immich", job.status in ("done", "review") and bool(job.immich_asset_id),
              f"status={job.status} {job.error_message}")
        if not job.immich_asset_id:
            return
        asset_id = job.immich_asset_id
        CLEANUP_ASSETS.append(asset_id)
        tags0 = await get_immich_tags(asset_id)
        check("US15-02 Erstlauf: Tag 'Bern' in Immich", "Bern" in tags0, f"tags={tags0}")
        user_tag = f"E2E-Benutzer-{TS}"
        E2E_TAGS.append(user_tag)
        await tag_asset(asset_id, user_tag)
        before = await current_runs_of(job_id)
        status_before = job.status
        op0 = await last_op_id()

        with FakeGeo("Zürich"):
            rid, item, prepared = await rerun_job(job_id, ["IA-03"])
        job = await get_job(job_id)
        after = await current_runs_of(job_id)
        check("US15-03 Vorbereitung angenommen, Auftrag done", prepared.state == "queued" and item.state == "done"
              and await rerun_state(rid) == "done", f"prep={prepared} item={item.state} {item.reason} {item.detail}")
        check("US15-04 IA-03 Versuch 2 mit Auslöser rerun",
              after["IA-03"].attempt == before["IA-03"].attempt + 1 and after["IA-03"].trigger == "rerun",
              f"#{after['IA-03'].attempt} {after['IA-03'].trigger}")
        check("US15-05 IA-07 und IA-08 neu mit Auslöser cascade",
              after["IA-07"].trigger == "cascade" and after["IA-08"].trigger == "cascade"
              and after["IA-07"].id != before["IA-07"].id and after["IA-08"].id != before["IA-08"].id,
              f"IA-07 {after['IA-07'].trigger} IA-08 {after['IA-08'].trigger}")
        check("US15-06 IA-05 nicht neu (KI nicht verlangt)", after["IA-05"].id == before["IA-05"].id)
        rows = (await job_view.job_runs([job_id]))[job_id]
        stale = (await rerun_plan.stale_modules([job], {job_id: rows}))[job_id]
        blocks = {b["module"]: b for b in job_view.module_blocks(job, {}, runs=rows, stale=stale)}
        check("US15-07 IA-05 als veraltet angezeigt, IA-03/07/08 nicht",
              blocks["IA-05"]["stale"] and not blocks["IA-03"]["stale"] and not blocks["IA-07"]["stale"]
              and not blocks["IA-08"]["stale"], f"stale={sorted(stale)}")
        check("US15-08 gleiche Asset-ID, Status wie vorher", job.immich_asset_id == asset_id
              and job.status == status_before, f"{job.immich_asset_id} {job.status}")
        tags = await get_immich_tags(asset_id)
        check("US15-09 'Zürich' da, 'Bern' weg, Benutzer-Tag bleibt",
              "Zürich" in tags and "Bern" not in tags and user_tag in tags, f"tags={tags}")
        desc = await asset_description(asset_id)
        check("US15-10 Beschreibung neu", "Zürich" in desc and "Bern" not in desc, desc)
        ops = await ledger_ops(job_id, op0)
        check("US15-11 kein Download, keine Datei angefasst", not [o for o in ops if o.op in ("download", "upload",
                                                                                              "replace", "move")],
              f"{[(o.op, o.state) for o in ops]}")
        res = await check_no_file_lost([job_id])
        check("US15-12 Invariante: keine Datei verloren", res.ok, res.summary())
        check("US15-13 Laufparameter entfernt", not [k for k in (job.step_result or {}) if k.startswith("_")],
              f"{[k for k in (job.step_result or {}) if k.startswith('_')]}")

        print("\n-- US-15b: Neu ausführen: gleicher Ort --")
        before = after
        with FakeGeo("Zürich"):
            rid, item, prepared = await rerun_job(job_id, ["IA-03"])
        after = await current_runs_of(job_id)
        ran = sorted(m for m in after if after[m].id != before.get(m, after[m]).id)
        check("US15b-01 nur IA-03 und die Abschluss-Module neu", ran == ["IA-03", "IA-09", "IA-10", "IA-11"]
              or ran == ["IA-03", "IA-10", "IA-11"], f"neu={ran}")
        check("US15b-02 Auftrag unchanged", item.state == "unchanged" and await rerun_state(rid) == "done",
              f"item={item.state} {item.summary}")
        tags = await get_immich_tags(asset_id)
        check("US15b-03 Tags unverändert", "Zürich" in tags and user_tag in tags and "Bern" not in tags, f"{tags}")


# ══════════════════════════════════════════════════════════════
# US-16: Immich-Job ohne lokale Kopie (Handy-Upload)
# ══════════════════════════════════════════════════════════════
async def test_us16_rerun_immich_work_copy():
    print("\n-- US-16: Neu ausführen: Immich-Job ohne lokale Kopie --")
    from database import async_session
    from immich_client import add_asset_to_albums, get_asset_state
    from models import Job
    from pipeline import reprocess
    from test_support.invariants import check_no_file_lost
    from worker import _run_job
    async with RerunStage():
        set_id = await e2e_set("us16", target_mode="immich", write_mode="sidecar")
        name = f"__e2e_us16_{TS}.jpg"
        path = f"{E2E_ROOT}/{name}"
        make_unique_jpg(path)
        CLEANUP_FILES.append(path)
        asset_id = await phone_upload(path, "us16")
        check("US16-01 Handy-Upload in Immich", bool(asset_id))
        if not asset_id:
            return
        from inputs.common import IMMICH_PENDING
        async with async_session() as s:
            j = Job(filename=name, original_path=f"{IMMICH_PENDING}{asset_id}", source_label="Immich",
                    status="queued", use_immich=True, immich_asset_id=asset_id, set_id=set_id,
                    debug_key=f"E2E-US16-{TS}")
            s.add(j)
            await s.commit()
            job_id = j.id
            CLEANUP_JOBS.append(job_id)
        await _run_job(job_id, name, f"E2E-US16-{TS}")
        job = await get_job(job_id)
        dl = job.original_path or ""
        check("US16-02 Poller-Job fertig, Temp-Kopie weg", job.status in ("done", "review")
              and dl.startswith("/tmp/ma_immich_") and not os.path.exists(dl), f"{job.status} {dl}")
        album = f"E2E-Album-{TS}"
        E2E_ALBUMS.append(album)
        await add_asset_to_albums(asset_id, [album])

        # Someone else's file with the same name in reprocess/
        os.makedirs(reprocess.REPROCESS_DIR, exist_ok=True)
        foreign = os.path.join(reprocess.REPROCESS_DIR, name)
        with open(foreign, "wb") as f:
            f.write(b"fremde Datei " + str(TS).encode())
        CLEANUP_FILES.append(foreign)
        foreign_hash = sha256(foreign)
        op0 = await last_op_id()
        before = await current_runs_of(job_id)

        rid, item, prepared = await rerun_job(job_id, ["IA-01"])
        job = await get_job(job_id)
        after = await current_runs_of(job_id)
        ops = await ledger_ops(job_id, op0)
        downloads = [o for o in ops if o.op == "download"]
        work = downloads[0].dst if downloads else None
        check("US16-03 Download in eine eigene Arbeitskopie", len(downloads) == 1 and downloads[0].state == "done"
              and work and work != foreign and work.startswith(reprocess.REPROCESS_DIR), f"{work}")
        check("US16-04 fremde Datei unberührt", os.path.isfile(foreign) and sha256(foreign) == foreign_hash)
        check("US16-05 Arbeitskopie danach weg", work is not None and not os.path.exists(work), f"{work}")
        check("US16-06 IA-01 Versuch 2 (rerun), Auftrag beendet", after["IA-01"].trigger == "rerun"
              and after["IA-01"].id != before["IA-01"].id and item.state in ("done", "unchanged"),
              f"item={item.state} {item.reason} {item.detail}")
        # The photo has no EXIF date: IA-01 falls back to the file time. A
        # download carries the asset's fileModifiedAt (set by the phone
        # upload above), not the moment of the download — in the poller's
        # first run as in the rerun's work copy, so nothing cascades.
        date0 = str((before["IA-01"].result or {}).get("date") or "")
        date1 = str((after["IA-01"].result or {}).get("date") or "")
        check("US16-06b ohne EXIF-Datum: Datum = Dateizeit aus Immich (2025-06-15), auch nach dem Neu ausführen",
              date0.startswith("2025:06:15") and date1 == date0, f"{date0!r} -> {date1!r}")
        check("US16-06c gleiches Datum: IA-08 nicht kaskadiert, Auftrag unchanged",
              after["IA-08"].id == before["IA-08"].id and item.state == "unchanged",
              f"IA-08 {before['IA-08'].id} -> {after['IA-08'].id} ({after['IA-08'].trigger}); item={item.state}")
        # The work copy goes after the hand-over: IA-08 (when it ran) or IA-10.
        removal = [o for o in ops if o.src == work and o.op != "download"]
        check("US16-07 file_ops.run_id gesetzt (das Entfernen der Arbeitskopie gehört zum Lauf des Moduls)",
              len(removal) == 1 and removal[0].actor in ("IA-08", "IA-10")
              and removal[0].run_id == after[removal[0].actor].id,
              f"{[(o.op, o.actor, o.run_id) for o in ops]}")
        check("US16-08 gleiche Asset-ID", job.immich_asset_id == asset_id)

        print("\n-- US-16 Variante: Datei ersetzen (direkt) --")
        await set_write_mode(set_id, "direct")
        rid, item, prepared = await rerun_job(job_id, ["IA-07"], immich="replace")
        job = await get_job(job_id)
        new_id = job.immich_asset_id
        if new_id and new_id != asset_id:
            CLEANUP_ASSETS.append(new_id)
        check("US16-09 neue Asset-ID", bool(new_id) and new_id != asset_id and item.state == "done",
              f"{asset_id} -> {new_id}; item={item.state} {item.reason} {item.detail}")
        if new_id and new_id != asset_id:
            check("US16-10 altes Asset im Papierkorb", await get_asset_state(asset_id) == "trashed")
            albums = await get_immich_albums(new_id)
            check("US16-11 Alben übernommen", album in albums, f"{albums}")
        res = await check_no_file_lost([job_id])
        check("US16-12 Invariante: keine Datei verloren", res.ok, res.summary())


# ══════════════════════════════════════════════════════════════
# US-17: Ablage — Geocoding neu, Vorlage mit {CITY}
# ══════════════════════════════════════════════════════════════
async def test_us17_rerun_library_city():
    print("\n-- US-17: Neu ausführen: Ablage, Geocoding neu, Vorlage mit {CITY} --")
    from test_support.invariants import check_no_file_lost
    async with RerunStage():
        cases = [("direct", "{key}/{CITY}/"), ("sidecar", "{key}/{CITY}/"), ("plain", "{key}/")]
        for label, template in cases:
            mode = "sidecar" if label == "sidecar" else "direct"
            set_id = await e2e_set(f"us17{label}", target_mode="library", write_mode=mode, template=template)
            path = f"{INBOX}/__e2e_us17_{label}_{TS}.jpg"
            make_unique_jpg(path)
            add_gps(path)
            CLEANUP_FILES.append(path)
            with FakeGeo("Bern"):
                job_id = await create_and_run_job(os.path.basename(path), path, use_immich=False, set_id=set_id)
            job = await get_job(job_id)
            first = job.target_path or ""
            CLEANUP_FILES.append(first)
            ok_first = job.status in ("done", "review") and os.path.isfile(first)
            check(f"US17-{label}-01 Erstlauf in der Ablage", ok_first
                  and (label == "plain" or "/Bern/" in first), f"{job.status} {first} {job.error_message}")
            if not ok_first:
                continue
            status_before = job.status
            old_dir, base = os.path.dirname(first), f"{E2E_ROOT}/lib_us17{label}"
            # The sidecar case: a file of the user's next to ours keeps the
            # old folder from being removed.
            note = os.path.join(old_dir, "notiz.txt") if label == "sidecar" else None
            if note:
                with open(note, "w") as f:
                    f.write("vom Benutzer")
            with FakeGeo("Zürich"):
                rid, item, prepared = await rerun_job(job_id, ["IA-03"])
            job = await get_job(job_id)
            now = job.target_path or ""
            CLEANUP_FILES.append(now)
            words, _desc = file_keywords(now + ".xmp" if mode == "sidecar" else now)
            check(f"US17-{label}-02 Auftrag done, Status wie vorher", item.state == "done"
                  and job.status == status_before, f"item={item.state} {item.reason} {item.detail} {job.status}")
            if label == "plain":
                check(f"US17-{label}-03 ohne {{CITY}}: Pfad gleich", now == first and os.path.isfile(now), now)
            else:
                check(f"US17-{label}-03 Datei umgezogen, target_path nachgeführt",
                      "/Zürich/" in now and os.path.isfile(now) and not os.path.exists(first), f"{first} -> {now}")
                left = sorted(os.listdir(old_dir)) if os.path.isdir(old_dir) else None
                if note:
                    check(f"US17-{label}-03b alter Ordner mit fremder Datei bleibt, die Datei unberührt",
                          left == ["notiz.txt"] and open(note).read() == "vom Benutzer", f"{old_dir}: {left}")
                else:
                    check(f"US17-{label}-03b leerer alter Ordner entfernt, Kategorie-Ordner und Basis-Pfad bleiben",
                          left is None and os.path.isdir(os.path.dirname(old_dir)) and os.path.isdir(base),
                          f"{old_dir}: {left}")
            if mode == "sidecar":
                check(f"US17-{label}-04 Sidecar zog mit", os.path.isfile(now + ".xmp")
                      and not os.path.exists(first + ".xmp"), now + ".xmp")
            check(f"US17-{label}-05 alte Stichwörter nicht mehr in {'der Sidecar' if mode == 'sidecar' else 'der Datei'}",
                  "Zürich" in words and "Bern" not in words, f"{words}")
            res = await check_no_file_lost([job_id])
            check(f"US17-{label}-06 Invariante: keine Datei verloren", res.ok, res.summary())


# ══════════════════════════════════════════════════════════════
# Ausführung nach Abhängigkeiten (US-18 … US-20): helpers
# ══════════════════════════════════════════════════════════════
class StoryCrash(BaseException):
    """The process dies here (the pipeline's except Exception does not catch it)."""


def noise_jpg(path, w=320, h=240):
    """Random pixels: unique SHA-256 and pHash, also against old dev data."""
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.frombytes("RGB", (w, h), os.urandom(w * h * 3)).save(path, "JPEG", quality=90)
    return path


@contextlib.contextmanager
def replaced_step(code, fn):
    """A stand-in for one main module (pipeline.MAIN_STEPS is read at run time)."""
    import pipeline
    idx = next(i for i, (c, _) in enumerate(pipeline.MAIN_STEPS) if c == code)
    real = pipeline.MAIN_STEPS[idx]
    pipeline.MAIN_STEPS[idx] = (code, fn)
    try:
        yield real[1]
    finally:
        pipeline.MAIN_STEPS[idx] = real


def ai_stand_in(delay=0.0, stats=None):
    """IA-05 without the AI; `stats` counts how many run at once."""
    async def ia05(job, session):
        if stats is not None:
            stats["now"] = stats.get("now", 0) + 1
            stats["max"] = max(stats.get("max", 0), stats["now"])
        try:
            await asyncio.sleep(delay)
        finally:
            if stats is not None:
                stats["now"] -= 1
        return {"type": "", "tags": ["Stand-in"], "source": "", "description": "", "mood": "", "people_count": 0,
                "quality": "gut", "confidence": 0.9, "nsfw": False}
    return ia05


class FakeNominatim:
    """Nominatim behind the real throttle (_reverse_nominatim → _throttle →
    here): records when each request went out and how many at once."""

    def __init__(self, delay=0.0):
        self.delay, self.times, self.now, self.max = delay, [], 0, 0

    async def get(self, url, params, headers=None, max_attempts=4):
        self.times.append(time.monotonic())
        self.now += 1
        self.max = max(self.max, self.now)
        try:
            await asyncio.sleep(self.delay)
        finally:
            self.now -= 1

        class Resp:
            status_code = 200

            def json(self_inner):
                return {"address": {"country": "Schweiz", "state": "Bern", "city": "Bern"},
                        "display_name": "Bern, Schweiz"}
        return Resp()

    def __enter__(self):
        from pipeline import step_ia03_geocoding as geo
        self._old = geo._http_get_with_retry
        geo._http_get_with_retry = self.get
        geo._geo_cache.clear()
        return self

    def __exit__(self, *exc):
        from pipeline import step_ia03_geocoding as geo
        geo._http_get_with_retry = self._old
        geo._geo_cache.clear()


class ConfigStage:
    """Config values for a story, restored afterwards (missing keys removed)."""

    def __init__(self, **values):
        self.values = {k.replace("__", "."): v for k, v in values.items()}

    async def __aenter__(self):
        from config import config_manager
        import resources
        self.old = {k: await config_manager.get(k) for k in self.values}
        for k, v in self.values.items():
            await config_manager.set(k, v)
        resources.forget_sizes()
        return self

    async def __aexit__(self, *exc):
        import sqlalchemy
        from config import config_manager
        from database import async_session
        import resources
        for k, v in self.old.items():
            if v is None:
                async with async_session() as s:
                    await s.execute(sqlalchemy.text("DELETE FROM config WHERE key = :k"), {"k": k})
                    await s.commit()
            else:
                await config_manager.set(k, v)
        resources.forget_sizes()


async def queued_job(set_id, path, debug_key):
    return await insert_job(os.path.basename(path), path, debug_key, status="queued", use_immich=False,
                            set_id=set_id, source_inbox_path=INBOX, file_hash=sha256(path))


async def runs_of(job_id):
    import runs
    from database import async_session
    async with async_session() as s:
        return [runs.snapshot(r) for r in await runs.all_runs(s, job_id)]


async def wait_done(ids, timeout=300):
    from database import async_session
    from models import Job
    from sqlalchemy import select
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        async with async_session() as s:
            open_ = (await s.execute(select(Job.id).where(Job.id.in_(ids),
                                                         Job.status.in_(("queued", "processing"))))).scalars().all()
        if not open_:
            return True
        await asyncio.sleep(0.2)
    return False


def overlapping(rows):
    """Runs of one module that overlap in time (start/finish)."""
    by = {}
    for r in rows:
        if r.started_at and r.finished_at:
            by.setdefault(r.module, []).append((r.started_at, r.finished_at))
    bad = []
    for module, spans in by.items():
        spans.sort()
        bad += [module for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
    return bad


# ══════════════════════════════════════════════════════════════
# US-18: IA-03 neben IA-04, Absturz in IA-04 nach Ende von IA-03
# ══════════════════════════════════════════════════════════════
async def test_us18_parallel_and_crash():
    print("\n-- US-18: IA-03 parallel zu IA-04, Absturz in IA-04, Wiederaufnahme --")
    import subprocess
    from pipeline import run_pipeline
    async with RerunStage(), ConfigStage(pipeline__parallel_modules=True):
        set_id = await e2e_set("us18", target_mode="library", write_mode="direct")
        # A real HEIC (the container has no HEVC encoder): the lifecycle
        # test's source, made unique; IA-02 is pre-filled, so an earlier
        # run's copy is no duplicate.
        heic = f"{INBOX}/__e2e_us18_{TS}.heic"
        shutil.copy2("/app/data/__source_lifecycle.HEIC", heic)  # an iPhone photo with GPS
        with open(heic, "ab") as f:
            f.write(os.urandom(64))
        CLEANUP_FILES.append(heic)
        job_id = await queued_job(set_id, heic, f"E2E-US18-{TS}")
        from database import async_session
        from models import Job
        from test_support.seed import seed_results
        async with async_session() as s:
            await seed_results(s, await s.get(Job, job_id), {"IA-02": {"status": "skipped", "reason": "E2E US-18"}})
            await s.commit()

        geo = FakeGeo("Bern")
        original_answer = geo._answer

        async def slow_answer(*a, **k):
            await asyncio.sleep(2)
            return await original_answer(*a, **k)
        geo._answer = slow_answer

        async def crash_after_ia03(job, session):
            # IA-04 runs while IA-03 waits for its answer; the process dies
            # in IA-04 right after IA-03 has finished.
            for _ in range(100):
                await asyncio.sleep(0.1)
                ia03 = [r for r in await runs_of(job.id) if r.module == "IA-03"]
                if ia03 and ia03[-1].status == "ok":
                    break
            raise StoryCrash("Absturz in IA-04")

        crashed = False
        with geo, replaced_step("IA-04", crash_after_ia03), replaced_step("IA-05", ai_stand_in()):
            try:
                await run_pipeline(job_id)
            except StoryCrash:
                crashed = True
        rows = await runs_of(job_id)
        r3 = [r for r in rows if r.module == "IA-03"]
        r4 = [r for r in rows if r.module == "IA-04"]
        mid = await get_job(job_id)
        check("US18-01 Absturz in IA-04: IA-03 fertig (ok), IA-04 'running', Job 'processing'",
              crashed and r3 and r3[-1].status == "ok" and r4 and r4[-1].status == "running"
              and mid.status == "processing", f"{[(r.module, r.status) for r in rows]} {mid.status}")
        check("US18-02 IA-03 und IA-04 liefen gleichzeitig", r3 and r4 and r4[-1].started_at < r3[-1].finished_at,
              f"IA-03 {r3[-1].started_at:%H:%M:%S.%f}–{r3[-1].finished_at:%H:%M:%S.%f}, "
              f"IA-04 ab {r4[-1].started_at:%H:%M:%S.%f}" if r3 and r4 else "")

        # Restart: requeue_interrupted_jobs for this job, then the worker
        from sqlalchemy import update
        async with async_session() as s:
            await s.execute(update(Job).where(Job.id == job_id, Job.status == "processing")
                            .values(status="queued", retry_count=Job.retry_count + 1))
            await s.commit()
        with FakeGeo("Bern"), replaced_step("IA-05", ai_stand_in()):
            await run_pipeline(job_id)
        job = await get_job(job_id)
        rows = await runs_of(job_id)
        cur = {r.module: r for r in rows if r.status != "superseded"}
        r4_all = [r for r in rows if r.module == "IA-04"]
        check("US18-03 Wiederaufnahme: IA-03 Versuch 1 bleibt, IA-04 Versuch 2, Job done",
              job.status in ("done", "review") and cur["IA-03"].attempt == 1 and cur["IA-04"].attempt == 2
              and r4_all[0].status == "superseded" and "unterbrochen" in (r4_all[0].error or ""),
              f"{job.status} {job.error_message} IA-03 #{cur['IA-03'].attempt} IA-04 #{cur['IA-04'].attempt}")
        check("US18-04 HEIC konvertiert (IA-04 echt) und abgelegt", (job.step_result or {}).get("IA-04", {}).get("converted")
              and os.path.isfile(job.target_path or ""), f"{job.target_path}")
        CLEANUP_FILES.append(job.target_path or "")


# ══════════════════════════════════════════════════════════════
# US-19: Grenzen und Durchsatz
# ══════════════════════════════════════════════════════════════
THROUGHPUT = {}


async def _limit_run(set_id, n, label, *, ai_delay=0.5):
    """n library jobs through a worker of the test's own; returns
    (seconds, stats, ids)."""
    import pipeline
    from worker import pipeline_worker
    ids = []
    for i in range(n):
        path = noise_jpg(f"{INBOX}/__e2e_us19_{label}_{i}_{TS}.jpg")
        # each job its own place: no geocoding cache hit, every one asks
        add_gps(path, lat=46.0 + i * 0.01, lon=7.0 + i * 0.01)
        CLEANUP_FILES.append(path)
        ids.append(await queued_job(set_id, path, f"E2E-US19-{label}-{i}-{TS}"))
    ai = {}
    jobs = {"max": 0}
    stop = asyncio.Event()

    async def sample():
        while not stop.is_set():
            jobs["max"] = max(jobs["max"], len([j for j in pipeline._ACTIVE_RUNS if j in ids]))
            await asyncio.sleep(0.02)
    nominatim = FakeNominatim()
    with nominatim, replaced_step("IA-05", ai_stand_in(ai_delay, ai)):
        sampler = asyncio.create_task(sample())
        start = time.monotonic()
        worker_task = asyncio.create_task(pipeline_worker(stop, job_ids=ids, ignore_pause=True))
        finished = await wait_done(ids)
        seconds = time.monotonic() - start
        stop.set()
        await worker_task
        await sampler
    gaps = [b - a for a, b in zip(nominatim.times, nominatim.times[1:])]
    return seconds, {"finished": finished, "ai_max": ai.get("max", 0), "geo_max": nominatim.max,
                     "jobs_max": jobs["max"], "geo_calls": len(nominatim.times),
                     "geo_gap_min": min(gaps) if gaps else None}, ids


async def test_us19_limits():
    print("\n-- US-19: Grenzen (KI 1, Nominatim 1/s, 6 Jobs) und Durchsatz --")
    # One AI slot in all: the slots of every backend in use count (backend 1
    # runs the model of the live system, backend 2 an external one, AGENTS.md).
    async with RerunStage(), ConfigStage(ai__slots=1, ai2__slots=1, pipeline__max_jobs=6,
                                         pipeline__parallel_modules=True, pipeline__geo_slots=0,
                                         geo__provider="nominatim"):
        set_id = await e2e_set("us19", target_mode="library", write_mode="direct")
        seconds, st, ids = await _limit_run(set_id, 8, "lim")
        statuses = [(await get_job(j)).status for j in ids]
        for j in ids:
            CLEANUP_FILES.append((await get_job(j)).target_path or "")
        check("US19-01 alle 8 Jobs fertig", st["finished"] and all(s in ("done", "review") for s in statuses),
              f"{statuses}")
        check("US19-02 höchstens 1 IA-05 gleichzeitig (ai.slots = 1)", st["ai_max"] == 1, f"{st}")
        check("US19-03 höchstens 1 Geocoding gleichzeitig, Abstand ≥ 1,1 s",
              st["geo_max"] == 1 and st["geo_calls"] == 8 and st["geo_gap_min"] is not None
              and st["geo_gap_min"] >= 1.09, f"{st}")
        check("US19-04 höchstens 6 Jobs gleichzeitig, mehr als einer", 1 < st["jobs_max"] <= 6, f"{st}")
        rows = [r for j in ids for r in await runs_of(j)]
        check("US19-05 keine überlappenden Läufe eines Moduls je Job",
              not [j for j in ids if overlapping([r for r in rows if r.job_id == j])])

        # Throughput: 20 jobs each, as before step 6 (one job per AI slot,
        # strictly one module after the other), and with the limits.
        results = {}
        for label, cfg in (("vorher", {"pipeline__max_jobs": 1, "pipeline__parallel_modules": False}),
                           ("ohne_parallel", {"pipeline__parallel_modules": False}),
                           ("mit_parallel", {"pipeline__parallel_modules": True})):
            async with ConfigStage(**cfg):
                seconds, st, ids = await _limit_run(set_id, 20, label)
            for j in ids:
                CLEANUP_FILES.append((await get_job(j)).target_path or "")
            results[label] = (seconds, st)
        THROUGHPUT.update({k: round(20 / v[0] * 60, 1) for k, v in results.items()})
        print(f"  Durchsatz (Jobs/min, 20 Jobs, KI-Attrappe 0,5 s, Nominatim 1,1 s): {THROUGHPUT}")
        on, off = results["mit_parallel"][0], results["ohne_parallel"][0]
        check("US19-06 20 Jobs mit parallel_modules nicht langsamer als ohne",
              all(v[1]["finished"] for v in results.values()) and on <= off * 1.15 + 1.0,
              f"mit {on:.1f} s, ohne {off:.1f} s, vorher {results['vorher'][0]:.1f} s")


# ══════════════════════════════════════════════════════════════
# US-20: kein doppelter Lauf
# ══════════════════════════════════════════════════════════════
async def test_us20_no_double_run():
    print("\n-- US-20: kein doppelter Lauf --")
    import reruns
    import worker
    import fileops
    import pipeline
    from pipeline import rerun as rerun_plan, reset_job_for_retry, run_pipeline
    async with RerunStage():
        set_id = await e2e_set("us20", target_mode="library", write_mode="direct")
        reprocess_dir = f"{E2E_ROOT}/reprocess20"

        async def done_job(tag):
            path = noise_jpg(f"{INBOX}/__e2e_us20_{tag}_{TS}.jpg")
            add_gps(path)
            CLEANUP_FILES.append(path)
            jid = await queued_job(set_id, path, f"E2E-US20-{tag}-{TS}")
            with FakeGeo("Bern"), replaced_step("IA-05", ai_stand_in()):
                await run_pipeline(jid)
            return jid

        # 1. Two starts for the same job
        a = await done_job("a")
        key = (await get_job(a)).debug_key
        first = await reruns.create({"modules": ["IA-03"], "target": {"kind": "jobs", "keys": [key]}})
        E2E_RERUNS.append(first["rerun_id"])
        try:
            await reruns.create({"modules": ["IA-03"], "target": {"kind": "jobs", "keys": [key]}})
            second = None
        except rerun_plan.RerunError as exc:
            second = (exc.key, exc.status)
        check("US20-01 zweiter Start desselben Jobs: 409 already_pending", second == ("already_pending", 409),
              f"{second}")

        # 2. Preparation against a retry, at the same moment
        from database import async_session
        from models import RerunItem
        from pipeline import reprocess
        from sqlalchemy import select
        async with async_session() as s:
            item_id = (await s.execute(select(RerunItem.id).where(RerunItem.rerun_id == first["rerun_id"]))).scalar()
        await rerun_plan._set_item(item_id, "pending", state="preparing")
        old_dir = reprocess.REPROCESS_DIR
        reprocess.REPROCESS_DIR = reprocess_dir
        try:
            prepared, retried = await asyncio.gather(rerun_plan.prepare(item_id), reset_job_for_retry(a))
        finally:
            reprocess.REPROCESS_DIR = old_dir
        check("US20-02 Vorbereitung gegen Retry: genau einer gewinnt den Claim",
              (prepared.state == "queued") != bool(retried), f"prep={prepared.state}/{prepared.reason} retry={retried}")
        with FakeGeo("Zürich"), replaced_step("IA-05", ai_stand_in()):
            reprocess.REPROCESS_DIR = reprocess_dir
            try:
                await run_pipeline(a)
            finally:
                reprocess.REPROCESS_DIR = old_dir
        job = await get_job(a)
        CLEANUP_FILES.append(job.target_path or "")
        check("US20-03 der Gewinner läuft durch, keine überlappenden Läufe", job.status in ("done", "review")
              and not overlapping(await runs_of(a)), f"{job.status} {job.error_message}")

        # 3. Worker against run_pipeline for one queued job
        path = noise_jpg(f"{INBOX}/__e2e_us20_b_{TS}.jpg")
        add_gps(path)
        CLEANUP_FILES.append(path)
        b = await queued_job(set_id, path, f"E2E-US20-b-{TS}")
        with FakeGeo("Bern"), replaced_step("IA-05", ai_stand_in(0.2)):
            await asyncio.gather(worker._run_job(b, "b", f"E2E-US20-b-{TS}"), run_pipeline(b), run_pipeline(b))
        rows = await runs_of(b)
        job = await get_job(b)
        CLEANUP_FILES.append(job.target_path or "")
        per = {}
        for r in rows:
            per[r.module] = per.get(r.module, 0) + 1
        check("US20-04 Worker gegen run_pipeline: genau ein Lauf je Modul, nichts überlappt",
              job.status in ("done", "review") and all(n == 1 for n in per.values()) and len(per) == 11
              and not overlapping(rows), f"{job.status} {per}")

        # 4. Watchdog while an upload (an open file operation) runs: not touched
        path = noise_jpg(f"{INBOX}/__e2e_us20_c_{TS}.jpg")
        CLEANUP_FILES.append(path)
        c = await queued_job(set_id, path, f"E2E-US20-c-{TS}")
        gate = asyncio.Event()
        op = {}

        async def uploading(job, session):
            jref = await fileops._job_ref(job)
            op["id"], _ = await fileops._begin(jref, op="upload", actor="IA-08", src_kind="local",
                                               src=job.original_path)
            await gate.wait()
            await fileops._fail(op["id"], "Test: Upload abgebrochen")
            return {"category": "test", "moved": False}

        with FakeGeo("Bern"), replaced_step("IA-05", ai_stand_in()), replaced_step("IA-08", uploading):
            task = asyncio.create_task(worker._run_job(c, "c", f"E2E-US20-c-{TS}"))
            for _ in range(200):
                await asyncio.sleep(0.05)
                if op.get("id"):
                    break
            old_timeout = worker.STALE_TIMEOUT_S
            worker.STALE_TIMEOUT_S = 0.3
            try:
                await asyncio.sleep(0.5)
                await worker.recover_stale_jobs({task}, {c: task})
            finally:
                worker.STALE_TIMEOUT_S = old_timeout
            mid = await get_job(c)
            check("US20-05 Watchdog bei laufendem Upload: Job läuft weiter (nicht zurückgestellt, nicht abgebrochen)",
                  mid.status == "processing" and not task.done() and (mid.retry_count or 0) == 0,
                  f"{mid.status} task_done={task.done()}")
            gate.set()
            await task
        job = await get_job(c)
        check("US20-06 danach normal beendet", job.status in ("done", "review"), f"{job.status} {job.error_message}")


# ══════════════════════════════════════════════════════════════
# Tag-Gruppen (US-21, US-22): helpers
# ══════════════════════════════════════════════════════════════
TG_TAGS_BEFORE: set = set()
TG_FLAT: list[str] = []          # flat tags US-22's first run may have created
TG_AI = {"type": "Persönliches Foto", "source": "Kamerafoto", "tags": [f"Konzert{TS}", "Bühne"],
         "quality": "blurry", "description": "", "mood": "", "people_count": 0, "confidence": 0.9, "nsfw": False}


async def tg_ia05(job, session):
    return dict(TG_AI)


async def tg_ia06(job, session):
    return {"has_text": True, "text": "Eintritt"}


class FakeSuburb(FakeGeo):
    """FakeGeo with a suburb: the place as four levels."""

    async def _answer(self, *args, **kwargs):
        self.calls += 1
        return {"country": "Schweiz", "state": self.city, "city": self.city, "suburb": "Länggasse",
                "display_name": f"Länggasse, {self.city}, Schweiz"}


async def tg_set(name, *, groups, folder_mode="none", albums=False):
    from database import async_session
    from models import ProcessingSet
    set_id = await e2e_set(name, target_mode="immich", write_mode="direct")
    async with async_session() as s:
        ps = await s.get(ProcessingSet, set_id)
        ps.tag_groups, ps.folder_tag_mode, ps.folder_albums = groups, folder_mode, albums
        await s.commit()
    return set_id


async def refresh_from_sidecar(asset_id):
    """Immich reads the asset's file and sidecar again; tags come from the
    sidecar's TagsList (measured: a tag only in the sidecar comes back)."""
    import httpx
    from immich_client import get_immich_config
    url, key = await get_immich_config()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{url}/api/assets/jobs", headers={"x-api-key": key},
                         json={"assetIds": [asset_id], "name": "refresh-metadata"})
    await asyncio.sleep(4)
    return r.status_code


async def cleanup_tag_group_stories():
    """After the assets are gone: the tags US-21/US-22 created — below the
    roots (a root only if it did not exist before), the content tags and the
    flat ones of US-22's first run."""
    import tag_groups as tg
    from content_language import ALL_ROOTS
    from immich_client import delete_tag, list_tags
    if not TG_TAGS_BEFORE:
        return
    # Twice: Immich deletes an asset in a job of its own, and a metadata job
    # of the asset still queued can create a tag from its file once more.
    for attempt in range(2):
        await asyncio.sleep(3)
        try:
            tags = await list_tags()
            by_id = {t["id"]: t for t in tags}
            for t in tags:
                value = t.get("value") or ""
                if value in TG_TAGS_BEFORE:
                    continue
                parent = by_id.get(t.get("parentId"))
                if parent is not None and parent.get("value") not in TG_TAGS_BEFORE:
                    continue  # goes with its new parent
                if tg.is_grouped(value) or value in ALL_ROOTS or value in TG_FLAT or str(TS) in value:
                    await delete_tag(t["id"])
        except Exception as exc:
            print(f"  cleanup: tag groups: {exc}")


# ══════════════════════════════════════════════════════════════
# US-21: Tag-Gruppen — fünf Wurzeln als Baum in Immich
# ══════════════════════════════════════════════════════════════
async def test_us21_tag_groups():
    print("\n-- US-21: Tag-Gruppen: Unterordner + GPS -> fünf Wurzeln als Baum --")
    import subprocess
    import tag_groups as tg
    from immich_client import get_asset_original, list_tags
    if not TG_TAGS_BEFORE:
        TG_TAGS_BEFORE.update(t.get("value") for t in await list_tags())
    async with RerunStage():
        set_id = await tg_set("us21", groups=True, folder_mode="nested")
        top = f"Konzerte{TS}"
        folder = f"{INBOX}/{top}/Gurten/2024"
        os.makedirs(folder, exist_ok=True)
        path = f"{folder}/__e2e_us21_{TS}.jpg"
        make_unique_jpg(path)
        add_gps(path)
        CLEANUP_FILES.append(path)
        with FakeSuburb("Bern"), replaced_step("IA-05", tg_ia05), replaced_step("IA-06", tg_ia06):
            job_id = await create_and_run_job(f"__e2e_us21_{TS}.jpg", path, use_immich=True, set_id=set_id)
        job = await get_job(job_id)
        ia08 = (job.step_result or {}).get("IA-08") or {}
        check("US21-01 Job done, Asset in Immich, IA-08 ohne Warnung",
              job.status == "done" and bool(job.immich_asset_id) and ia08.get("status") != "warning",
              f"{job.status} {job.error_message} {ia08.get('reason') or ''}")
        if not job.immich_asset_id:
            return
        asset_id = job.immich_asset_id
        CLEANUP_ASSETS.append(asset_id)
        want = tg.grouped_tags(category_label="Persönliches Foto", ai=TG_AI,
                               geo={"country": "Schweiz", "state": "Bern", "city": "Bern", "suburb": "Länggasse"},
                               ocr={"has_text": True}, folder_paths=[f"{tg.ALBUM}/{top}/Gurten"])
        check("US21-02 alle fünf Gruppen (Jahres-Ordner weggelassen), Inhalts-Tags flach",
              [r for r in tg.ROOTS if any(p.startswith(r + "/") for p in want)] == list(tg.ROOTS)
              and f"{tg.ALBUM}/{top}/Gurten" in want and f"Konzert{TS}" in want, f"{want}")
        tags = sorted(await get_immich_tags(asset_id))
        check("US21-03 Asset trägt genau die Gruppen-Pfade (an den Blättern) und die Inhalts-Tags, sonst nichts Flaches",
              tags == sorted(want), f"{tags}")
        by_value = {t.get("value"): t for t in await list_tags()}
        tree_ok = all(by_value.get(r) and not by_value[r].get("parentId") for r in tg.ROOTS)
        for p in want:
            parts = p.split("/")
            for i in range(1, len(parts)):
                child, parent = by_value.get("/".join(parts[:i + 1])), by_value.get("/".join(parts[:i]))
                tree_ok = tree_ok and bool(child and parent) and child.get("parentId") == parent.get("id")
        check("US21-04 die fünf Wurzeln als Baum (Eltern-Tags mit Kindern)", tree_ok)
        new_roots = sorted(v for v, t in by_value.items() if not t.get("parentId") and v not in TG_TAGS_BEFORE)
        allowed = set(tg.ROOTS) | set(tg.content_tags(TG_AI))
        check("US21-05 keine neue Wurzel ausser den Gruppen und den Inhalts-Tags (kein Jahr, kein Orts-/Ordnerwort)",
              set(new_roots) <= allowed, f"{new_roots}")
        original = await get_asset_original(asset_id)
        tl = []
        if original:
            tmp = f"{E2E_ROOT}/us21_original.jpg"
            with open(tmp, "wb") as f:
                f.write(original[0])
            out = subprocess.run(["exiftool", "-j", "-TagsList", tmp], capture_output=True)
            v = (__import__("json").loads(out.stdout or b"[{}]") or [{}])[0].get("TagsList")
            tl = [str(x) for x in (v if isinstance(v, list) else [v] if v else [])]
        check("US21-06 Datei in Immich: TagsList mit den Pfaden", tl == want, f"{tl}")


# ══════════════════════════════════════════════════════════════
# US-22: Tag-Gruppen nachträglich — Neu ausführen IA-07+IA-08 (API)
# ══════════════════════════════════════════════════════════════
async def test_us22_tag_groups_rerun():
    print("\n-- US-22: Tag-Gruppen eingeschaltet -> Neu ausführen IA-07+IA-08 (API) --")
    import tag_groups as tg
    import job_view
    from database import async_session
    from immich_client import list_tags, tag_asset
    from models import ProcessingSet
    from pipeline import rerun as rerun_plan
    if not TG_TAGS_BEFORE:
        TG_TAGS_BEFORE.update(t.get("value") for t in await list_tags())
    async with RerunStage():
        set_id = await tg_set("us22", groups=False)
        path = f"{INBOX}/__e2e_us22_{TS}.jpg"
        make_unique_jpg(path)
        add_gps(path)
        CLEANUP_FILES.append(path)
        with FakeSuburb("Bern"), replaced_step("IA-05", tg_ia05), replaced_step("IA-06", tg_ia06):
            job_id = await create_and_run_job(f"__e2e_us22_{TS}.jpg", path, use_immich=True, set_id=set_id)
        job = await get_job(job_id)
        if job.immich_asset_id:
            CLEANUP_ASSETS.append(job.immich_asset_id)
        # The notes follow the language of the content, without groups too.
        flat = ["Persönliches Foto", "Kamerafoto", f"Konzert{TS}", "Bühne", "Schweiz", "Bern", "Länggasse",
                tg.NOTE_BLURRY, tg.NOTE_TEXT]
        TG_FLAT.extend(flat)
        tags0 = await get_immich_tags(job.immich_asset_id) if job.immich_asset_id else []
        check("US22-01 Erstlauf ohne Gruppen: MAs flache Tags in Immich",
              job.status == "done" and set(flat) <= set(tags0) and not any(tg.is_grouped(t) for t in tags0),
              f"{job.status} {tags0}")
        if not job.immich_asset_id:
            return
        asset_id = job.immich_asset_id
        user_tag = f"E2E-Eigenes-{TS}"
        E2E_TAGS.append(user_tag)
        await tag_asset(asset_id, user_tag)

        async with async_session() as s:
            (await s.get(ProcessingSet, set_id)).tag_groups = True
            await s.commit()
        rows = (await job_view.job_runs([job_id]))[job_id]
        stale = (await rerun_plan.stale_modules([job], {job_id: rows}))[job_id]
        check("US22-02 eingeschaltet: IA-07 und IA-08 veraltet", {"IA-07", "IA-08"} <= set(stale), f"{sorted(stale)}")

        rid, item, prepared = await rerun_job(job_id, ["IA-07", "IA-08"], immich="api")
        job = await get_job(job_id)
        check("US22-03 Auftrag done, gleiches Asset", item.state == "done" and job.immich_asset_id == asset_id,
              f"prep={prepared} item={item.state} {item.reason} {item.detail}")
        want = tg.grouped_tags(category_label="Persönliches Foto", ai=TG_AI,
                               geo={"country": "Schweiz", "state": "Bern", "city": "Bern", "suburb": "Länggasse"},
                               ocr={"has_text": True})
        tags = sorted(await get_immich_tags(asset_id))
        check("US22-04 Gruppen-Pfade da, MAs flache Tags weg (Inhalts-Tags bleiben), Benutzer-Tag bleibt",
              tags == sorted([*want, user_tag]), f"{tags}")
        status = await refresh_from_sidecar(asset_id)
        tags = sorted(await get_immich_tags(asset_id))
        check("US22-05 auch in Immichs Sidecar: Neueinlesen bringt keinen flachen MA-Tag zurück",
              status in (200, 204) and tags == sorted([*want, user_tag]), f"{status} {tags}")
        ops = await ledger_ops(job_id)
        check("US22-06 API-Modus: kein Upload, kein Ersetzen beim Neu ausführen",
              len([o for o in ops if o.op in ("upload", "replace")]) == 1, f"{[(o.op, o.state) for o in ops]}")


async def cleanup_rerun_stories():
    """Requests, items and sets of the rerun stories; the user tag and the album."""
    import httpx
    from database import async_session
    from immich_client import delete_tag, get_immich_config, list_tags
    from models import LibraryCategory, ProcessingSet, Rerun, RerunItem, SortingRule
    from sqlalchemy import delete, select
    async with async_session() as s:
        ids = set(E2E_RERUNS)
        if CLEANUP_JOBS:
            ids |= set((await s.execute(select(RerunItem.rerun_id).where(
                RerunItem.job_id.in_(CLEANUP_JOBS)))).scalars().all())
        if ids:
            await s.execute(delete(RerunItem).where(RerunItem.rerun_id.in_(ids)))
            await s.execute(delete(Rerun).where(Rerun.id.in_(ids)))
        if E2E_SETS:
            await s.execute(delete(SortingRule).where(SortingRule.set_id.in_(E2E_SETS)))
            await s.execute(delete(LibraryCategory).where(LibraryCategory.set_id.in_(E2E_SETS)))
            await s.execute(delete(ProcessingSet).where(ProcessingSet.id.in_(E2E_SETS)))
        await s.commit()
    try:
        for t in await list_tags():
            if t.get("value") in E2E_TAGS:
                await delete_tag(t["id"])
        if E2E_ALBUMS:
            url, key = await get_immich_config()
            async with httpx.AsyncClient(timeout=30) as c:
                for a in (await c.get(f"{url}/api/albums", headers={"x-api-key": key})).json():
                    if a.get("albumName") in E2E_ALBUMS:
                        await c.delete(f"{url}/api/albums/{a['id']}", headers={"x-api-key": key})
    except Exception as exc:
        print(f"  cleanup: rerun tags/albums: {exc}")


# ══════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════
# ══════════════════════════════════════════════════════════════
# US-23 … US-25: a service the pipeline needs is missing
# The pipeline pauses itself, the job that noticed waits in the queue
# (nothing in error/, no review, no warning on the job) and goes on once
# the app's health watcher sees the service back.
# ══════════════════════════════════════════════════════════════
async def pause_state():
    from config import config_manager
    return {k: await config_manager.get(f"pipeline.{k}", "")
            for k in ("paused", "auto_paused_reason", "auto_paused_detail")}


async def wait_resumed(timeout=120):
    from config import config_manager
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not await config_manager.get("pipeline.paused", False):
            return True
        await asyncio.sleep(1)
    return False


_PAUSE_KEYS = ("paused", "auto_paused_reason", "auto_paused_at", "auto_paused_detail", "auto_paused_paths")


async def saved_pause():
    from config import config_manager
    return {k: await config_manager.get(f"pipeline.{k}") for k in _PAUSE_KEYS}


async def restore_pause(saved):
    from config import config_manager
    for key in _PAUSE_KEYS:
        await config_manager.set(f"pipeline.{key}", saved[key] if saved[key] is not None
                                 else (False if key == "paused" else ""))


async def service_story(tag, label, stage, reason, *, module, use_immich=False, gps=False,
                        detail_has=None):
    """A job runs while `stage` makes a service unusable, then the service comes back."""
    path = f"{INBOX}/__e2e_{tag.lower()}_{TS}.jpg"
    make_unique_jpg(path)
    if gps:
        add_gps(path, *gps)  # coordinates of its own: IA-03 caches per process
    CLEANUP_FILES.append(path)
    # The story needs the app's worker; the state found is restored afterwards.
    found = await saved_pause()
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    try:
        async with stage:
            job_id = await create_and_run_job(os.path.basename(path), path, use_immich=use_immich)
            job = await get_job(job_id)
            state = await pause_state()
            check(f"{tag}-01 Pipeline auto-pausiert ({reason})",
                  bool(state["paused"]) and state["auto_paused_reason"] == reason, str(state))
            if detail_has:
                check(f"{tag}-02 Grund nennt {label}", detail_has in (state["auto_paused_detail"] or ""),
                      state["auto_paused_detail"])
            check(f"{tag}-03 Job wartet in der Warteschlange (kein Fehler, kein Review)",
                  job.status == "queued" and not job.error_message, f"status={job.status} msg={job.error_message}")
            check(f"{tag}-04 Datei liegt noch am Ort (nicht in error/)",
                  os.path.exists(path) and "/error/" not in (job.original_path or ""), job.original_path)
            current = {r.module: r for r in await runs_of(job_id) if r.status != "superseded"}
            check(f"{tag}-05 {module} hat kein Ergebnis (läuft nach dem Fortsetzen)", module not in current,
                  str({m: r.status for m, r in current.items()}))
            if use_immich:
                check(f"{tag}-06 kein Asset angelegt", not job.immich_asset_id, str(job.immich_asset_id))
        # The service is back: the app's health watcher resumes, its worker runs the job.
        check(f"{tag}-07 Pipeline läuft wieder (Health-Watcher)", await wait_resumed(), str(await pause_state()))
        done = await wait_done([job_id], timeout=300)
        job = await get_job(job_id)
        if job.immich_asset_id:
            CLEANUP_ASSETS.append(job.immich_asset_id)
        if job.target_path and not job.target_path.startswith("immich:"):
            CLEANUP_FILES.append(job.target_path)
        check(f"{tag}-08 Job danach fertig", done and job.status == "done", f"status={job.status}")
        current = {r.module: r for r in await runs_of(job_id) if r.status != "superseded"}
        check(f"{tag}-09 {module} danach gelaufen, ohne Fehler",
              module in current and current[module].status == "ok",
              str(current.get(module) and current[module].status))
    finally:
        await restore_pause(found)


async def test_us23_ai_model_missing():
    print("\n-- US-23: KI-Modell fehlt auf dem KI-Server --")
    from config import config_manager
    missing = f"ma-e2e-gibt-es-nicht-{TS}"
    # The model of every backend in use: dev runs the model of the live
    # system (backend 1) or a fast external one (backend 2), see AGENTS.md.
    stage = {f"{prefix}__model": missing for prefix, module in (("ai", "ki_analyse"), ("ai2", "ki_analyse_2"))
             if await config_manager.is_module_enabled(module)}
    await service_story("US23", "das Modell", ConfigStage(**stage),
                        "ai_unreachable", module="IA-05", detail_has=missing)


async def test_us31_ai_failover():
    """US-31: one AI backend does not answer, the other takes over — the job
    runs through, the pipeline never pauses (ai_backends failover)."""
    print("\n-- US-31: ein KI-Backend fällt aus, das andere übernimmt --")
    import sqlalchemy
    from config import config_manager
    from database import async_session
    from models import Config, SystemLog
    from routers.dashboard import _check_ai_backends
    from i18n import load_lang
    rows = [f"{p}.{k}" for p in ("ai", "ai2") for k in ("backend_url", "model", "api_key", "slots")]
    async with async_session() as s:
        saved = {r.key: (r.value, r.encrypted) for r in (await s.execute(
            sqlalchemy.select(Config).where(Config.key.in_(rows)))).scalars().all()}
    modules = {m: await config_manager.is_module_enabled(m) for m in ("ki_analyse", "ki_analyse_2")}
    # The backend in use goes to slot 2; slot 1 gets one that does not answer.
    # A request goes to slot 1 first while it has a free slot.
    prefix = "ai2" if modules["ki_analyse_2"] else "ai"
    working = {k: await config_manager.get(f"{prefix}.{k}", "") for k in ("backend_url", "model", "api_key")}
    dead_model = f"ma-e2e-tot-{TS}"  # a new backend per run: the failover remembers by URL and model
    path = f"{INBOX}/__e2e_us31_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)
    found = await saved_pause()
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    async with async_session() as s:
        last_log = (await s.execute(sqlalchemy.select(sqlalchemy.func.max(SystemLog.id)))).scalar() or 0
    try:
        await config_manager.set("ai2.backend_url", working["backend_url"])
        await config_manager.set("ai2.model", working["model"])
        await config_manager.set("ai2.api_key", working["api_key"] or "", encrypted=True)
        await config_manager.set("ai.backend_url", "http://127.0.0.1:9/v1")
        await config_manager.set("ai.model", dead_model)
        await config_manager.set_module_enabled("ki_analyse", True)
        await config_manager.set_module_enabled("ki_analyse_2", True)
        job_id = await create_and_run_job(os.path.basename(path), path, use_immich=False)
        done = await wait_done([job_id], timeout=300)
        job = await get_job(job_id)
        if job.target_path and not job.target_path.startswith("immich:"):
            CLEANUP_FILES.append(job.target_path)
        state = await pause_state()
        ia05 = (job.step_result or {}).get("IA-05") or {}
        check("US31-01 Job fertig, IA-05 mit Ergebnis", done and job.status == "done" and bool(ia05.get("tags")),
              f"status={job.status} IA-05={str(ia05)[:160]}")
        check("US31-02 IA-05 lief auf dem Backend, das antwortet", ia05.get("_model") == working["model"],
              f"{ia05.get('_model')}")
        check("US31-03 Pipeline nie pausiert", not state["paused"] and not state["auto_paused_reason"], str(state))
        async with async_session() as s:
            logged = (await s.execute(sqlalchemy.select(SystemLog.message, SystemLog.detail).where(
                SystemLog.id > last_log, SystemLog.message.like("KI-Backend 1 nicht bereit%")))).all()
        check("US31-04 Log: Backend 1 beiseitegestellt, mit Adresse und Grund",
              any("127.0.0.1:9" in (d or "") for _, d in logged), f"{logged}")
        ready, detail = await _check_ai_backends(load_lang("de"))
        check("US31-05 Dienst-Prüfung: KI bereit, solange ein Backend bereit ist, nennt das ausgefallene",
              ready and "127.0.0.1:9" in detail, detail)
    finally:
        async with async_session() as s:
            for key in rows:
                row = await s.get(Config, key)
                if key in saved:
                    value, encrypted = saved[key]
                    if row is None:
                        s.add(Config(key=key, value=value, encrypted=encrypted))
                    else:
                        row.value, row.encrypted = value, encrypted
                elif row is not None:
                    await s.delete(row)
            await s.commit()
        for module, enabled in modules.items():
            await config_manager.set_module_enabled(module, enabled)
        await restore_pause(found)


async def test_us32_model_that_thinks():
    """US-32: a backend saved with a model that thinks before it answers.
    Saving checks the model (ai_backends.model_caps) and switches thinking
    off; a photo runs through IA-05 with reasoning_effort "none". The model
    is a stub on a port of this container — no backend with such a model is
    always there on dev; it thinks unless told not to, and answers IA-05
    with valid JSON."""
    print("\n-- US-32: ein Modell, das vor der Antwort denkt --")
    import json
    import socket
    import httpx
    import sqlalchemy
    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    import ai_backends
    from config import config_manager
    from database import async_session
    from models import Config
    model = f"e2e/denker-{TS}"
    asked: list[dict] = []

    async def models(request):
        return JSONResponse({"data": [{"id": model, "object": "model"}]})

    async def completions(request):
        body = await request.json()
        asked.append(body)
        if body.get("reasoning_effort") != "none":
            return JSONResponse({"choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                                 "usage": {"completion_tokens_details": {"reasoning_tokens": 64}}})
        pictures = [p["image_url"]["url"] for m in body["messages"] if isinstance(m.get("content"), list)
                    for p in m["content"] if p.get("type") == "image_url"]
        number = next((str(n) for n in ai_backends.TEST_NUMBERS
                       if pictures and ai_backends.number_picture(str(n)) == pictures[0]), None)
        content = number or json.dumps({
            "type": "Persönliches Foto", "source": "Kamerafoto", "tags": [f"Denker{TS}"],
            "description": "Ein Testbild.", "mood": "outdoor", "people_count": 0, "quality": "good",
            "confidence": 0.9, "nsfw": False})
        return JSONResponse({"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                             "usage": {"completion_tokens_details": {"reasoning_tokens": 0}}})

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/v1"
    server = uvicorn.Server(uvicorn.Config(Starlette(routes=[
        Route("/v1/models", models), Route("/v1/chat/completions", completions, methods=["POST"])]),
        host="127.0.0.1", port=port, log_level="warning"))
    serving = asyncio.create_task(server.serve())
    rows = [f"{p}.{k}" for p in ("ai", "ai2") for k in ("backend_url", "model", "api_key", "slots")] + [ai_backends.CAPS_KEY]
    async with async_session() as s:
        saved = {r.key: (r.value, r.encrypted) for r in (await s.execute(
            sqlalchemy.select(Config).where(Config.key.in_(rows)))).scalars().all()}
    modules = {m: await config_manager.is_module_enabled(m) for m in ("ki_analyse", "ki_analyse_2")}
    path = f"{INBOX}/__e2e_us32_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)
    found = await saved_pause()
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    try:
        while not server.started:
            await asyncio.sleep(0.05)
        await config_manager.set_module_enabled("ki_analyse_2", False)
        async with httpx.AsyncClient(base_url="http://localhost:8000", timeout=60) as c:
            r = (await c.put("/settings/ai-backends/1", json={"enabled": True, "url": url, "model": model,
                                                              "slots": 1, "api_key": ""})).json()
        caps = (await ai_backends.known_caps(url, [model]))[model]
        check("US32-01 Speichern prüft das Modell: denkt, Denken abschaltbar, versteht Bilder",
              r.get("ok") and caps.get("thinks") and caps.get("no_think") and caps.get("usable"), f"{caps}")
        asked.clear()
        job_id = await create_and_run_job(os.path.basename(path), path, use_immich=False)
        done = await wait_done([job_id], timeout=300)
        job = await get_job(job_id)
        if job.target_path and not job.target_path.startswith("immich:"):
            CLEANUP_FILES.append(job.target_path)
        ia05 = (job.step_result or {}).get("IA-05") or {}
        check("US32-02 Job fertig, IA-05 mit der Antwort des Modells",
              done and job.status == "done" and f"Denker{TS}" in (ia05.get("tags") or []),
              f"status={job.status} IA-05={str(ia05)[:160]}")
        sent = [b.get("reasoning_effort") for b in asked]
        check("US32-03 jede Anfrage mit reasoning_effort none, keine ohne", sent and set(sent) == {"none"}, f"{sent}")
    finally:
        server.should_exit = True
        await serving
        async with async_session() as s:
            for key in rows:
                row = await s.get(Config, key)
                if key in saved:
                    value, encrypted = saved[key]
                    if row is None:
                        s.add(Config(key=key, value=value, encrypted=encrypted))
                    else:
                        row.value, row.encrypted = value, encrypted
                elif row is not None:
                    await s.delete(row)
            await s.commit()
        for module, enabled in modules.items():
            await config_manager.set_module_enabled(module, enabled)
        await restore_pause(found)


async def _place_photo(name, city, words, set_id):
    """A photo with GPS through the pipeline, geocoded to `city`, the AI
    writing `words`. Returns (job id, asset id)."""
    path = f"{INBOX}/__e2e_{name}_{TS}.jpg"
    make_unique_jpg(path)
    add_gps(path)
    CLEANUP_FILES.append(path)

    async def ia05(job, session):
        return {**TG_AI, "tags": list(words), "quality": "gut"}
    with FakeGeo(city), replaced_step("IA-05", ia05):
        job_id = await create_and_run_job(os.path.basename(path), path, use_immich=True, set_id=set_id)
    asset = (await get_job(job_id)).immich_asset_id
    if asset:
        CLEANUP_ASSETS.append(asset)
    return job_id, asset


async def _run_merge_places(names):
    """"Schreibweisen zusammenführen" in Immich, without the AI: carry out the
    ticked proposals for `names`. Returns them."""
    from routers import api, tools
    api._cleanup_reset("tag_merge")
    await tools._scan_merge(False, True, False, False)
    items = [i for i in (api._cleanup_progress.get("result") or {}).get("items") or [] if i["name"] in names]
    api._cleanup_reset("tag_merge")
    await tools._merge_apply({i["id"] for i in items if i["selected"]})
    await asyncio.sleep(4)
    return items


async def test_us33_place_name_into_tree():
    """US-33: a flat place name goes into the places tree ("Schreibweisen
    zusammenführen"): the photo taken there carries its place already and
    loses the flat tag. The town is one of the test's own (a real one would
    be shared with the rest of the dev library)."""
    print("\n-- US-33: flacher Ortsname wandert in den Ortsbaum --")
    from immich_client import delete_tag, ensure_tag_path, list_tags, tag_assets
    town = f"E2Estadt{TS}"
    node = f"03 Orte/Schweiz/{town}"
    async with RerunStage():
        try:
            set_id = await tg_set("us33", groups=True)
            _job, asset = await _place_photo("us33", town, ["Brunnen"], set_id)
            flat = await ensure_tag_path(town)
            await tag_assets(flat["id"], [asset])
            await asyncio.sleep(4)  # Immich's index lags behind a tag write
            items = await _run_merge_places([town])
            check("US33-01 Vorschlag: der flache Ortsname in seinen Ast, angehakt, das Bild hat ihn schon",
                  len(items) == 1 and items[0]["kind"] == "place" and items[0]["into"] == node and items[0]["selected"]
                  and items[0]["with_place"] == 1 and items[0]["without_place"] == 0, f"{items}")
            tags = await get_immich_tags(asset)
            check("US33-02 das Bild trägt den Ast, das flache Tag ist weg",
                  node in tags and town not in tags and town not in {t["value"] for t in await list_tags()},
                  f"{sorted(tags)}")
        finally:
            for t in await list_tags():
                if t["value"] in (node, town):
                    await delete_tag(t["id"])


async def test_us46_word_is_no_place():
    """US-46: an everyday word that is a town as well (live: "Wald",
    "Stadt"). "Schreibweisen zusammenführen" leaves it on a photo taken
    elsewhere; where an earlier version had moved it into the places tree,
    "Falsche Orte korrigieren" takes the wrong place off and puts the word
    back."""
    print("\n-- US-46: ein Wort, das auch ein Ort ist, bleibt ein Wort --")
    import place_tags
    from immich_client import delete_tag, ensure_tag_path, list_tags, tag_assets, untag_assets
    word, home = f"E2Ewald{TS}", f"E2Eheim{TS}"
    wrong, right = f"03 Orte/Schweiz/{word}", f"03 Orte/Schweiz/{home}"
    async with RerunStage():
        try:
            set_id = await tg_set("us46", groups=True)
            _j1, pond = await _place_photo("us46a", home, [word, "Teich"], set_id)   # a wood near home
            _j2, town = await _place_photo("us46b", word, ["Brunnen"], set_id)       # taken in the town of that name
            check("US46-01 die Pipeline setzt Wort und Ort richtig",
                  {word, right} <= set(await get_immich_tags(pond)) and wrong in await get_immich_tags(town),
                  f"{await get_immich_tags(pond)}")
            flat = await ensure_tag_path(word)
            await tag_assets(flat["id"], [town])  # the photo of the town carries the name flat as well
            await asyncio.sleep(4)
            items = await _run_merge_places([word])
            a, b = set(await get_immich_tags(pond)), set(await get_immich_tags(town))
            check("US46-02 Zusammenführen: nur das Bild aus dem Ort verliert das flache Tag, das andere behält das Wort",
                  len(items) == 1 and items[0]["stay"] == 1 and {word, right} <= a and wrong not in a
                  and wrong in b and word not in b, f"{items} {sorted(a)} {sorted(b)}")
            # What version 3.11.8 made of it on live.
            node = await ensure_tag_path(wrong)
            await tag_assets(node["id"], [pond])
            await untag_assets(flat["id"], [pond])
            await asyncio.sleep(4)
            found = await place_tags.scan(restrict=lambda v: str(TS) in v)
            check("US46-03 Reparatur, Vorschau: ein Bild am falschen Ort, angehakt, eines ist wirklich dort",
                  [(r["node"], r["word"], r["reason"], r["photos"], r["here"], r["selected"]) for r in found["items"]]
                  == [(wrong, word, "word", 1, 1, True)], f"{found['items']}")
            out = await place_tags.repair(found, {r["id"] for r in found["items"]})
            await asyncio.sleep(4)
            a, b = set(await get_immich_tags(pond)), set(await get_immich_tags(town))
            check("US46-04 der falsche Ort ist weg, das Wort wieder da, der richtige Ort bleibt",
                  out["photos"] == 1 and not out["failed"] and wrong not in a and {word, right} <= a, f"{out} {sorted(a)}")
            check("US46-05 das Bild aus dem Ort bleibt, wie es ist", wrong in b and word not in b, f"{sorted(b)}")
            status = await refresh_from_sidecar(pond)
            a = set(await get_immich_tags(pond))
            check("US46-06 auch nach neuem Einlesen der Sidecar", status in (200, 204) and wrong not in a
                  and {word, right} <= a, f"{status} {sorted(a)}")
        finally:
            for t in await list_tags():
                if t["value"] in (wrong, right, word):
                    await delete_tag(t["id"])


# ══════════════════════════════════════════════════════════════
# US-47: hängender Job, dessen Datei MediaAssistant schon verschoben hat
# ══════════════════════════════════════════════════════════════
async def _hang_and_check(jid, owner, name, *, after=True, limit=120):
    """Run the job in a worker task; it hangs in `owner.name` — `after` the
    real call is done, or instead of it — as on a disk that takes no write.
    Then the watchdog looks at it. Returns the job as the watchdog left it."""
    import worker
    real, reached = getattr(owner, name), asyncio.Event()

    async def hanging(*args, **kwargs):
        if after:
            await real(*args, **kwargs)
        reached.set()
        await asyncio.sleep(3600)

    old_timeout = worker.STALE_TIMEOUT_S
    setattr(owner, name, hanging)
    task = asyncio.create_task(worker._run_job(jid, "us47", f"us47-{jid}"))
    try:
        await asyncio.wait({task, asyncio.ensure_future(reached.wait())}, timeout=limit,
                           return_when=asyncio.FIRST_COMPLETED)
        await asyncio.sleep(0.5)
        worker.STALE_TIMEOUT_S = 0.3
        await worker.recover_stale_jobs({task}, {jid: task})
    finally:
        worker.STALE_TIMEOUT_S = old_timeout
        setattr(owner, name, real)
        if not task.done():
            task.cancel()
            await asyncio.wait({task}, timeout=30)
    if not reached.is_set():
        raise AssertionError(f"Job #{jid} kam nicht bis {name}")
    return await get_job(jid)


async def test_us47_hung_after_own_move():
    """US-47: a busy NAS, single steps over 15 minutes. The watchdog looked
    only whether the file still lies at original_path and failed jobs whose
    file MediaAssistant itself had moved on: into Immich and the trash, or
    into the duplicate folder (live 2026-12-24, MA-2026-111051 / -111053 /
    -111323 / -111330). Now they go back to the queue and finish."""
    print("\n-- US-47: haengender Job, Datei schon von MediaAssistant verschoben --")
    import subprocess
    import fileops
    from config import config_manager
    from database import async_session
    from folder_path import folder_path_of
    from models import FileCopy, Job, ProcessingSet
    from pipeline import reset_job_for_retry, run_pipeline, step_ia08_sort, step_ia10_cleanup
    from sqlalchemy import select, update
    from test_support.invariants import check_no_file_lost
    folder = f"us47 Flug {TS}"
    os.makedirs(f"{INBOX}/{folder}", exist_ok=True)

    async def new(set_id, name, *, data=None, immich=True):
        path = f"{INBOX}/{folder}/__e2e_us47{name}_{TS}.jpg"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if data is None:
            noise_jpg(path)
            add_gps(path)
        else:
            with open(path, "wb") as f:
                f.write(data)
        CLEANUP_FILES.append(path)
        jid = await insert_job(os.path.basename(path), path, f"E2E-US47{name}-{TS}", status="queued",
                               use_immich=immich, set_id=set_id, source_inbox_path=INBOX, file_hash=sha256(path))
        return jid, path

    async def assets_of(jid):
        async with async_session() as s:
            found = (await s.execute(select(FileCopy.location).where(
                FileCopy.job_id == jid, FileCopy.kind == "immich"))).scalars().all()
        CLEANUP_ASSETS.extend(found)
        return found

    async def note(job):
        async with async_session() as s:
            rows = (await s.execute(select(FileCopy.kind, FileCopy.state).where(FileCopy.job_id == job.id))).all()
        return (f"{job.status} {job.current_step} retry={job.retry_count} target={job.target_path} "
                f"{(job.error_message or '')[:160]} {[tuple(r) for r in rows]}")

    frames_before = await config_manager.get("video.thumbnail_enabled", False)
    async with RerunStage():
        try:
            await config_manager.set("video.thumbnail_enabled", True)
            set_id = await e2e_set("us47", target_mode="immich", write_mode="sidecar")
            direct_id = await e2e_set("us47d", target_mode="immich", write_mode="direct")
            lib_id = await e2e_set("us47l", target_mode="library", write_mode="sidecar")
            async with async_session() as s:
                await s.execute(update(ProcessingSet).where(ProcessingSet.id == set_id).values(folder_albums=True))
                await s.commit()
            with FakeGeo("Bern"), replaced_step("IA-05", ai_stand_in()):
                # 1. IA-08: uploaded, the source in the trash, the commit missing (-111051)
                a, path = await new(set_id, "a")
                mid = await _hang_and_check(a, step_ia08_sort, "_remove_source")
                check("US47-01 haengt nach dem Hochladen in IA-08: Job zurueck in die Warteschlange, kein Fehler",
                      not os.path.exists(path) and mid.status == "queued" and mid.retry_count == 1, await note(mid))
                await run_pipeline(a)
                job, found = await get_job(a), await assets_of(a)
                check("US47-02 er laeuft durch: ein Bild in Immich, Job kennt es, Tags und Album da",
                      job.status == "done" and found == [job.immich_asset_id]
                      and "Bern" in await get_immich_tags(job.immich_asset_id)
                      and folder in await get_immich_albums(job.immich_asset_id), f"{await note(job)} {found}")

                # 2. IA-10: only the clean-up is left (-111323, -111330)
                b, path = await new(set_id, "b")
                mid = await _hang_and_check(b, step_ia10_cleanup, "_cleanup_sidecar", after=False)
                uploaded = mid.immich_asset_id
                check("US47-03 haengt in IA-10: zurueck in die Warteschlange, kein Fehler",
                      not os.path.exists(path) and uploaded and mid.status == "queued", await note(mid))
                await run_pipeline(b)
                job, found = await get_job(b), await assets_of(b)
                check("US47-04 nur das Aufraeumen laeuft nach: fertig, dasselbe Bild, IA-08 lief einmal",
                      job.status == "done" and found == [uploaded] and job.immich_asset_id == uploaded
                      and len([r for r in await runs_of(b) if r.module == "IA-08"]) == 1, await note(job))

                # 3. IA-02: moved into the duplicate folder, the commit missing (-111053)
                o, path = await new(set_id, "o")
                with open(path, "rb") as f:
                    data = f.read()
                await run_pipeline(o)
                await assets_of(o)
                c, path = await new(set_id, "c", data=data)
                mid = await _hang_and_check(c, fileops, "move")
                check("US47-05 haengt in IA-02 nach dem Verschieben: zurueck in die Warteschlange, kein Fehler",
                      not os.path.exists(path) and mid.status == "queued", await note(mid))
                await run_pipeline(c)
                job = await get_job(c)
                ia02 = (job.step_result or {}).get("IA-02") or {}
                check("US47-06 er ist ein Duplikat des Originals, die Datei liegt einmal und unter ihrem Namen im "
                      "Duplikat-Ordner, der Ordner bleibt bekannt",
                      job.status == "duplicate" and ia02.get("match_type") == "exact"
                      and ia02.get("original_debug_key") == f"E2E-US47o-{TS}"
                      and os.path.isfile(job.target_path or "") and job.original_path == job.target_path
                      and os.path.basename(job.target_path) == os.path.basename(path)
                      and [n for n in os.listdir(os.path.dirname(job.target_path)) if "us47c" in n and
                           not n.endswith(".log")] == [os.path.basename(path)]
                      and await folder_path_of(job) == folder, f"{await note(job)} {ia02}")

                # 4. A video found through its frames: the same move after IA-04
                still, videos = f"{E2E_ROOT}/us47_still.jpg", []
                make_unique_jpg(still)
                for name, seconds, quality in (("v", 4, "18"), ("w", 3, "30")):
                    os.makedirs(f"{INBOX}/{folder}", exist_ok=True)
                    path = f"{INBOX}/{folder}/__e2e_us47{name}_{TS}.MOV"
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "10", "-t",
                                    str(seconds), "-i", still, "-c:v", "libx264", "-crf", quality, "-pix_fmt",
                                    "yuv420p", "-g", "5", path], check=True, capture_output=True, timeout=60)
                    CLEANUP_FILES.append(path)
                    videos.append(await insert_job(
                        os.path.basename(path), path, f"E2E-US47{name}-{TS}", status="queued", use_immich=True,
                        set_id=set_id, source_inbox_path=INBOX, file_hash=sha256(path)))
                    if name == "v":
                        await run_pipeline(videos[0])
                        await assets_of(videos[0])
                mid = await _hang_and_check(videos[1], fileops, "move")
                async with async_session() as s:  # between two modules: only a restart puts it back
                    await s.execute(update(Job).where(Job.id == videos[1]).values(status="queued"))
                    await s.commit()
                await run_pipeline(videos[1])
                job = await get_job(videos[1])
                await assets_of(videos[1])
                check("US47-07 Video, ueber seine Bilder als Duplikat erkannt, Neustart nach dem Verschieben: am Ende Duplikat",
                      mid.status == "processing" and job.status == "duplicate" and os.path.isfile(job.target_path or "")
                      and not job.immich_asset_id, f"{await note(mid)} / {await note(job)}")

                # 5. Library: filed, the commit missing
                e, path = await new(lib_id, "e", immich=False)
                mid = await _hang_and_check(e, step_ia08_sort, "_prune_inbox_dirs")
                await run_pipeline(e)
                job = await get_job(e)
                check("US47-08 lokale Ablage: zurueck in die Warteschlange, dann fertig, Datei in der Ablage",
                      mid.status == "queued" and job.status == "done" and os.path.isfile(job.target_path or ""),
                      f"{await note(mid)} / {await note(job)}")

                # 6. Direct mode, the file unchanged: nothing uploaded in this run, the work copy removed
                async def ia07_skips(job, session):
                    return {"status": "skipped", "reason": "US-47", "keywords_written": ["Bern"]}
                with replaced_step("IA-07", ia07_skips):
                    d, path = await new(direct_id, "d")
                    await run_pipeline(d)
                    before = (await assets_of(d))[:]
                    prepared = await reset_job_for_retry(d)
                    mid = await _hang_and_check(d, step_ia08_sort, "_remove_source")
                    await run_pipeline(d)
                job, found = await get_job(d), await assets_of(d)
                check("US47-09 Retry im direkten Modus ohne geaenderte Datei: laeuft durch, dasselbe Bild",
                      prepared and mid.status == "queued" and job.status == "done" and found == before
                      and job.immich_asset_id == before[0], f"{await note(mid)} / {await note(job)}")

                # 7. The file is really gone: nobody but MediaAssistant's ledger may say otherwise
                g, path = await new(set_id, "g")

                class Holder:
                    @staticmethod
                    async def step(job, session):
                        os.remove(path)

                async def ia06(job, session):
                    return await Holder.step(job, session)
                with replaced_step("IA-06", ia06):
                    mid = await _hang_and_check(g, Holder, "step")
                check("US47-10 Datei wirklich weg (nicht von MediaAssistant): Fehler wie bisher",
                      mid.status == "error" and "Quelldatei nicht mehr vorhanden" in (mid.error_message or ""),
                      await note(mid))
            res = await check_no_file_lost([a, b, o, c, *videos, e, d])
            check("US47-11 keine Datei verloren", res.ok, res.summary())
        finally:
            await config_manager.set("video.thumbnail_enabled", frames_before)


# ══════════════════════════════════════════════════════════════
# US-48: gleiche Dateien gleichzeitig verarbeitet
# ══════════════════════════════════════════════════════════════
class SlowDuplicateMove:
    """A busy disk and a large database: the move into the duplicate folder
    takes until another of these jobs has looked at its own candidate, and a
    second more; with `similar` the search for similar pictures starts when
    two jobs have stored their picture hash. So the jobs decide at the same
    time in every run, not only now and then."""

    def __init__(self, ids, *, similar=False):
        self.ids, self.looked, self.met = set(ids), set(), asyncio.Event()
        self.similar, self.hashed, self.both = similar, 0, asyncio.Event()

    def __enter__(self):
        import fileops
        from config import config_manager
        from pipeline import step_ia02_duplicates as ia02
        self.saved = [(fileops, "move", fileops.move), (ia02, "_file_exists", ia02._file_exists),
                      (config_manager, "get", config_manager.get)]
        real_move, real_exists, real_get = (real for _owner, _name, real in self.saved)

        async def file_exists(candidate):
            found = await real_exists(candidate)
            if candidate.id in self.ids:
                self.looked.add(candidate.id)
                if len(self.looked) > 1:
                    self.met.set()
            return found

        async def move(*args, **kwargs):
            if kwargs.get("actor") == "IA-02":
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.met.wait(), 30)
                await asyncio.sleep(1)
            return await real_move(*args, **kwargs)

        async def get(key, *args, **kwargs):
            if self.similar and key == "duplikat.phash_threshold":  # read right after the hash is stored
                self.hashed += 1
                if self.hashed > 1:
                    self.both.set()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.both.wait(), 30)
            return await real_get(key, *args, **kwargs)
        fileops.move, ia02._file_exists, config_manager.get = move, file_exists, get
        return self

    def __exit__(self, *exc):
        for owner, name, real in self.saved:
            setattr(owner, name, real)


async def test_us48_same_file_at_once():
    """US-48: byte-identical or similar files processed at the same moment.
    IA-02 takes a job in `processing` as the original; while its file was on
    the way into the duplicate folder, the other job took this one as its
    original. Both ended as duplicates of each other, none was filed (live
    2026-12-08 … 2027-01-01, six pairs, e.g. MA-2026-125015 / -125016)."""
    print("\n-- US-48: gleiche Dateien gleichzeitig -> genau eine wird abgelegt --")
    import subprocess
    import worker
    from PIL import Image
    from config import config_manager
    from test_support.invariants import check_no_file_lost

    async def at_once(tag, set_id, paths, *, immich=False, similar=False):
        """Run one job per file at the same time; the jobs as they ended."""
        ids = []
        for n, path in enumerate(paths, 1):
            CLEANUP_FILES.append(path)
            ids.append(await insert_job(os.path.basename(path), path, f"E2E-US48{tag}{n}-{TS}", status="queued",
                                        use_immich=immich, set_id=set_id, source_inbox_path=INBOX,
                                        file_hash=sha256(path)))
        with SlowDuplicateMove(ids, similar=similar) as slow:
            await asyncio.gather(*(worker._run_job(jid, "us48", f"us48-{jid}") for jid in ids))
        jobs = [await get_job(jid) for jid in ids]
        CLEANUP_ASSETS.extend(j.immich_asset_id for j in jobs if j.immich_asset_id)
        return jobs, slow.met.is_set()

    def original_of(job):
        return ((job.step_result or {}).get("IA-02") or {}).get("original_debug_key")

    def leads_to(job, jobs):
        """Follow "duplicate of" to the job that is none (None: a circle)."""
        by_key, seen = {j.debug_key: j for j in jobs}, set()
        while job is not None and job.status == "duplicate" and job.debug_key not in seen:
            seen.add(job.debug_key)
            job = by_key.get(original_of(job))
        return job if job is not None and job.status != "duplicate" else None

    def verdict(jobs):
        filed = [j for j in jobs if j.status in ("done", "review")]  # review: no sorting rule matched
        ok = (len(filed) == 1 and all(j.status == "duplicate" and leads_to(j, jobs) is filed[0]
                                      and os.path.isfile(j.target_path or "") for j in jobs if j is not filed[0]))
        return ok, " | ".join(f"{j.debug_key} {j.status} von {original_of(j)}" for j in jobs)

    frames_before = await config_manager.get("video.thumbnail_enabled", False)
    async with RerunStage():
        try:
            await config_manager.set("video.thumbnail_enabled", True)
            set_id = await e2e_set("us48", target_mode="immich", write_mode="sidecar")
            lib_id = await e2e_set("us48l", target_mode="library", write_mode="sidecar")
            with replaced_step("IA-05", ai_stand_in()):
                # 1. Three byte-identical files from three folders
                same = []
                for sub in ("Reise", "Diashow", "Sicherung"):
                    os.makedirs(f"{INBOX}/us48 {sub}", exist_ok=True)
                    same.append(f"{INBOX}/us48 {sub}/__e2e_us48_{TS}.jpg")
                noise_jpg(same[0])
                for path in same[1:]:
                    shutil.copy2(same[0], path)
                exact, met = await at_once("a", set_id, same, immich=True)
                ok, text = verdict(exact)
                check("US48-01 drei gleiche Dateien gleichzeitig: genau eine abgelegt, die anderen ihre Duplikate",
                      met and ok, f"gleichzeitig={met} {text}")
                filed = next((j for j in exact if j.status in ("done", "review")), None)
                check("US48-02 die abgelegte liegt in Immich",
                      filed is not None and bool(filed.immich_asset_id) and await asset_exists(filed.immich_asset_id))
                group = {j.debug_key for j in exact}
                from routers.duplicates import _build_group_index
                groups, _ = await _build_group_index()
                shown = [g for g in groups if group & set(g["member_keys"])]
                check("US48-03 die Duplikat-Seite zeigt eine Gruppe mit allen drei, die abgelegte als Original",
                      len(shown) == 1 and set(shown[0]["member_keys"]) == group
                      and filed is not None and shown[0]["original_key"] == filed.debug_key,
                      f"{[(g['original_key'], g['member_keys']) for g in shown]}")

                # 2. The same picture, compressed differently (five of the six pairs on live)
                first, second = f"{INBOX}/us48_gross_{TS}.jpg", f"{INBOX}/us48_klein_{TS}.jpg"
                make_unique_jpg(first)
                Image.open(first).save(second, "JPEG", quality=60)
                similar, met = await at_once("b", lib_id, [first, second], similar=True)
                ok, text = verdict(similar)
                check("US48-04 zwei ähnliche Bilder gleichzeitig: genau eines abgelegt, das andere sein Duplikat",
                      met and ok, f"gleichzeitig={met} {text}")

                # 3. Two videos, compared through their frames after IA-04
                still, clips = f"{E2E_ROOT}/us48_still.jpg", []
                make_unique_jpg(still)
                for name, seconds, quality in (("lang", 4, "18"), ("kurz", 3, "30")):
                    clips.append(f"{INBOX}/us48_{name}_{TS}.MOV")
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "10", "-t",
                                    str(seconds), "-i", still, "-c:v", "libx264", "-crf", quality, "-pix_fmt",
                                    "yuv420p", "-g", "5", clips[-1]], check=True, capture_output=True, timeout=60)
                videos, met = await at_once("c", lib_id, clips, similar=True)
                ok, text = verdict(videos)
                check("US48-05 zwei ähnliche Videos gleichzeitig: genau eines abgelegt, das andere sein Duplikat",
                      met and ok, f"gleichzeitig={met} {text}")

                # 4. Nothing of the decision stays behind: a later copy finds the filed one
                late = f"{INBOX}/us48 spaeter_{TS}.jpg"
                shutil.copy2(filed.target_path if filed and os.path.isfile(filed.target_path or "") else
                             next(j.target_path for j in exact if j.status == "duplicate"), late)
                CLEANUP_FILES.append(late)
                jid = await insert_job(os.path.basename(late), late, f"E2E-US48d-{TS}", status="queued",
                                       use_immich=True, set_id=set_id, source_inbox_path=INBOX, file_hash=sha256(late))
                await worker._run_job(jid, "us48", f"us48-{jid}")
                job = await get_job(jid)
                check("US48-06 eine später eingelesene Kopie ist ein Duplikat der abgelegten",
                      job.status == "duplicate" and filed is not None and original_of(job) == filed.debug_key,
                      f"{job.status} von {original_of(job)}")
            res = await check_no_file_lost([j.id for j in (*exact, *similar, *videos, job)])
            check("US48-07 keine Datei verloren", res.ok, res.summary())
        finally:
            await config_manager.set("video.thumbnail_enabled", frames_before)


async def test_us34_orphan_found_again():
    """US-34: a job the orphan scan marked by mistake comes back (live
    2026-11-02: ~800 regular Immich uploads had lost their target_path and
    were taken for "no path"). The next scan finds the asset by the job's
    asset id and gives the job its status and target back."""
    print("\n-- US-34: Verwaiste aufräumen holt einen zu Unrecht verwaisten Job zurück --")
    import sqlalchemy
    from database import async_session
    from models import Job
    from routers import api
    path = f"{INBOX}/__e2e_us34_{TS}.jpg"
    make_unique_jpg(path)
    CLEANUP_FILES.append(path)
    found = await saved_pause()
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    try:
        job_id = await create_and_run_job(os.path.basename(path), path, use_immich=True)
        await wait_done([job_id], timeout=300)
        job = await get_job(job_id)
        asset = job.immich_asset_id
        if asset:
            CLEANUP_ASSETS.append(asset)
        check("US34-01 Foto in Immich, Job fertig", job.status == "done" and asset, f"{job.status} {asset}")
        # The state found on live: target lost, orphaned with the automatic note.
        async with async_session() as s:
            await s.execute(sqlalchemy.update(Job).where(Job.id == job_id).values(
                status="orphan", target_path=None,
                error_message="Auto-orphaned from done (no path) at 2026-11-02T08:08:03"))
            await s.commit()
        api._cleanup_reset("orphans")
        await api._scan_orphans_in_background(True, only=[job_id])
        res = api._cleanup_progress.get("result") or {}
        job = await get_job(job_id)
        check("US34-02 der nächste Lauf holt ihn zurück: fertig, Ziel nachgetragen, Hinweis weg",
              job.status == "done" and job.target_path == f"immich:{asset}" and not job.error_message,
              f"{job.status} {job.target_path} {job.error_message}")
        check("US34-03 das Ergebnis nennt ihn", res.get("restored") == 1
              and res.get("restored_keys") == [job.debug_key] and not res.get("orphaned"), f"{res}")
    finally:
        await restore_pause(found)


async def test_us35_damaged_tags():
    """US-35: damaged tags nobody could repair, in "Schreibweisen
    zusammenführen": one the user spells right by hand, one whose pictures
    are tagged anew — their job runs IA-05 again (rerun, Immich API mode)
    and the damaged tag leaves the pictures with a job; a picture without
    one keeps it."""
    print("\n-- US-35: kaputte Tags ohne Lösung: von Hand berichtigen, neu taggen --")
    from immich_client import delete_tag, ensure_tag_path, list_tag_assets, list_tags, tag_assets
    from routers import api, tools
    retag_name, fix_name, fixed = f"Xq?zv{TS}", f"Wr?ng{TS}", f"Wrang{TS}"
    path, loose = f"{INBOX}/__e2e_us35_{TS}.jpg", f"/app/data/__e2e_us35_loose_{TS}.jpg"
    make_unique_jpg(path)
    make_unique_jpg(loose)
    CLEANUP_FILES.extend([path, loose])
    found = await saved_pause()
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    try:
        job_id = await create_and_run_job(os.path.basename(path), path, use_immich=True)
        await wait_done([job_id], timeout=300)
        job = await get_job(job_id)
        asset = job.immich_asset_id
        if asset:
            CLEANUP_ASSETS.append(asset)
        other = await phone_upload(loose, "us35")
        t_retag, t_fix = await ensure_tag_path(retag_name), await ensure_tag_path(fix_name)
        await tag_assets(t_retag["id"], [asset, other])
        await tag_assets(t_fix["id"], [asset])
        await asyncio.sleep(4)  # Immich's index lags behind a tag write
        ia05_before = len([r for r in await runs_of(job_id) if r.module == "IA-05"])

        api._cleanup_reset("tag_merge")
        await tools._scan_merge(False, True, False, False)  # Immich only, no AI: nothing repairs them
        res = api._cleanup_progress.get("result") or {}
        check("US35-01 beide kaputten Tags ohne Lösung, je mit ihren Bildern",
              {retag_name, fix_name} <= set(res.get("orphans") or [])
              and (res.get("members") or {}).get(retag_name, {}).get("assets") == 2, f"{res.get('orphans')}")

        api._cleanup_reset("tag_merge")
        await tools._merge_apply(set(), {fix_name: fixed}, [retag_name])
        out = api._cleanup_progress.get("result") or {}
        rt = out.get("retag") or {}
        check("US35-02 neu taggen: ein Job eingereiht, das Bild ohne Job behält das Tag",
              rt.get("jobs") == 1 and rt.get("kept") == 1 and rt.get("rerun_id"), f"{rt} {out.get('error')}")
        await asyncio.sleep(4)
        tags = {t["value"]: t for t in await list_tags()}
        check("US35-03 von Hand berichtigt: das Bild trägt die richtige Schreibweise, die kaputte ist weg",
              fix_name not in tags and fixed in tags and asset in await list_tag_assets(tags[fixed]["id"]),
              f"{[v for v in tags if str(TS) in v]}")
        check("US35-04 das kaputte Tag nur noch am Bild ohne Job",
              retag_name in tags and await list_tag_assets(tags[retag_name]["id"]) == [other], "")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline and await rerun_state(rt.get("rerun_id")) not in ("done", "cancelled"):
            await asyncio.sleep(2)
        job = await get_job(job_id)
        ia05_after = len([r for r in await runs_of(job_id) if r.module == "IA-05"])
        check("US35-05 der Job lief neu: IA-05 noch einmal, fertig, das kaputte Tag kommt nicht zurück",
              job.status == "done" and ia05_after > ia05_before
              and asset not in await list_tag_assets(tags[retag_name]["id"]),
              f"status={job.status} IA-05 {ia05_before}->{ia05_after}")
    finally:
        tags = {t["value"]: t for t in await list_tags()}
        for name in (retag_name, fix_name, fixed):
            if name in tags:
                await delete_tag(tags[name]["id"])
        await restore_pause(found)


async def ma_form(path, fields):
    """A form post as the page sends it: (status, the notice) — of the
    redirect when nothing was started, else of the action it started in the
    background once that is done (user_actions)."""
    from test_support.actions import post_form
    return await post_form(path, fields, base=MA_URL)


async def test_us36_delete_group():
    """US-36: "Alle löschen" in the duplicate review — none of the files of a
    group is wanted. Only the files the page showed; every copy goes to a
    trash (Immich's, the set's), nothing is deleted for good."""
    print("\n-- US-36: Duplikat-Gruppe ganz löschen --")
    import fileops
    from immich_client import get_asset_state
    paths = [f"{INBOX}/__e2e_us36{c}_{TS}.jpg" for c in "abc"]
    make_unique_jpg(paths[0])
    for p in paths[1:]:
        shutil.copy2(paths[0], p)
    CLEANUP_FILES.extend(paths)
    first = await get_job(await create_and_run_job(os.path.basename(paths[0]), paths[0], use_immich=True))
    asset = first.immich_asset_id
    if asset:
        CLEANUP_ASSETS.append(asset)
    second = await get_job(await create_and_run_job(os.path.basename(paths[1]), paths[1], use_immich=True))
    check("US36-01 Vorbereitung: Original in Immich, Kopie als Duplikat",
          first.status == "done" and asset and second.status == "duplicate",
          f"{first.status} {asset} / {second.status}")
    shown = [first.debug_key, second.debug_key]
    third = await get_job(await create_and_run_job(os.path.basename(paths[2]), paths[2], use_immich=True))

    status, notice = await ma_form("/api/duplicates/delete-group", {"group_key": first.debug_key, "keys": shown})
    now = [await get_job(j.id) for j in (first, second, third)]
    check("US36-02 Gruppe hat inzwischen eine Datei mehr: abgelehnt, nichts gelöscht",
          status == 303 and notice.get("msg") == "delete_group_changed"
          and [j.status for j in now] == ["done", "duplicate", "duplicate"]
          and await get_asset_state(asset) == "present", f"{status} {notice} {[j.status for j in now]}")

    shown.append(third.debug_key)
    status, notice = await ma_form("/api/duplicates/delete-group", {"group_key": first.debug_key, "keys": shown})
    now = [await get_job(j.id) for j in (first, second, third)]
    check("US36-03 alle drei gelöscht, Meldung nennt die Anzahl",
          notice.get("msg") == "delete_group_done" and notice.get("n") == "3"
          and all(j.status == "deleted" for j in now), f"{status} {notice} {[j.status for j in now]}")
    check("US36-04 das Bild liegt im Papierkorb von Immich, nicht endgültig gelöscht",
          await get_asset_state(asset) == "trashed", await get_asset_state(asset))
    held = []
    for j in (second, third):
        held += [(c.kind, c.state) for c in await fileops.copies(j.id, states=("present", "trashed"))
                 if c.kind != "immich"]
    check("US36-05 die Dateien der Duplikate liegen im Papierkorb des Sets, keine mehr in der Ablage",
          held and all(s == "trashed" for _k, s in held), f"{held}")
    check("US36-06 die Gruppe ist nicht mehr auf der Seite",
          first.debug_key not in await _duplicate_page_keys())


async def _duplicate_page_keys():
    from routers.duplicates import _build_group_index
    groups, _ = await _build_group_index()
    return {k for g in groups for k in g["member_keys"]}


# ══════════════════════════════════════════════════════════════
# US-37: Datenbank ausgelastet
# ══════════════════════════════════════════════════════════════
class DbLock:
    """SQLite's write lock, held from a connection of its own for `seconds`:
    a disk so busy that no other write gets through."""

    def __init__(self, seconds):
        import threading
        self.seconds, self.held, self.thread = seconds, threading.Event(), None

    def _hold(self):
        import sqlite3
        con = sqlite3.connect(os.environ["DATABASE_PATH"], timeout=60)
        try:
            con.execute("BEGIN IMMEDIATE")
            self.held.set()
            time.sleep(self.seconds)
            con.rollback()
        finally:
            con.close()

    async def take(self):
        import threading
        self.thread = threading.Thread(target=self._hold, daemon=True)
        self.thread.start()
        if not await asyncio.to_thread(self.held.wait, 60):
            raise RuntimeError("write lock not taken")

    async def released(self):
        if self.thread is not None:
            await asyncio.to_thread(self.thread.join, 120)


class ShortBusyTimeout:
    """This process's connections give up on a locked database after
    `seconds` instead of the app's ten minutes: the same error live got when
    a stalled disk held the lock longer than that."""

    def __init__(self, seconds):
        self.ms = int(seconds * 1000)

    def _set(self, dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute(f"PRAGMA busy_timeout={self.ms}")
        cur.close()

    async def __aenter__(self):
        import sqlalchemy
        from database import engine
        sqlalchemy.event.listen(engine.sync_engine, "connect", self._set)
        await engine.dispose()
        return self

    async def __aexit__(self, *exc):
        import sqlalchemy
        from database import engine
        sqlalchemy.event.remove(engine.sync_engine, "connect", self._set)
        await engine.dispose()


async def _log_messages(key, since):
    from database import async_session
    from models import SystemLog
    from sqlalchemy import select
    async with async_session() as s:
        return (await s.execute(select(SystemLog.message).where(
            SystemLog.message.like(f"%{key}%"), SystemLog.created_at >= since))).scalars().all()


async def test_us37_database_busy():
    """US-37: the database takes no write in time (live 2026-12-05: a large
    copy onto the same disks, writes waited longer than SQLite's ten minutes,
    23 jobs ended in error). Infrastructure is never a job's fault: the job
    waits in the queue, the pipeline pauses, nothing goes to error/, and it
    goes on once the database writes again."""
    print("\n-- US-37: Datenbank ausgelastet -> Job wartet, kein Fehler --")
    from datetime import datetime
    import pipeline
    import services
    import worker
    from config import config_manager
    from database import async_session
    from models import Job
    from sqlalchemy import update
    from test_support.invariants import check_no_file_lost
    started = datetime.now()
    async with RerunStage():
        set_id = await e2e_set("us37", target_mode="library", write_mode="direct")

        # A: the lock comes while IA-08 files the picture.
        path = noise_jpg(f"{INBOX}/__e2e_us37a_{TS}.jpg")
        CLEANUP_FILES.append(path)
        key = f"E2E-US37A-{TS}"
        job_id = await queued_job(set_id, path, key)
        real_ia08 = dict(pipeline.MAIN_STEPS)["IA-08"]
        lock = DbLock(3)

        async def ia08_on_locked_db(job, session):
            await lock.take()
            return await real_ia08(job, session)
        async with ShortBusyTimeout(2):
            with replaced_step("IA-05", ai_stand_in()), replaced_step("IA-08", ia08_on_locked_db):
                await worker._run_job(job_id, os.path.basename(path), key)
            await lock.released()
        job = await get_job(job_id)
        check("US37-01 Datenbank gesperrt bei IA-08: Job wartet in der Warteschlange, kein Fehler",
              job.status == "queued" and not job.error_message, f"{job.status} {(job.error_message or '')[:300]}")
        check("US37-02 Datei noch im Eingang, nichts in error/",
              job.original_path == path and os.path.isfile(path) and not os.path.exists(f"{E2E_ROOT}/lib_us37/error"),
              f"{job.original_path}")
        ia08 = [r for r in await runs_of(job_id) if r.module == "IA-08"]
        check("US37-03 der Lauf von IA-08 ist unvollendet geschlossen",
              bool(ia08) and all(r.status == "superseded" for r in ia08), f"{[(r.status, r.error) for r in ia08]}")
        messages = await _log_messages(key, started)
        check("US37-04 Log: der Job wartet wegen der Datenbank",
              any("wartet" in m and services.DATABASE in m for m in messages), f"{messages}")
        check("US37-05 von Hand pausiert bleibt von Hand pausiert",
              await config_manager.get("pipeline.paused") is True
              and not await config_manager.get("pipeline.auto_paused_reason", ""))
        with replaced_step("IA-05", ai_stand_in()):
            await worker._run_job(job_id, os.path.basename(path), key)
        job = await get_job(job_id)
        CLEANUP_FILES.append(job.target_path or "")
        check("US37-06 Datenbank wieder frei: Job fertig, Datei in der Ablage, Eingang leer",
              job.status in ("done", "review") and not job.error_message and os.path.isfile(job.target_path or "")
              and job.target_path.startswith(f"{E2E_ROOT}/lib_us37/") and not os.path.exists(path),
              f"{job.status} {job.target_path} {job.error_message}")
        res = await check_no_file_lost([job_id])
        check("US37-07 Invariante: keine Datei verloren", res.ok, res.summary())

        # B: a write on the locked database fails outside any module (live:
        # "Pipeline-Crash — Status auf error gesetzt").
        path_b = noise_jpg(f"{INBOX}/__e2e_us37b_{TS}.jpg")
        CLEANUP_FILES.append(path_b)
        key_b = f"E2E-US37B-{TS}"
        job_b = await queued_job(set_id, path_b, key_b)
        lock_b = DbLock(3)

        async def pipeline_on_locked_db(jid):
            async with async_session() as s:
                await s.execute(update(Job).where(Job.id == jid, Job.status == "queued").values(status="processing"))
                await s.commit()
            await lock_b.take()
            async with async_session() as s:
                await s.execute(update(Job).where(Job.id == jid).values(current_step="IA-01"))
                await s.commit()
        worker.run_pipeline = pipeline_on_locked_db
        try:
            async with ShortBusyTimeout(2):
                await worker._run_job(job_b, os.path.basename(path_b), key_b)
                await lock_b.released()
        finally:
            worker.run_pipeline = pipeline.run_pipeline
        job = await get_job(job_b)
        check("US37-08 Absturz auf gesperrter Datenbank ausserhalb eines Moduls: Job wartet, kein Fehler",
              job.status == "queued" and not job.error_message, f"{job.status} {(job.error_message or '')[:300]}")
        with replaced_step("IA-05", ai_stand_in()):
            await worker._run_job(job_b, os.path.basename(path_b), key_b)
        job = await get_job(job_b)
        CLEANUP_FILES.append(job.target_path or "")
        check("US37-09 danach läuft er durch", job.status in ("done", "review") and os.path.isfile(job.target_path or ""),
              f"{job.status} {job.error_message}")

        # E: the lock comes after IA-08 began to file the picture: its
        # operation is in the ledger as open and stays so (live 2026-12-13,
        # MA-2026-93489: the job waited as it should, but every later run
        # and every retry met "bereits eine Operation offen" until the app
        # was restarted).
        import fileops
        from models import FileOp
        from sqlalchemy import select
        path_e = noise_jpg(f"{INBOX}/__e2e_us37e_{TS}.jpg")
        CLEANUP_FILES.append(path_e)
        key_e = f"E2E-US37E-{TS}"
        job_e = await queued_job(set_id, path_e, key_e)
        lock_e = DbLock(4)
        state = {"armed": False, "taken": False}
        real_crashpoint = fileops._crashpoint

        def lock_after_intent(name):
            if state["armed"] and not state["taken"] and name == "intent":
                import threading
                state["taken"] = True
                lock_e.thread = threading.Thread(target=lock_e._hold, daemon=True)
                lock_e.thread.start()
                lock_e.held.wait(60)
            real_crashpoint(name)

        async def ia08_locked_mid_operation(job, session):
            state["armed"] = True
            try:
                return await real_ia08(job, session)
            finally:
                state["armed"] = False

        async def open_ops():
            async with async_session() as s:
                return [(o.op, o.state) for o in (await s.execute(select(FileOp).where(
                    FileOp.job_id == job_e, FileOp.state == "intent"))).scalars().all()]
        fileops._crashpoint = lock_after_intent
        try:
            async with ShortBusyTimeout(2):
                with replaced_step("IA-05", ai_stand_in()), replaced_step("IA-08", ia08_locked_mid_operation):
                    await worker._run_job(job_e, os.path.basename(path_e), key_e)
                await lock_e.released()
        finally:
            fileops._crashpoint = real_crashpoint
        job = await get_job(job_e)
        left = await open_ops()
        check("US37-12 Datenbank gesperrt mitten im Ablegen: Job wartet, kein Fehler, die Operation steht offen",
              state["taken"] and job.status == "queued" and not job.error_message and len(left) == 1,
              f"{job.status} {(job.error_message or '')[:200]} offen={left}")
        with replaced_step("IA-05", ai_stand_in()):
            await worker._run_job(job_e, os.path.basename(path_e), key_e)
        job = await get_job(job_e)
        CLEANUP_FILES.append(job.target_path or "")
        check("US37-13 danach läuft er durch: die offene Operation wird vor dem Lauf abgeglichen",
              job.status in ("done", "review") and not job.error_message and os.path.isfile(job.target_path or "")
              and not await open_ops(), f"{job.status} {(job.error_message or '')[:200]} offen={await open_ops()}")
        check("US37-14 Datei genau einmal in der Ablage, Eingang leer",
              not os.path.exists(path_e) and len([f for _d, _s, fs in os.walk(f"{E2E_ROOT}/lib_us37")
                                                  for f in fs if f.startswith(f"__e2e_us37e_{TS}")
                                                  and not f.endswith(".xmp")]) == 1,
              f"{[os.path.join(d, f) for d, _s, fs in os.walk(f'{E2E_ROOT}/lib_us37') for f in fs if 'us37e' in f]}")
        res = await check_no_file_lost([job_e])
        check("US37-15 Invariante: keine Datei verloren", res.ok, res.summary())

        # C: the check the health watcher asks.
        lock_c = DbLock(8)
        await lock_c.take()
        ok_locked, detail_locked = await services.check(services.DATABASE)
        await lock_c.released()
        ok_free, detail_free = await services.check(services.DATABASE)
        check("US37-10 Prüfung: gesperrt → nicht bereit, frei → bereit", not ok_locked and ok_free,
              f"{detail_locked} / {detail_free}")

        # D: an auto-pause for the database; the app's health watcher lifts it.
        await config_manager.set("pipeline.paused", False)
        await services.pause(services.DATABASE, detail_locked, where=key, error="US-37")
        reason = await config_manager.get("pipeline.auto_paused_reason", "")
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and await config_manager.get("pipeline.auto_paused_reason", ""):
            await asyncio.sleep(2)
        check("US37-11 Auto-Pause wegen der Datenbank, der Health-Watcher setzt fort",
              reason == services.DATABASE and not await config_manager.get("pipeline.auto_paused_reason", "")
              and await config_manager.get("pipeline.paused") is False, f"{reason}")


# ══════════════════════════════════════════════════════════════
# US-38: Datei eines Fehler-Jobs neu eingelesen
# ══════════════════════════════════════════════════════════════
async def test_us38_reread_file_of_error_job():
    """US-38: a job crashed (status error), its file stayed in the inbox; the
    scanner read it in again as a new job, and a byte-identical copy came
    from another folder (live 2026-12-05/07, CIMG7177.JPG: MA-2026-72281,
    -77146, -76543). Neither new job may become a duplicate of the error
    job: the file at its old path is the new job's now. The copy goes
    through, the re-read file is a duplicate of the copy, nothing is lost."""
    print("\n-- US-38: Datei eines Fehler-Jobs neu eingelesen -> kein Duplikat des Fehler-Jobs --")
    import worker
    from database import async_session
    from inputs.common import create_job_safe
    from models import Job
    from sqlalchemy import update
    from test_support.invariants import check_no_file_lost
    async with RerunStage():
        set_id = await e2e_set("us38", target_mode="library", write_mode="direct")
        for sub in ("Reise", "Diashow"):
            os.makedirs(f"{INBOX}/us38/{sub}", exist_ok=True)
        path = noise_jpg(f"{INBOX}/us38/Reise/__e2e_us38_{TS}.jpg")
        copy = f"{INBOX}/us38/Diashow/__e2e_us38_{TS}.jpg"
        shutil.copy2(path, copy)
        CLEANUP_FILES.extend([path, copy])
        digest = sha256(path)

        async def new_job(p):
            job = await create_job_safe(filename=os.path.basename(p), original_path=p, source_label="E2E-Test",
                                        source_inbox_path=INBOX, set_id=set_id, file_hash=digest)
            CLEANUP_JOBS.append(job.id)
            return job
        crashed = await new_job(path)
        # The crash before 3.8.4: status error, the file left in the inbox.
        async with async_session() as s:
            await s.execute(update(Job).where(Job.id == crashed.id).values(
                status="error", error_message="Pipeline-Crash: OperationalError: database is locked"))
            await s.commit()
        reread = await new_job(path)
        diashow = await new_job(copy)
        with replaced_step("IA-05", ai_stand_in()):
            await worker._run_job(diashow.id, diashow.filename, diashow.debug_key)
            await worker._run_job(reread.id, reread.filename, reread.debug_key)
        c, b = await get_job(diashow.id), await get_job(reread.id)
        CLEANUP_FILES.extend([c.target_path or "", b.target_path or ""])

        def original_of(j):
            return ((j.step_result or {}).get("IA-02") or {}).get("original_debug_key")
        check("US38-01 Kopie aus dem anderen Ordner: kein Duplikat des Fehler-Jobs, normal abgelegt",
              c.status in ("done", "review") and original_of(c) is None and os.path.isfile(c.target_path or ""),
              f"{c.status} original={original_of(c)} {c.target_path}")
        check("US38-02 neu eingelesene Datei: Duplikat der Kopie, nicht des Fehler-Jobs",
              b.status == "duplicate" and original_of(b) == diashow.debug_key,
              f"{b.status} original={original_of(b)} (Fehler-Job {crashed.debug_key}, Kopie {diashow.debug_key})")
        res = await check_no_file_lost([diashow.id, reread.id])
        check("US38-03 Invariante: keine Datei verloren", res.ok, res.summary())
        from pipeline import reset_job_for_retry
        retried = await reset_job_for_retry(crashed.id)
        a = await get_job(crashed.id)
        check("US38-04 Retry des Fehler-Jobs nennt den Job, der die Datei neu eingelesen hat",
              not retried and a.status == "error" and reread.debug_key in (a.error_message or "")
              and "nichts verloren" in (a.error_message or ""), f"{a.status} {(a.error_message or '')[:300]}")


# ══════════════════════════════════════════════════════════════
# US-39: Empfehlung nur mit Datei
# ══════════════════════════════════════════════════════════════
async def test_us39_recommend_only_with_file():
    """US-39: a duplicate group whose original is an error job without a file,
    the state live kept from before 3.8.5 (CIMG7177.JPG: MA-2026-72281 with
    -76543 and -77146). All three have the same picture data, so the oldest —
    the one without a file — had the best score: the page recommended it
    and "Automatisch bereinigen" picked it and skipped the group. The
    recommendation and the batch pick go to a member with a file, and
    keeping that one works."""
    print("\n-- US-39: Duplikat-Gruppe mit Original ohne Datei -> Empfehlung nur mit Datei --")
    import fileops
    import worker
    from database import async_session
    from models import Job
    from routers import duplicates as dup
    from sqlalchemy import select
    from test_support.invariants import check_no_file_lost
    from test_support.seed import seed_results
    name = f"__e2e_us39_{TS}.jpg"
    os.makedirs(f"{E2E_ROOT}/us39/dups", exist_ok=True)
    src = noise_jpg(f"{E2E_ROOT}/us39/src_{name}")
    digest, size = sha256(src), os.path.getsize(src)
    ia01 = {"width": 320, "height": 240, "file_size": size, "file_type": "JPEG", "mime_type": "image/jpeg"}
    keys = {t: f"E2E-US39{t}-{TS}" for t in "ABC"}
    gone_path = f"{INBOX}/us39_gone/{name}"
    async with RerunStage():
        set_id = await e2e_set("us39", target_mode="library", write_mode="direct")
        ids = {"A": await insert_job(name, gone_path, keys["A"], status="error", set_id=set_id, file_hash=digest,
                                     error_message="Datei nicht auffindbar — Retry abgebrochen.")}
        for t in "BC":
            path = f"{E2E_ROOT}/us39/dups/{t}_{name}"
            shutil.copy2(src, path)
            CLEANUP_FILES.append(path)
            ids[t] = await insert_job(name, path, keys[t], status="duplicate", set_id=set_id, file_hash=digest,
                                      target_path=path)
        async with async_session() as s:
            for t, jid in ids.items():
                state = {"IA-01": dict(ia01)}
                if t != "A":
                    state["IA-02"] = {"status": "duplicate", "match_type": "exact", "original_debug_key": keys["A"],
                                      "original_path": gone_path}
                await seed_results(s, await s.get(Job, jid), state)
            await s.commit()
        for t in "BC":
            job = await get_job(ids[t])
            await fileops.register_existing(job, "local", job.original_path)

        group_index, jobs_by_key = await dup._build_group_index()
        g = next((g for g in group_index if keys["A"] in g["member_keys"]), None)
        members = await dup._build_group_detail(g["member_keys"], jobs_by_key) if g else []
        best = [m["debug_key"] for m in members if m.get("is_quality_best")]
        check("US39-01 die Seite empfiehlt ein Mitglied mit Datei, nicht das Original ohne Datei",
              len(members) == 3 and len(best) == 1 and best[0] in (keys["B"], keys["C"]),
              f"empfohlen={best} {[(m['debug_key'], m['exists']) for m in members]}")
        async with async_session() as s:
            member_jobs = (await s.execute(select(Job).where(Job.id.in_(list(ids.values()))))).scalars().all()
        pick = await dup._keep_choice(member_jobs)
        check("US39-02 „Automatisch bereinigen“ wählt dasselbe Mitglied mit Datei",
              pick.debug_key in (keys["B"], keys["C"]), pick.debug_key)

        code, params = await ma_form("/api/duplicates/keep", {"keep_key": best[0] if best else keys["B"],
                                                             "group_key": keys["A"]})
        kept_id = ids["B"] if (best and best[0] == keys["B"]) or not best else ids["C"]
        with replaced_step("IA-05", ai_stand_in()):
            kept = await get_job(kept_id)
            if kept.status == "queued":
                await worker._run_job(kept.id, kept.filename, kept.debug_key)
        kept, gone = await get_job(kept_id), await get_job(ids["A"])
        CLEANUP_FILES.append(kept.target_path or "")
        check("US39-03 Behalten der Empfehlung: abgelegt, das Original ohne Datei ist gelöscht",
              code == 303 and not params.get("msg") and kept.status in ("done", "review")
              and os.path.isfile(kept.target_path or "") and gone.status == "deleted",
              f"{code} {params} kept={kept.status} {kept.target_path} A={gone.status}")
        res = await check_no_file_lost([kept_id])
        check("US39-04 Invariante: keine Datei verloren", res.ok, res.summary())


# ══════════════════════════════════════════════════════════════
# US-40: buttons in the background
# ══════════════════════════════════════════════════════════════
async def test_us40_buttons_in_background():
    """US-40: buttons whose work takes longer than a click run in the
    background, one action after the other (user_actions.py). Live
    2026-12-09: nine video groups kept within a minute ran inside their
    requests, side by side, and took 16–91 s each; the reverse proxy gave up
    after 60 s and the page looked as if the app had crashed. Now the page's
    fetch is answered at once, the groups are listed as in progress, a second
    click on a group in progress is refused, and the work runs one action at
    a time — "Behalten" of two groups and deleting a job on its page, in one
    queue."""
    print("\n-- US-40: Knöpfe im Hintergrund --")
    import httpx
    import fileops
    from database import async_session
    from immich_client import get_asset_state
    from models import SystemLog
    from sqlalchemy import select
    from test_support.actions import seq, wait_actions

    groups = []
    for tag in "ab":
        paths = [f"{INBOX}/__e2e_us40{tag}{i}_{TS}.jpg" for i in (1, 2)]
        make_unique_jpg(paths[0])
        shutil.copy2(paths[0], paths[1])
        CLEANUP_FILES.extend(paths)
        first = await get_job(await create_and_run_job(os.path.basename(paths[0]), paths[0], use_immich=True))
        if first.immich_asset_id:
            CLEANUP_ASSETS.append(first.immich_asset_id)
        second = await get_job(await create_and_run_job(os.path.basename(paths[1]), paths[1], use_immich=True))
        groups.append((first, second))
    lone_path = f"{INBOX}/__e2e_us40c_{TS}.jpg"
    make_unique_jpg(lone_path)
    CLEANUP_FILES.append(lone_path)
    lone = await get_job(await create_and_run_job(os.path.basename(lone_path), lone_path, use_immich=False))
    CLEANUP_FILES.append(lone.target_path or "")
    check("US40-01 Vorbereitung: zwei Gruppen (Original in Immich, Kopie als Duplikat), ein abgelegter Job",
          all(f.status == "done" and f.immich_asset_id and s.status == "duplicate" for f, s in groups)
          and lone.status == "done" and os.path.isfile(lone.target_path or ""),
          f"{[(f.status, s.status) for f, s in groups]} lone={lone.status}")

    since_id = await _last_log_id()
    before = await seq(MA_URL)
    fetch = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=60) as c:
        answers = []
        for first, _second in groups:
            r = await c.post(f"{MA_URL}/api/duplicates/keep", headers=fetch,
                             data={"keep_key": first.debug_key, "group_key": first.debug_key})
            answers.append(r.json())
        again = (await c.post(f"{MA_URL}/api/duplicates/keep", headers=fetch, data={
            "keep_key": groups[1][0].debug_key, "group_key": groups[1][0].debug_key})).json()
        deleting = (await c.post(f"{MA_URL}/api/job/{lone.debug_key}/delete", headers=fetch)).json()
        work = (await c.get(f"{MA_URL}/api/duplicates/work")).json()
        page = (await c.get(f"{MA_URL}/duplicates")).text
    ids = [a.get("action", {}).get("id") for a in answers]
    check("US40-02 beide „Behalten“ sofort beantwortet, die Arbeit läuft im Hintergrund",
          all(a.get("ok") and a.get("action") for a in answers) and deleting.get("ok") and deleting.get("action"),
          f"{answers} {deleting}")
    check("US40-03 zweiter Klick auf die Gruppe in Arbeit: abgelehnt, nichts gestartet",
          not again.get("ok") and not again.get("action") and (again.get("notice") or {}).get("code") == "keep_busy",
          f"{again}")
    listed = {a["id"]: a for a in work.get("pending", [])}
    check("US40-04 die Seite führt die Gruppe in Arbeit auf (Liste „In Bearbeitung“, Platz in der Reihe)",
          ids[1] in listed and listed[ids[1]]["state"] in ("waiting", "running")
          and listed[ids[1]]["name"] == groups[1][0].filename and ids[1] in page,
          f"{[(a['name'], a['state'], a.get('position')) for a in work.get('pending', [])]}")

    finished = await wait_actions(before, base=MA_URL)
    mine = {f["id"]: f for f in finished if f["id"] in ids + [deleting["action"]["id"]]}
    check("US40-05 alle drei Aktionen fertig, ohne Fehler und ohne Hinweis",
          len(mine) == 3 and all(not f.get("failed") and not f.get("notice") for f in mine.values()),
          f"{[(f['action'], f.get('failed'), f.get('notice')) for f in mine.values()]}")

    async with async_session() as s:
        logs = (await s.execute(select(SystemLog.id, SystemLog.message, SystemLog.detail).where(
            SystemLog.id > since_id).order_by(SystemLog.id))).all()

    def first_id(text, detail=""):
        return next((i for i, m, d in logs if text in m and detail in (d or "")), None)

    a_start = first_id("Start Duplikat-Auflösung", f"behalten={groups[0][0].debug_key}")
    a_end = first_id(f"kept={groups[0][0].debug_key}")
    b_start = first_id("Start Duplikat-Auflösung", f"behalten={groups[1][0].debug_key}")
    b_end = first_id(f"kept={groups[1][0].debug_key}")
    d_start = first_id(f"{lone.debug_key} Job wird gelöscht")
    check("US40-06 eine Aktion nach der anderen: Gruppe 1, dann Gruppe 2, dann das Löschen",
          None not in (a_start, a_end, b_start, b_end, d_start) and a_start < a_end < b_start < b_end < d_start,
          f"{a_start} {a_end} {b_start} {b_end} {d_start}")

    now = [(await get_job(f.id), await get_job(s.id)) for f, s in groups]
    states = [await get_asset_state(f.immich_asset_id) for f, _s in groups]
    check("US40-07 Ergebnis wie bisher: Original behalten, Bild in Immich, Kopie gelöscht",
          all(f.status == "done" and s.status == "deleted" for f, s in now) and states == ["present", "present"],
          f"{[(f.status, s.status) for f, s in now]} {states}")
    lone_now = await get_job(lone.id)
    trashed = [c for c in await fileops.copies(lone.id, states=("trashed",)) if c.kind != "immich"]
    check("US40-08 Job gelöscht, seine Datei im Papierkorb des Sets",
          lone_now.status == "deleted" and trashed and not os.path.exists(lone.target_path),
          f"{lone_now.status} {[(c.kind, c.state) for c in trashed]}")
    check("US40-09 die Gruppen sind nicht mehr auf der Seite",
          not ({f.debug_key for f, _s in groups} & await _duplicate_page_keys()))


# ══════════════════════════════════════════════════════════════
# US-41: Videos, in die ExifTool nicht schreiben kann (.mts, .wmv, .webm, .m2ts)
# ══════════════════════════════════════════════════════════════
US41_AI = {"type": "Persönliches Video", "source": "Kamerafoto", "tags": [f"Skitour{TS}", "Schnee"],
           "quality": "average", "description": f"Zwei Personen auf Skiern, Probe {TS}.", "mood": "outdoor",
           "people_count": 2, "confidence": 0.9, "nsfw": False}
US41_FRAMES: dict = {}


async def us41_ia05(job, session):
    """IA-05 without the AI; notes the frames IA-04 handed over."""
    ia04 = (job.step_result or {}).get("IA-04") or {}
    US41_FRAMES[job.id] = [p for p in ia04.get("temp_paths") or [] if os.path.isfile(p)]
    return dict(US41_AI)


def make_clip(path, options):
    """A real video of a unique still (own SHA-256 and pHash): 3 s, a key
    frame every half second, as cameras write them."""
    import subprocess
    still = f"{path}.still.jpg"
    make_unique_jpg(still)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "10", "-t", "3", "-i", still,
                        *options, "-g", "5", path], check=True, capture_output=True, timeout=60)
    finally:
        os.remove(still)
    return path


def _seconds(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def sha1_b64(path):
    import base64
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return base64.b64encode(h.digest()).decode()


async def test_us41_unwritable_videos():
    """US-41: camcorder and old videos (.mts, .m2ts, .wmv, .webm) — live
    2026-12-11: 99 of them stayed in the inbox, MediaAssistant did not take
    them. ExifTool cannot write into these containers, nor into AVI: before
    3.10.0 such a video reached Immich with the category and the folder only,
    without the AI's tags, the place and the description (live MA-2026-77065,
    an AVI). Sidecar mode writes a sidecar for every format; direct mode
    tags an Immich job through the API."""
    print("\n-- US-41: Videos ohne Schreibzugriff (.mts, .wmv, .webm, .m2ts) --")
    import subprocess
    import tag_groups as tg
    from config import config_manager
    from immich_client import get_asset_info, list_tags
    from inputs.common import scan_directory
    if not TG_TAGS_BEFORE:
        TG_TAGS_BEFORE.update(t.get("value") for t in await list_tags())
    frames_before = await config_manager.get("video.thumbnail_enabled", False)
    async with RerunStage():
        await config_manager.set("video.thumbnail_enabled", True)
        try:
            sidecar_set = await tg_set("us41s", groups=True, folder_mode="nested", albums=True)
            await set_write_mode(sidecar_set, "sidecar")
            direct_set = await tg_set("us41d", groups=True, folder_mode="nested", albums=True)
            library_set = await e2e_set("us41l", target_mode="library", write_mode="sidecar")
            top = f"Videos{TS}"
            folder = f"{INBOX}/{top}/Skitour"
            os.makedirs(folder, exist_ok=True)
            mpegts = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-f", "mpegts"]
            clips = {  # name: (ffmpeg options, set, Immich)
                "MTS": (mpegts, sidecar_set, True),
                "wmv": (["-c:v", "wmv2"], sidecar_set, True),
                "webm": (["-c:v", "libvpx"], direct_set, True),
                "m2ts": (mpegts, library_set, False),
            }
            paths = {}
            for ext, (options, _, _) in clips.items():
                paths[ext] = make_clip(f"{folder}/__e2e_us41_{ext.lower()}_{TS}.{ext}", options)
                CLEANUP_FILES.append(paths[ext])
            thm = f"{folder}/__e2e_us41_{TS}.THM"  # a camera's thumbnail next to its video
            make_unique_jpg(thm)
            CLEANUP_FILES.append(thm)
            found = {os.path.basename(p) for p, _, _ in scan_directory(folder, 0)}
            check("US41-01 der Eingang nimmt .MTS, .wmv, .webm und .m2ts, nicht das .THM daneben",
                  found == {os.path.basename(p) for p in paths.values()}, f"{sorted(found)}")

            album = f"{top} Skitour"
            _FOLDER_STORIES["albums"].append(album)
            with FakeGeo("Bern"), replaced_step("IA-05", us41_ia05):
                for ext, (_, set_id, to_immich) in clips.items():
                    path = paths[ext]
                    sha1 = sha1_b64(path)
                    job_id = await create_and_run_job(os.path.basename(path), path, use_immich=to_immich,
                                                      folder_tags=True, set_id=set_id)
                    job = await get_job(job_id)
                    if job.immich_asset_id:
                        CLEANUP_ASSETS.append(job.immich_asset_id)
                    sr = job.step_result or {}
                    ia01, ia04, ia07, ia08 = (sr.get(k) or {} for k in ("IA-01", "IA-04", "IA-07", "IA-08"))
                    tag = f"US41-{ext}"
                    check(f"{tag}-a Job fertig, IA-01 liest das Video (ffprobe), IA-04 zieht Bilder für die KI",
                          job.status == "done" and _seconds(ia01.get("duration")) > 2
                          and str(ia01.get("mime_type") or "").startswith("video/")
                          and ia04.get("converted") and bool(US41_FRAMES.get(job_id)),
                          f"{job.status} {job.error_message} dur={ia01.get('duration')} "
                          f"mime={ia01.get('mime_type')} ia04={ia04.get('reason') or ia04.get('video_frames')}")
                    check(f"{tag}-b Video-pHash für die Duplikat-Erkennung", bool(job.phash), f"{job.phash}")
                    if to_immich:
                        asset_id = job.immich_asset_id
                        mode = "sidecar" if set_id == sidecar_set else "immich_api"
                        check(f"{tag}-c IA-07 nicht übersprungen ({mode})",
                              ia07.get("status") != "skipped" and ia07.get("write_mode") == mode
                              and f"Skitour{TS}" in (ia07.get("tag_paths_written") or []), f"{ia07}")
                        if not asset_id:
                            continue
                        tags = await get_immich_tags(asset_id)
                        want = [*ia07.get("tag_paths_written", []), f"{tg.ALBUM}/{top}/Skitour"]
                        check(f"{tag}-d Immich: KI-Tags, Quelle und Ordner, keine fehlgeschlagen",
                              set(want) <= set(tags) and f"{tg.SOURCE}/Kamerafoto" in tags
                              and not ia08.get("immich_tags_failed"), f"{sorted(tags)}")
                        info = await get_asset_info(asset_id) or {}
                        description = (info.get("exifInfo") or {}).get("description") or ""
                        check(f"{tag}-e Immich: Beschreibung der KI", f"Probe {TS}" in description,
                              f"{description!r}")
                        check(f"{tag}-f Immich: Album aus dem Ordner", album in (ia08.get("immich_albums_added") or []),
                              f"{ia08.get('immich_albums_added')}")
                        check(f"{tag}-g die Datei in Immich ist unverändert (gleiche Prüfsumme)",
                              info.get("checksum") == sha1, f"Immich {info.get('checksum')}, Datei {sha1}")
                    else:
                        target = job.target_path or ""
                        sidecar = f"{target}.xmp"
                        CLEANUP_FILES.append(target)
                        words = []
                        if os.path.isfile(sidecar):
                            out = subprocess.run(["exiftool", "-j", "-Subject", sidecar], capture_output=True)
                            v = ((__import__("json").loads(out.stdout or b"[{}]") or [{}])[0]).get("Subject")
                            words = [str(x) for x in (v if isinstance(v, list) else [v] if v else [])]
                        check(f"{tag}-c Ablage: Video abgelegt, Sidecar mit den KI-Tags daneben",
                              os.path.isfile(target) and f"Skitour{TS}" in words and sha1_b64(target) == sha1,
                              f"{target} {words}")
        finally:
            await config_manager.set("video.thumbnail_enabled", frames_before)


# ══════════════════════════════════════════════════════════════
# US-42: Zwei Spender teilen eine Datei im Duplikat-Ordner
# ══════════════════════════════════════════════════════════════
async def test_us42_shared_donor_file():
    """US-42: copies with the same name and content from two folders land in
    the duplicates folder as one file: fileops merges the second into the
    first ("derselbe Inhalt lag bereits dort") and the second job references
    it. Live 2026-12-11 (20 camcorder videos, e.g. MA-2026-92394/-92401,
    00002.MTS): resolving the group retired the donors one by one — the
    owner was refused ("wird verwendet von" the other donor), the other let
    go ("gehört einem anderen Job"); both jobs were deleted and the file
    stayed in error/duplicates without a job. Both ways of resolving:
    "Behalten" of the original and "Alle löschen"."""
    print("\n-- US-42: Zwei Spender teilen eine Datei im Duplikat-Ordner --")
    import fileops
    from test_support.invariants import check_no_file_lost
    for variant in ("keep", "delete"):
        name = f"__e2e_us42{variant[0]}_{TS}.jpg"
        paths = []
        for folder in ("Ferien", "SD-Karte", "Handy"):
            os.makedirs(f"{INBOX}/us42{variant}/{folder}", exist_ok=True)
            paths.append(f"{INBOX}/us42{variant}/{folder}/{name}")
        make_unique_jpg(paths[0])
        for p in paths[1:]:
            shutil.copy2(paths[0], p)
        CLEANUP_FILES.extend(paths)
        orig = await get_job(await create_and_run_job(name, paths[0], use_immich=True))
        if orig.immich_asset_id:
            CLEANUP_ASSETS.append(orig.immich_asset_id)
        d1 = await get_job(await create_and_run_job(name, paths[1], use_immich=True))
        d2 = await get_job(await create_and_run_job(name, paths[2], use_immich=True))
        shared = d1.original_path or ""
        CLEANUP_FILES.append(shared)
        tag = f"US42-{variant}"
        check(f"{tag}-01 Vorbereitung: beide Kopien Duplikate, eine Datei im Duplikat-Ordner, die zweite mitbenutzt",
              orig.status == "done" and d1.status == d2.status == "duplicate" and d2.original_path == shared
              and "/error/duplicates/" in shared and os.path.isfile(shared),
              f"{orig.status} {d1.status} {d2.status} {d1.original_path} {d2.original_path}")
        if variant == "keep":
            status, notice = await ma_form("/api/duplicates/keep", {"keep_key": orig.debug_key,
                                                                    "group_key": orig.debug_key})
        else:
            status, notice = await ma_form("/api/duplicates/delete-group", {
                "group_key": orig.debug_key, "keys": [orig.debug_key, d1.debug_key, d2.debug_key]})
        now = [await get_job(j.id) for j in (orig, d1, d2)]
        want = ["done" if variant == "keep" else "deleted", "deleted", "deleted"]
        check(f"{tag}-02 aufgelöst: beide Spender gelöscht",
              [j.status for j in now] == want, f"{status} {notice} {[j.status for j in now]}")
        check(f"{tag}-03 die gemeinsame Datei liegt nicht mehr im Duplikat-Ordner (kein Rest ohne Job)",
              not os.path.exists(shared), shared)
        rows = [c for c in await fileops.copies(d1.id, states=("present", "trashed")) if c.kind != "immich"]
        check(f"{tag}-04 sie liegt im Papierkorb des Sets, nicht endgültig gelöscht",
              any(c.state == "trashed" and os.path.isfile(c.trash_location or "") for c in rows),
              f"{[(c.kind, c.state, c.location, c.trash_location) for c in rows]}")
        if variant == "keep":
            res = await check_no_file_lost([orig.id])
            check(f"{tag}-05 Invariante: das behaltene Bild hat sein geprüftes Exemplar", res.ok, res.summary())

    # Leftovers of the old code (before 3.10.1): the one-time repair at startup
    import recovery
    from config import config_manager
    from pipeline import reset_job_for_retry, run_pipeline
    from routers import duplicates as dup

    async def old_code(*args, **kwargs):
        return []

    async def leftover(letter):
        """A group resolved by the old code: both donors deleted, their shared file left."""
        name = f"__e2e_us42{letter}_{TS}.jpg"
        paths = []
        for folder in ("Ferien", "SD-Karte"):
            os.makedirs(f"{INBOX}/us42{letter}/{folder}", exist_ok=True)
            paths.append(f"{INBOX}/us42{letter}/{folder}/{name}")
        paths.append(f"{INBOX}/us42{letter}/{name}")
        make_unique_jpg(paths[0])
        for p in paths[1:]:
            shutil.copy2(paths[0], p)
        CLEANUP_FILES.extend(paths)
        orig = await get_job(await create_and_run_job(name, paths[0], use_immich=True))
        if orig.immich_asset_id:
            CLEANUP_ASSETS.append(orig.immich_asset_id)
        d1 = await get_job(await create_and_run_job(name, paths[1], use_immich=True))
        d2 = await get_job(await create_and_run_job(name, paths[2], use_immich=True))
        CLEANUP_FILES.append(d1.original_path or "")
        # In this process (the app's own code is the new one): keep the original
        real = dup._let_go_of_file
        dup._let_go_of_file = old_code
        try:
            await dup._resolve_duplicate_group(orig.id, [d1.id, d2.id], source="duplicate review", user_kept=True)
        finally:
            dup._let_go_of_file = real
        return orig, await get_job(d1.id), await get_job(d2.id), d1.original_path or ""

    filed, f1, f2, filed_file = await leftover("r")
    gone, g1, g2, gone_file = await leftover("e")
    check("US42-rest-01 Vorbereitung (Code vor 3.10.1): Spender gelöscht, die gemeinsame Datei blieb liegen",
          [j.status for j in (f1, f2, g1, g2)] == ["deleted"] * 4 and os.path.isfile(filed_file)
          and os.path.isfile(gone_file), f"{[j.status for j in (f1, f2, g1, g2)]}")
    # The second group's original is not filed any more: trashed in Immich, then Immich emptied its trash
    from immich_client import asset_exists, delete_asset
    await fileops.trash_asset(gone.id, gone.immich_asset_id, actor="E2E", reason="US-42: Original nicht mehr abgelegt",
                              allow_last_copy=True)
    await delete_asset(gone.immich_asset_id, force=True)
    for _ in range(30):  # Immich removes a force-deleted asset in a job of its own
        if not await asset_exists(gone.immich_asset_id):
            break
        await asyncio.sleep(1)
    flag = await config_manager.get(recovery.SHARED_DONOR_FLAG, False)
    await config_manager.set(recovery.SHARED_DONOR_FLAG, False)
    try:
        await recovery.trash_shared_donor_files()
        repaired = await config_manager.get(recovery.SHARED_DONOR_FLAG, False)
    finally:
        await config_manager.set(recovery.SHARED_DONOR_FLAG, flag)
    rows = [c for c in await fileops.copies(f1.id, states=("present", "trashed")) if c.kind != "immich"]
    check("US42-rest-02 Original abgelegt und geprüft: die Datei kommt in den Papierkorb, .log weg, einmalig",
          not os.path.exists(filed_file) and not os.path.exists(filed_file + ".log") and repaired
          and any(c.state == "trashed" and os.path.isfile(c.trash_location or "") for c in rows),
          f"{[(c.state, c.trash_location) for c in rows]} log={os.path.exists(filed_file + '.log')} flag={repaired}")
    res = await check_no_file_lost([filed.id])
    check("US42-rest-03 Invariante: das behaltene Bild hat sein geprüftes Exemplar", res.ok, res.summary())
    back = await get_job(g1.id)
    check("US42-rest-04 Original nicht abgelegt: der Spender ist wieder ein Fehler mit Hinweis, die Datei bleibt",
          back.status == "error" and "Rest einer Duplikat-Auflösung" in (back.error_message or "")
          and back.original_path == gone_file and os.path.isfile(gone_file) and (await get_job(g2.id)).status == "deleted",
          f"{back.status} {back.error_message!r} {back.original_path}")
    ok = await reset_job_for_retry(g1.id)
    if ok:
        await run_pipeline(g1.id)
    back = await get_job(g1.id)
    if back.immich_asset_id:
        CLEANUP_ASSETS.append(back.immich_asset_id)
    res = await check_no_file_lost([g1.id])
    check("US42-rest-05 Retry verarbeitet die Datei neu: in Immich, nichts verloren",
          ok and back.status in ("done", "review") and (back.target_path or "").startswith("immich:") and res.ok,
          f"reset={ok} {back.status} {back.target_path} {back.error_message!r} {res.summary()}")


async def test_us43_old_archive():
    """US-43: an old picture archive was taken into Immich through the
    pipeline; the originals still fill the NAS (live 2026-12-12: the Windows
    tool MA-InImmich read them over the network at 12 MB/s). The page "Alte
    Ablage" reads them on the NAS and deletes what Immich holds with exactly
    the same content. Sidecar mode uploads the file unchanged, so its original
    is found; direct mode writes into the file before the upload, so its
    original is not found and stays — the safe side."""
    print("\n-- US-43: Alte Ablage: was schon in Immich ist --")
    import archive_check
    from database import async_session
    from models import ArchiveFile, MaintenanceResult
    from sqlalchemy import delete, select
    from test_support.invariants import check_no_file_lost
    root = archive_check.ARCHIVE_ROOT
    created_root = not os.path.isdir(root)
    name = f"__e2e_us43_{TS}"
    archive = f"{root}/{name}"
    async with async_session() as s:
        saved = [(r.key, r.task, r.started_at, r.finished_at, r.error, r.result) for r in (await s.execute(
            select(MaintenanceResult).where(MaintenanceResult.task == "archive"))).scalars().all()]
    try:
        sidecar_set = await e2e_set("us43s", target_mode="immich", write_mode="sidecar")
        direct_set = await e2e_set("us43d", target_mode="immich", write_mode="direct")
        os.makedirs(f"{archive}/2019/Ferien", exist_ok=True)
        originals, jobs = {}, {}
        for key, set_id in (("sidecar", sidecar_set), ("direct", direct_set)):
            path = f"{INBOX}/__e2e_us43_{key}_{TS}.jpg"
            make_unique_jpg(path)
            add_gps(path)
            CLEANUP_FILES.append(path)
            originals[key] = f"{archive}/2019/Ferien/IMG_{key}.jpg"
            shutil.copy2(path, originals[key])  # the old archive keeps the original
            jobs[key] = await get_job(await create_and_run_job(os.path.basename(path), path, use_immich=True,
                                                               set_id=set_id))
            if jobs[key].immich_asset_id:
                CLEANUP_ASSETS.append(jobs[key].immich_asset_id)
        originals["never"] = f"{archive}/2019/Ferien/IMG_nie_eingelesen.jpg"
        make_unique_jpg(originals["never"])
        check("US43-01 Vorbereitung: beide Bilder in Immich",
              all(j.status == "done" and j.immich_asset_id for j in jobs.values()),
              f"{[(j.status, j.immich_asset_id) for j in jobs.values()]}")

        status, msg = await ma_form("/tools/ablage/check", {"folder": name, "account": "0"})
        res = (await archive_check.last_results()).get("check") or {}
        counts = {k: v["files"] for k, v in (res.get("counts") or {}).items()}
        check("US43-02 Prüfen: das Original aus dem Sidecar-Modus ist in Immich, aus dem direkten in anderer Fassung",
              msg.get("msg") == "check_done" and counts == {"in_immich": 1, "version": 1, "missing": 1},
              f"{msg} {counts}")
        async with async_session() as s:
            row = (await s.execute(select(ArchiveFile).where(ArchiveFile.path == originals["sidecar"]))).scalar()
        check("US43-03 … mit dem Asset des Jobs", row is not None and row.asset_id == jobs["sidecar"].immich_asset_id)

        status, msg = await ma_form("/tools/ablage/delete", {"folder": name, "account": "0", "expected": "1",
                                                             "prune": "1"})
        check("US43-04 Löschen: eine Datei gelöscht", msg.get("msg") == "delete_done" and msg.get("deleted") == "1",
              str(msg))
        check("US43-05 Original aus dem Sidecar-Modus weg, die anderen bleiben",
              not os.path.exists(originals["sidecar"]) and os.path.exists(originals["direct"])
              and os.path.exists(originals["never"]))
        check("US43-06 Bild in Immich unverändert", await asset_exists(jobs["sidecar"].immich_asset_id))
        res = await check_no_file_lost([jobs["sidecar"].id])
        check("US43-07 Invariante: keine Datei des Jobs verloren", res.ok, res.summary())
    finally:
        async with async_session() as s:
            await s.execute(delete(ArchiveFile).where(ArchiveFile.path.like(f"{archive}/%")))
            await s.execute(delete(MaintenanceResult).where(MaintenanceResult.task == "archive"))
            for key, task, started, finished, error, result in saved:
                s.add(MaintenanceResult(key=key, task=task, started_at=started, finished_at=finished,
                                        error=error, result=result))
            await s.commit()
        shutil.rmtree(archive, ignore_errors=True)
        if created_root and os.path.isdir(root) and not os.listdir(root):
            os.rmdir(root)


async def batch_clean_only(keys):
    """"Automatisch bereinigen" for the groups of these jobs (the dev
    database has others, which a test must not resolve); their index entries
    as they were before, and the summary."""
    import routers.duplicates as dup
    real_index = dup._build_group_index

    async def own_groups():
        index, by_key = await real_index()
        return [g for g in index if set(keys) & set(g["member_keys"])], by_key

    before, _ = await own_groups()
    dup._build_group_index = own_groups
    dup._batch_progress = {"running": True, "kept": 0, "deleted": 0, "errors": 0, "skipped": 0,
                           "total": 0, "current": 0, "done": False, "page": 1}
    try:
        await dup._run_batch_clean(1)
    finally:
        dup._build_group_index = real_index
    return before, dict(dup._batch_progress)


async def test_us49_take_from_archive():
    """US-49: pictures of the old archive that Immich does not hold (live
    2027-01-02: 30 of one folder). All had been read in and set aside as
    similar — 14 a smaller version of a picture in Immich, 16 shots of their
    own, seconds apart. The check says so; the user takes the ones wanted
    into the inbox, and they are not set aside again."""
    print("\n-- US-49: Alte Ablage: was fehlt, in den Eingang übernehmen --")
    import subprocess
    import archive_check
    import worker
    from PIL import Image
    from database import async_session
    from inputs.inbox import scan_set
    from models import ArchiveFile, InboxDirectory, Job, MaintenanceResult, ProcessingSet
    from sqlalchemy import delete, select, update
    from test_support.invariants import check_no_file_lost
    root = archive_check.ARCHIVE_ROOT
    created_root = not os.path.isdir(root)
    name = f"__e2e_us49_{TS}"
    archive, folder = f"{root}/{name}", f"Firma{TS}"
    inbox = f"{E2E_ROOT}/us49_eingang"
    os.makedirs(inbox, exist_ok=True)
    async with async_session() as s:
        saved = [(r.key, r.task, r.started_at, r.finished_at, r.error, r.result) for r in (await s.execute(
            select(MaintenanceResult).where(MaintenanceResult.task == "archive"))).scalars().all()]

    def shot(src, dst, when, size=None, quality=90):
        """The scene of `src`, taken at `when` by the same camera."""
        img = Image.open(src)
        (img.resize(size) if size else img).save(dst, "JPEG", quality=quality)
        subprocess.run(["exiftool", "-overwrite_original", "-q", "-Make=E2E", "-Model=US49",
                        f"-DateTimeOriginal=2025:06:15 {when}", dst], check=True, capture_output=True)
        return dst

    async def process(path, set_id):
        CLEANUP_FILES.append(path)
        job = await get_job(await create_and_run_job(os.path.basename(path), path, use_immich=True, set_id=set_id))
        if job.immich_asset_id and job.status != "duplicate":
            CLEANUP_ASSETS.append(job.immich_asset_id)
        return job

    async def checked():
        status, msg = await ma_form("/tools/ablage/check", {"folder": f"{name}/{folder}", "account": "0"})
        res = (await archive_check.last_results()).get("check") or {}
        async with async_session() as s:
            rows = {os.path.basename(r.path): r for r in (await s.execute(
                select(ArchiveFile).where(ArchiveFile.path.like(f"{archive}/%")))).scalars().all()}
        return msg, {k: v["files"] for k, v in (res.get("counts") or {}).items()}, rows

    async def listed(finding):
        import httpx
        async with httpx.AsyncClient(timeout=60) as c:
            return (await c.get(f"{MA_URL}/tools/ablage/api/files",
                                params={"folder": f"{name}/{folder}", "finding": finding})).json()

    async with RerunStage():
        try:
            set_id = await e2e_set("us49", target_mode="immich", write_mode="sidecar")
            async with async_session() as s:
                await s.execute(update(ProcessingSet).where(ProcessingSet.id == set_id).values(
                    active=True, folder_tag_mode="nested", folder_albums=True))
                s.add(InboxDirectory(set_id=set_id, path=inbox, label=f"E2E-US49-{TS}", active=True))
                await s.commit()
            scene = f"{E2E_ROOT}/us49_scene.jpg"
            make_unique_jpg(scene)
            os.makedirs(f"{archive}/{folder}/Serie", exist_ok=True)
            old = {"gross": shot(scene, f"{archive}/{folder}/IMG_{TS}_gross.jpg", "10:00:00"),
                   "klein": shot(scene, f"{archive}/{folder}/IMG_{TS}_klein.jpg", "10:00:00", (320, 240)),
                   "serie": shot(scene, f"{archive}/{folder}/Serie/IMG_{TS}_serie.jpg", "10:00:07", quality=86),
                   "neu": f"{archive}/{folder}/Serie/IMG_{TS}_neu.jpg"}
            noise_jpg(old["neu"])
            _FOLDER_STORIES["albums"] += [f"{folder} Serie", folder]

            jobs = {}
            with replaced_step("IA-05", ai_stand_in()):
                for key in ("gross", "klein"):
                    jobs[key] = await process(shutil.copy2(old[key], f"{INBOX}/{os.path.basename(old[key])}"), set_id)
                big = jobs["gross"]
                check("US49-01 Vorbereitung: grosses Bild in Immich, kleines als ähnlich erkannt",
                      big.immich_asset_id and jobs["klein"].status == "duplicate"
                      and jobs["klein"].step_result["IA-02"].get("match_type") == "similar",
                      f"{big.status} {jobs['klein'].status} {jobs['klein'].step_result.get('IA-02')}")
                group, done = await batch_clean_only({big.debug_key, jobs["klein"].debug_key})
                check("US49-02 „Automatisch bereinigen“ räumt die kleinere Fassung weg",
                      (await get_job(jobs["klein"].id)).status == "deleted" and done["deleted"] == 1
                      and not group[0]["series_review"], f"{group} {done}")

                jobs["serie"] = await process(shutil.copy2(old["serie"], f"{INBOX}/{os.path.basename(old['serie'])}"), set_id)
                group, done = await batch_clean_only({big.debug_key, jobs["serie"].debug_key})
                check("US49-03 … aber nicht das Bild, das dieselbe Kamera 7 s später gemacht hat",
                      (await get_job(jobs["serie"].id)).status == "duplicate" and len(group) == 1
                      and group[0]["series_review"] and not group[0]["safe_for_batch"] and done["skipped"] == 1,
                      f"{jobs['serie'].status} {jobs['serie'].step_result.get('IA-02')} {group} {done}")
                import httpx
                async with httpx.AsyncClient(timeout=60) as c:
                    async def groups_page(n):
                        return (await c.get(f"{MA_URL}/api/duplicates/groups", params={"per_page": 50, "page": n})).json()
                    pages = [await groups_page(1)]
                    pages += await asyncio.gather(*(groups_page(n) for n in range(2, pages[0]["total_pages"] + 1)))
                mine = [g for p in pages for g in p["groups"] if g["original_key"] == big.debug_key]
                check("US49-04 die Duplikat-Seite nennt den Grund", len(mine) == 1 and mine[0]["series_review"] is True,
                      f"{pages[0]['total_groups']} Gruppen, {[g.get('series_review') for g in mine]}")
                msg, counts, rows = await checked()
                check("US49-05 Prüfen, solange es auf der Duplikat-Seite wartet: „Noch in Arbeit“",
                      msg.get("msg") == "check_done" and rows[os.path.basename(old["serie"])].finding == "pending",
                      f"{msg} {counts}")
                # As on live: the user (then batch clean) kept one of the two
                await ma_form("/api/duplicates/keep", {"keep_key": big.debug_key, "group_key": big.debug_key})

                msg, counts, rows = await checked()
                by = {k: rows.get(os.path.basename(p)) for k, p in old.items()}
                check("US49-06 Prüfen nennt den Grund: in Immich, andere Fassung, ähnliche Aufnahme, nie aufgenommen",
                      {k: r.finding for k, r in by.items()} ==
                      {"gross": "in_immich", "klein": "version", "serie": "series", "neu": "missing"},
                      f"{ {k: (r.finding, r.detail) for k, r in by.items()} }")
                shown = {k: (await listed(k)) for k in ("series", "version", "missing")}
                check("US49-07 Liste: 7 s nach dem behaltenen Bild, bzw. beide Grössen; Link zum behaltenen Bild",
                      shown["series"]["files"][0]["known"].startswith("7 s ")
                      and big.filename in shown["series"]["files"][0]["known"]
                      and "640 × 480" in shown["version"]["files"][0]["known"]
                      and "320 × 240" in shown["version"]["files"][0]["known"]
                      and str(shown["series"]["files"][0]["asset_url"]).endswith(big.immich_asset_id)
                      and shown["missing"]["files"][0]["known"] == ""
                      and all(v["take"]["files"] == 1 for v in shown.values()),
                      f"{[v['files'][0] for v in shown.values()]}")

                async with async_session() as s:
                    inbox_id = (await s.execute(select(InboxDirectory.id).where(InboxDirectory.path == inbox))).scalar()
                form = {"folder": f"{name}/{folder}", "account": "0", "inbox": str(inbox_id)}
                status, msg = await ma_form("/tools/ablage/take", {**form, "finding": "series", "expected": "2"})
                check("US49-08 andere Anzahl als gezeigt: abgelehnt, nichts kopiert",
                      msg.get("msg") == "changed" and not os.path.isdir(f"{inbox}/{folder}"), str(msg))
                status, msg = await ma_form("/tools/ablage/take", {**form, "finding": "series", "expected": "1"})
                status, msg2 = await ma_form("/tools/ablage/take", {
                    **form, "finding": "missing", "expected": "1", "ids": str(by["neu"].id)})
                landed = {k: f"{inbox}/{folder}/Serie/{os.path.basename(old[k])}" for k in ("serie", "neu")}
                check("US49-09 Übernehmen (alle bzw. ausgewählte): mit Ordnern im Eingang, Original bleibt",
                      msg.get("msg") == "take_done" and msg2.get("msg") == "take_done"
                      and all(os.path.isfile(p) and sha256(p) == sha256(old[k]) for k, p in landed.items())
                      and not os.path.exists(f"{inbox}/{folder}/{os.path.basename(old['klein'])}"), f"{msg} {msg2}")
                msg, counts, rows = await checked()
                check("US49-10 eine Prüfung, bevor der Eingang gelesen ist: „Noch in Arbeit“, nicht noch einmal anbieten",
                      counts == {"in_immich": 1, "version": 1, "pending": 2}, f"{counts}")

                async with async_session() as s:
                    ps = await s.get(ProcessingSet, set_id)
                    queued = await scan_set(ps)
                    ids = (await s.execute(select(Job.id).where(Job.source_inbox_path == inbox))).scalars().all()
                CLEANUP_JOBS.extend(ids)
                for jid in ids:
                    await worker._run_job(jid, "us49", f"us49-{jid}")
                new = {j.filename: j for j in [await get_job(i) for i in ids]}
                CLEANUP_ASSETS.extend(j.immich_asset_id for j in new.values() if j.immich_asset_id)
                serie, neu = (new.get(os.path.basename(old[k])) for k in ("serie", "neu"))
                check("US49-11 der Eingang liest beide, das Bild der Serie wird nicht wieder Duplikat",
                      queued == 2 and serie is not None and serie.status in ("done", "review")
                      and serie.immich_asset_id and serie.immich_asset_id != big.immich_asset_id
                      and serie.step_result["IA-02"].get("similar_accepted") is True and bool(serie.phash),
                      f"{queued} {serie and (serie.status, serie.error_message, serie.step_result.get('IA-02'))}")
                check("US49-12 das nie aufgenommene läuft normal durch, mit seinem Ordner",
                      neu is not None and neu.status in ("done", "review") and bool(neu.immich_asset_id)
                      and "similar_accepted" not in neu.step_result["IA-02"]
                      and neu.step_result["IA-02"].get("folder_path") == f"{folder}/Serie",
                      f"{neu and (neu.status, neu.error_message, neu.step_result.get('IA-02'))}")

                msg, counts, rows = await checked()
                check("US49-13 neue Prüfung: beide sind jetzt in Immich und lassen sich löschen",
                      counts == {"in_immich": 3, "version": 1}, f"{counts}")

                # The same scene from elsewhere is still recognised as similar
                later = await process(shot(scene, f"{INBOX}/us49_spaeter_{TS}.jpg", "10:00:00", quality=70), set_id)
                check("US49-14 die Ausnahme gilt nur für das übernommene Bild", later.status == "duplicate",
                      f"{later.status} {later.step_result.get('IA-02')}")
            res = await check_no_file_lost([big.id, serie.id, neu.id])
            check("US49-15 Invariante: keine Datei verloren", res.ok, res.summary())
        finally:
            async with async_session() as s:
                await s.execute(delete(InboxDirectory).where(InboxDirectory.path == inbox))
                await s.execute(update(ProcessingSet).where(ProcessingSet.name == f"E2E us49 {TS}").values(active=False))
                await s.execute(delete(ArchiveFile).where(ArchiveFile.path.like(f"{archive}/%")))
                await s.execute(delete(MaintenanceResult).where(MaintenanceResult.task == "archive"))
                for key, task, started, finished, error, result in saved:
                    s.add(MaintenanceResult(key=key, task=task, started_at=started, finished_at=finished,
                                            error=error, result=result))
                await s.commit()
            shutil.rmtree(archive, ignore_errors=True)
            if created_root and os.path.isdir(root) and not os.listdir(root):
                os.rmdir(root)


async def test_us44_tile_facts():
    """US-44: two videos of the same scene, one cut shorter — alike in the
    picture, resolution and name (user request 2026-12-17, live MA-2026-32464
    / -93639). The duplicates page names the duration and frame rate of both,
    from what the import measured, the longer one marked."""
    print("\n-- US-44: Duplikat-Seite nennt Dauer und weitere Angaben --")
    import subprocess
    from config import config_manager
    from test_dup_page_errors import group_tiles, tile_facts
    frames_before = await config_manager.get("video.thumbnail_enabled", False)
    async with RerunStage():
        await config_manager.set("video.thumbnail_enabled", True)
        try:
            set_id = await e2e_set("us44", target_mode="immich", write_mode="sidecar")
            still = f"{E2E_ROOT}/us44_still.jpg"
            os.makedirs(E2E_ROOT, exist_ok=True)
            make_unique_jpg(still)
            jobs = []
            with replaced_step("IA-05", ai_stand_in()):
                for folder, seconds, quality in (("Ferien", 8, "18"), ("Auswahl", 3, "30")):
                    os.makedirs(f"{INBOX}/us44/{folder}", exist_ok=True)
                    path = f"{INBOX}/us44/{folder}/__e2e_us44_{TS}.MOV"
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "10", "-t", str(seconds),
                                    "-i", still, "-c:v", "libx264", "-crf", quality, "-pix_fmt", "yuv420p", "-g", "5", path],
                                   check=True, capture_output=True, timeout=60)
                    CLEANUP_FILES.append(path)
                    job = await get_job(await create_and_run_job(os.path.basename(path), path, use_immich=True,
                                                                 set_id=set_id))
                    if job.immich_asset_id and job.status != "duplicate":
                        CLEANUP_ASSETS.append(job.immich_asset_id)
                    CLEANUP_FILES.append(job.original_path or "")
                    jobs.append(job)
            full, short = jobs
            check("US44-01 Vorbereitung: langes Video in Immich, kurzes als Duplikat erkannt",
                  full.immich_asset_id and full.status in ("done", "review") and short.status == "duplicate",
                  f"{full.status} / {short.status} {(short.step_result or {}).get('IA-02')}")
            tiles = await group_tiles(full.debug_key, short.debug_key)
            rows = [tile_facts(tiles[j.debug_key]) for j in jobs]
            facts = [{name: text for name, text, _ in r} for r in rows]
            check("US44-02 die Seite nennt Dauer und Bildrate beider Videos",
                  [f.get("video") for f in facts] == ["8 s · 10 fps", "3 s · 10 fps"], f"{[f.get('video') for f in facts]}")
            check("US44-03 das längere ist hervorgehoben",
                  ["dp-top" in next(c for n, _, c in r if n == "video") for r in rows] == [True, False])
            check("US44-04 weitere Angaben: Codec, Bitrate und Ordner beider Videos",
                  all(f.get("codec") == "H.264" and "bit/s" in f.get("bitrate", "") for f in facts)
                  and [f.get("folder") for f in facts] == ["us44/Ferien", "us44/Auswahl"], f"{facts}")
        finally:
            await config_manager.set("video.thumbnail_enabled", frames_before)


async def test_us45_late_upload_answer():
    """US-45: Immich answers an upload only after the file is on its disk —
    for a video of 4.7 GB on a busy NAS later than MediaAssistant waited
    (live 2026-12-17, MA-2026-95430, a kept duplicate replacing the asset).
    The job ended in error although Immich had created the asset, and every
    retry sent the whole file again and failed the same way."""
    print("\n-- US-45: Immich antwortet beim Upload zu spaet --")
    from datetime import datetime
    import fileops
    import immich_client as ic
    from config import config_manager
    from PIL import Image
    from pipeline import reset_job_for_retry, run_pipeline
    from test_support.invariants import check_no_file_lost
    from test_support.late_immich import LateImmich
    started = datetime.now()
    upstream = await config_manager.get("immich.url")
    saved = {n: getattr(fileops, n, None) for n in ("LATE_UPLOAD_WAIT_S", "LATE_UPLOAD_POLL_S")}
    answer_sec = ic.UPLOAD_ANSWER_SEC

    def brief(ia08):
        return str({k: v for k, v in ia08.items() if k != "traceback"})
    async with RerunStage():
        set_id = await e2e_set("us45", target_mode="immich", write_mode="sidecar")
        os.makedirs(f"{INBOX}/us45/Film", exist_ok=True)
        path_a = f"{INBOX}/us45/__e2e_us45a_{TS}.jpg"
        path_b = f"{INBOX}/us45/Film/__e2e_us45b_{TS}.jpg"
        path_c = f"{INBOX}/us45/__e2e_us45c_{TS}.jpg"
        CLEANUP_FILES.extend([path_a, path_b, path_c])
        make_unique_jpg(path_a)
        with Image.open(path_a) as img:
            img.save(path_b, "JPEG", quality=97)
        make_unique_jpg(path_c)
        ai = replaced_step("IA-05", ai_stand_in())
        try:
            ic.UPLOAD_ANSWER_SEC = 1
            fileops.LATE_UPLOAD_POLL_S = 0.5
            with ai:
                # A: the live case. A kept duplicate replaces the asset in Immich,
                # and the attempt gives up (the code before 3.11.6, or Immich
                # slower than the longest wait). Immich has the file all the same.
                first = await get_job(await create_and_run_job(os.path.basename(path_a), path_a, set_id=set_id))
                old_asset = first.immich_asset_id
                CLEANUP_ASSETS.append(old_asset)
                dup = await get_job(await create_and_run_job(os.path.basename(path_b), path_b, set_id=set_id))
                check("US45-01 Vorbereitung: Original in Immich, das bessere Bild ist sein Duplikat",
                      first.status in ("done", "review") and old_asset and dup.status == "duplicate",
                      f"{first.status} {dup.status}")
                await ma_form("/api/duplicates/keep", {"keep_key": dup.debug_key, "group_key": first.debug_key})
                fileops.LATE_UPLOAD_WAIT_S = 0
                async with LateImmich(upstream, delay=4) as late, ConfigStage(immich__url=late.url):
                    await run_pipeline(dup.id)
                    job = await get_job(dup.id)
                    failed_path = job.original_path or ""
                    CLEANUP_FILES.append(failed_path)
                    with open(failed_path, "rb") as f:
                        arrived = await ic.find_asset_by_checksum(immich_checksum(f.read()))
                    if arrived:
                        CLEANUP_ASSETS.append(arrived["id"])
                    check("US45-02 aufgegeben: Job auf Fehler, seine Datei da, das alte Bild bleibt, das neue ist trotzdem in Immich",
                          job.status == "error" and "/error/" in failed_path and arrived and arrived["id"] != old_asset
                          and await ic.get_asset_state(old_asset) == ic.ASSET_PRESENT, f"{job.status} {failed_path} {arrived}")
                    check("US45-03 die Meldung sagt, was los ist",
                          "Immich hat den Upload nicht beantwortet" in (job.error_message or ""), (job.error_message or "")[:200])
                    ok = await reset_job_for_retry(dup.id)
                    await run_pipeline(dup.id)
                job = await get_job(dup.id)
                ia08 = (job.step_result or {}).get("IA-08") or {}
                check("US45-04 Retry: Immich erkennt den Inhalt an der Prüfsumme und antwortet sofort, kein Fehler mehr",
                      ok and job.status in ("done", "review") and ia08.get("status") != "error",
                      f"{job.status} {(job.error_message or '')[:200]}")
                check("US45-05 es ist das Bild des ersten Versuchs, es gehört dem Job, das alte liegt im Papierkorb von Immich",
                      arrived and job.immich_asset_id == arrived["id"] and ia08.get("immich_owned") is True
                      and await ic.get_asset_state(old_asset) == ic.ASSET_TRASHED, brief(ia08))
                check("US45-06 nichts mehr in error/", not os.path.exists(failed_path), failed_path)
                res = await check_no_file_lost([job.id])
                check("US45-07 Invariante: keine Datei verloren", res.ok, res.summary())

                # B: MediaAssistant waits until Immich has the file.
                fileops.LATE_UPLOAD_WAIT_S = 60
                async with LateImmich(upstream, delay=4) as late, ConfigStage(immich__url=late.url):
                    job = await get_job(await create_and_run_job(os.path.basename(path_c), path_c, set_id=set_id))
                if job.immich_asset_id:
                    CLEANUP_ASSETS.append(job.immich_asset_id)
                ia08 = (job.step_result or {}).get("IA-08") or {}
                check("US45-08 Antwort zu spät: MediaAssistant wartet, der Job ist fertig",
                      job.status in ("done", "review") and not job.error_message
                      and (job.target_path or "").startswith("immich:"),
                      f"{job.status} {job.target_path} {(job.error_message or '')[:200]}")
                check("US45-09 neu angelegt, gehört dem Job, genau einmal übertragen",
                      ia08.get("immich_status") == "created" and ia08.get("immich_owned") is True
                      and len(late.uploads) == 1, f"{late.uploads} {brief(ia08)}")
                check("US45-10 das Systemlog sagt, worauf gewartet wird",
                      any("Immich speichert die Datei noch" in m for m in await _log_messages(job.debug_key, started)))
                res = await check_no_file_lost([job.id])
                check("US45-11 Invariante: keine Datei verloren", res.ok, res.summary())
        finally:
            ic.UPLOAD_ANSWER_SEC = answer_sec
            for name, value in saved.items():
                if value is not None:
                    setattr(fileops, name, value)


def immich_checksum(content: bytes) -> str:
    """The checksum Immich keeps of this content (SHA-1, base64)."""
    import base64
    import hashlib
    return base64.b64encode(hashlib.sha1(content).digest()).decode()


async def _last_log_id():
    from database import async_session
    from models import SystemLog
    from sqlalchemy import func, select
    async with async_session() as s:
        return (await s.execute(select(func.max(SystemLog.id)))).scalar() or 0


async def test_us24_immich_down():
    print("\n-- US-24: Immich nicht erreichbar --")
    await service_story("US24", "Immich", ConfigStage(immich__url="http://127.0.0.1:9"),
                        "immich_unreachable", module="IA-08", use_immich=True)


async def test_us25_geocoding_unusable():
    print("\n-- US-25: Geocoding antwortet, aber unbrauchbar --")
    # The app itself answers 404 on every Nominatim path: reachable, unusable.
    await service_story("US25", "Geocoding", ConfigStage(geo__provider="nominatim",
                                                         geo__url="http://localhost:8000/__kein_geocoder"),
                        "geo_unreachable", module="IA-03", gps=(46.3127, 7.9883))


# ══════════════════════════════════════════════════════════════
# US-26 / US-27: a drive the pipeline works on is not mounted
# Inside a container a missing drive shows as its empty mount point. The
# stories' roots lie outside /app/data (the database's own volume is
# never checked); "unmounting" moves the content aside and leaves the
# empty folder, "mounting" puts it back.
# ══════════════════════════════════════════════════════════════
STORAGE_ROOT = f"/var/tmp/__e2e_storage_{TS}"


def unmount(path):
    os.rename(path, path + ".nas")
    os.mkdir(path)


def mount(path):
    shutil.rmtree(path)  # the mount point, empty unless something wrote onto the wrong disk
    os.rename(path + ".nas", path)


async def wait_settled(job_id, timeout=120):
    """The job's run is over (whoever claimed it: the story or the app's worker)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = await get_job(job_id)
        if job.status != "processing":
            return job
        await asyncio.sleep(0.5)
    return await get_job(job_id)


async def storage_story(tag, root, job_id, *, path, nothing_written_to=None):
    """Job `job_id` (queued, file at `path`) runs while `root` is unmounted, then the drive is back."""
    from pipeline import run_pipeline
    unmount(root)
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    await run_pipeline(job_id)
    job = await wait_settled(job_id)
    state = await pause_state()
    check(f"{tag}-02 Pipeline auto-pausiert (storage_unreachable)",
          bool(state["paused"]) and state["auto_paused_reason"] == "storage_unreachable", str(state))
    check(f"{tag}-03 Grund nennt den Ordner", root in (state["auto_paused_detail"] or ""),
          state["auto_paused_detail"])
    check(f"{tag}-04 Job wartet in der Warteschlange (kein Fehler)",
          job.status == "queued" and not job.error_message, f"status={job.status} msg={job.error_message}")
    check(f"{tag}-05 Datei liegt noch am Ort (nicht in error/)",
          os.path.exists(path if nothing_written_to else root + ".nas" + path[len(root):])
          and "/error/" not in (job.original_path or ""), job.original_path)
    if nothing_written_to:
        check(f"{tag}-06 nichts auf die falsche Platte geschrieben", os.listdir(nothing_written_to) == [],
              str(os.listdir(nothing_written_to)))
    current = {r.module: r for r in await runs_of(job_id) if r.status != "superseded"}
    check(f"{tag}-07 kein Modul mit Fehler", not any(r.status == "error" for r in current.values()),
          str({m: r.status for m, r in current.items()}))
    mount(root)
    check(f"{tag}-08 Pipeline läuft wieder (Health-Watcher)", await wait_resumed(), str(await pause_state()))
    done = await wait_done([job_id], timeout=300)
    job = await get_job(job_id)
    if job.target_path and not job.target_path.startswith("immich:"):
        CLEANUP_FILES.append(job.target_path)
    check(f"{tag}-09 Job danach fertig", done and job.status == "done", f"status={job.status} msg={job.error_message}")
    return job


async def test_us26_library_drive_missing():
    print("\n-- US-26: Laufwerk der Ablage nicht eingebunden --")
    base = f"{STORAGE_ROOT}/us26/lib"
    set_id = await e2e_set("us26", target_mode="library", write_mode="direct", base=base)
    found = await saved_pause()
    try:
        first = f"{INBOX}/__e2e_us26a_{TS}.jpg"
        make_unique_jpg(first)
        CLEANUP_FILES.append(first)
        a = await get_job(await create_and_run_job(os.path.basename(first), first, use_immich=False,
                                                   set_id=set_id))
        if a.target_path:
            CLEANUP_FILES.append(a.target_path)
        check("US26-01 erste Datei in der Ablage", a.status == "done" and (a.target_path or "").startswith(base + "/"),
              f"status={a.status} target={a.target_path}")
        second = f"{INBOX}/__e2e_us26b_{TS}.jpg"
        make_unique_jpg(second)
        CLEANUP_FILES.append(second)
        b = await queued_job(set_id, second, f"E2E-{TS}-{next(_JOB_NO):04d}")
        job = await storage_story("US26", base, b, path=second, nothing_written_to=base)
        check("US26-10 Datei auf dem Laufwerk abgelegt",
              (job.target_path or "").startswith(base + "/") and os.path.isfile(job.target_path), job.target_path)
        check("US26-11 Markierung liegt auf dem Laufwerk", os.path.isfile(f"{base}/.mediaassistant"))
    finally:
        await restore_pause(found)


async def test_us27_inbox_drive_missing():
    print("\n-- US-27: Laufwerk des Eingangs nicht eingebunden --")
    from database import async_session
    from models import InboxDirectory
    inbox = f"{STORAGE_ROOT}/us27/inbox"
    os.makedirs(inbox, exist_ok=True)
    set_id = await e2e_set("us27", target_mode="library", write_mode="direct")
    async with async_session() as s:
        s.add(InboxDirectory(set_id=set_id, path=inbox, label=f"E2E-US27-{TS}", active=False))
        await s.commit()
    found = await saved_pause()
    try:
        first = f"{inbox}/__e2e_us27a_{TS}.jpg"
        make_unique_jpg(first)
        a = await get_job(await create_and_run_job(os.path.basename(first), first, use_immich=False,
                                                   source_inbox_path=inbox, set_id=set_id))
        if a.target_path:
            CLEANUP_FILES.append(a.target_path)
        check("US27-01 erste Datei verarbeitet, Eingang markiert",
              a.status == "done" and os.path.isfile(f"{inbox}/.mediaassistant"), f"status={a.status}")
        second = f"{inbox}/__e2e_us27b_{TS}.jpg"
        make_unique_jpg(second)
        b = await insert_job(os.path.basename(second), second, f"E2E-{TS}-{next(_JOB_NO):04d}", status="queued",
                             use_immich=False, set_id=set_id, source_inbox_path=inbox, file_hash=sha256(second))
        job = await storage_story("US27", inbox, b, path=second)
        check("US27-10 Datei aus dem Eingang abgelegt", not os.path.exists(second)
              and (job.target_path or "").startswith(f"{E2E_ROOT}/lib_us27/"), job.target_path)
    finally:
        await restore_pause(found)


# ══════════════════════════════════════════════════════════════
# US-28: delete the jobs selected in the job log
# Through the app's own API, as the selection bar calls it: the same way as
# "Löschen" on the job page (copies to the set's trash, row stays as
# 'deleted'), jobs being processed and jobs on a missing drive are left
# alone; "Alle Treffer" (the filter) only if the count is still the one
# the user saw.
# ══════════════════════════════════════════════════════════════
MA_URL = "http://localhost:8000"


async def ma_post(path, body=None):
    import httpx
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{MA_URL}{path}", json=body,
                         headers={"Accept": "application/json", "X-Requested-With": "fetch"})
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


async def wait_task(task, timeout=120):
    """The result of the app's maintenance task `task` once it is done."""
    import httpx
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=10) as c:
        while time.monotonic() < deadline:
            data = (await c.get(f"{MA_URL}/api/jobs/cleanup-status")).json()
            if data.get("task") == task and data.get("done"):
                return data
            await asyncio.sleep(0.5)
    return data


async def copy_states(job_id):
    import fileops
    return [(c.kind, c.state, c.trash_location) for c in
            await fileops.copies(job_id, states=("present", "trashed", "missing", "deleted"))]


async def test_us28_delete_selection():
    print("\n-- US-28: Ausgewählte Jobs löschen (Job-Liste) --")
    from datetime import datetime
    base = f"{STORAGE_ROOT}/us28/lib"
    base_d = f"{STORAGE_ROOT}/us28d/lib"
    set_id = await e2e_set("us28", target_mode="library", write_mode="direct", base=base)
    set_d = await e2e_set("us28d", target_mode="library", write_mode="direct", base=base_d)
    found = await saved_pause()
    # Unpaused: the storage problem must show as the pipeline's own pause.
    await restore_pause({k: (False if k == "paused" else "") for k in _PAUSE_KEYS})
    unmounted = False
    try:
        files = {}
        for name, sid in (("a", set_id), ("d", set_d)):
            path = f"{INBOX}/__e2e_us28{name}_{TS}.jpg"
            make_unique_jpg(path)
            CLEANUP_FILES.append(path)
            files[name] = await get_job(await create_and_run_job(os.path.basename(path), path,
                                                                 use_immich=False, set_id=sid))
        a, d = files["a"], files["d"]
        check("US28-01 Vorbereitung: zwei Dateien in der Ablage",
              a.status == "done" and os.path.isfile(a.target_path or "")
              and d.status == "done" and os.path.isfile(d.target_path or ""),
              f"{a.status} {a.target_path} / {d.status} {d.target_path}")
        lost = f"{INBOX}/__e2e_us28b_{TS}.jpg"  # never created: "Datei nicht auffindbar"
        b = await insert_job(os.path.basename(lost), lost, f"E2E-{TS}-{next(_JOB_NO):04d}", status="error",
                             error_message="Datei nicht auffindbar — Retry abgebrochen", set_id=set_id)
        c = await insert_job("__e2e_us28c.jpg", f"{INBOX}/__e2e_us28c_{TS}.jpg", f"E2E-{TS}-{next(_JOB_NO):04d}",
                             status="processing", set_id=set_id, updated_at=datetime.now())
        e = await insert_job("__e2e_us28e.jpg", f"{INBOX}/__e2e_us28e_{TS}.jpg", f"E2E-{TS}-{next(_JOB_NO):04d}",
                             status="deleted", error_message="Vom Benutzer gelöscht.", set_id=set_id)
        b, c, e = await get_job(b), await get_job(c), await get_job(e)

        unmount(base_d)
        unmounted = True
        status, body = await ma_post(f"/api/job/{d.debug_key}/delete")
        d_now = await get_job(d.id)
        check("US28-02 Job-Seite: Löschen auf fehlendem Laufwerk abgelehnt (409), Job unverändert",
              status == 409 and d_now.status == "done", f"{status} {body} status={d_now.status}")

        keys = [a.debug_key, b.debug_key, c.debug_key, d.debug_key, e.debug_key]
        status, body = await ma_post("/api/jobs/delete", {"target": {"kind": "jobs", "keys": keys}})
        check("US28-03 Auswahl löschen gestartet", status == 200 and body.get("task") == "delete_jobs",
              f"{status} {body}")
        data = await wait_task("delete_jobs")
        res = data.get("result") or {}
        check("US28-04 Ergebnis: 2 gelöscht, 1 in Verarbeitung, 1 Laufwerk fehlt, 1 schon gelöscht",
              data.get("done") and not data.get("error") and res.get("deleted") == 2 and res.get("busy") == 1
              and res.get("storage") == 1 and res.get("already") == 1 and res.get("total") == 5,
              f"{data.get('error')} {res}")
        check("US28-05 Ergebnis nennt das fehlende Laufwerk", base_d in (res.get("storage_detail") or ""),
              res.get("storage_detail"))

        a_now = await get_job(a.id)
        states = await copy_states(a.id)
        trashed = [t for k, s, t in states if k == "local" and s == "trashed"]
        check("US28-06 fertiger Job: gelöscht, Datei im Papierkorb des Sets",
              a_now.status == "deleted" and not os.path.exists(a.target_path)
              and len(trashed) == 1 and trashed[0].startswith(f"{base}/.papierkorb/") and os.path.isfile(trashed[0]),
              f"status={a_now.status} copies={states}")
        if trashed:
            CLEANUP_FILES.append(trashed[0])
        check("US28-07 fertiger Job: Zeile bleibt, Meldung sagt was geschah",
              (a_now.error_message or "").startswith("Vom Benutzer gelöscht") and "Papierkorb" in a_now.error_message,
              a_now.error_message)
        b_now = await get_job(b.id)
        check("US28-08 Fehler-Job ohne Datei: gelöscht", b_now.status == "deleted", f"status={b_now.status}")
        c_now = await get_job(c.id)
        check("US28-09 Job in Verarbeitung: nicht angefasst", c_now.status == "processing", f"status={c_now.status}")
        d_now = await get_job(d.id)
        check("US28-10 Job auf fehlendem Laufwerk: nicht angefasst, Exemplar noch registriert",
              d_now.status == "done" and ("local", "present", None) in await copy_states(d.id),
              f"status={d_now.status} copies={await copy_states(d.id)}")
        e_now = await get_job(e.id)
        check("US28-11 schon gelöschter Job: unverändert",
              e_now.status == "deleted" and e_now.error_message == "Vom Benutzer gelöscht.", e_now.error_message)
        state = await pause_state()
        check("US28-12 Pipeline auto-pausiert (storage_unreachable), Grund nennt den Ordner",
              bool(state["paused"]) and state["auto_paused_reason"] == "storage_unreachable"
              and base_d in (state["auto_paused_detail"] or ""), str(state))
        mount(base_d)
        unmounted = False
        check("US28-13 Datei auf dem Laufwerk unversehrt", os.path.isfile(d.target_path), d.target_path)

        # "Alle Treffer": the filter, guarded by the count the user saw
        q = f"__e2e_us28q_{TS}"
        q_ids = [await insert_job(f"{q}_{n}.jpg", f"{INBOX}/{q}_{n}.jpg", f"E2E-{TS}-{next(_JOB_NO):04d}",
                                  status="error", error_message="Datei nicht auffindbar — Retry abgebrochen",
                                  set_id=set_id) for n in (1, 2)]
        target = {"kind": "query", "status": "error", "q": q}
        status, body = await ma_post("/api/jobs/delete", {"target": target, "expected": 1})
        still = [(await get_job(j)).status for j in q_ids]
        check("US28-14 Alle Treffer: geänderte Trefferzahl abgelehnt (409), nichts gelöscht",
              status == 409 and still == ["error", "error"], f"{status} {body} {still}")
        status, body = await ma_post("/api/jobs/delete", {"target": target, "expected": 2})
        data = await wait_task("delete_jobs")
        still = [(await get_job(j)).status for j in q_ids]
        check("US28-15 Alle Treffer: beide gelöscht",
              status == 200 and (data.get("result") or {}).get("deleted") == 2 and still == ["deleted", "deleted"],
              f"{status} {data.get('result')} {still}")
        async with __import__("database").async_session() as s:
            from models import SystemLog
            from sqlalchemy import select
            msgs = (await s.execute(select(SystemLog.message).where(
                SystemLog.message.like("Auswahl löschen%")).order_by(SystemLog.id.desc()).limit(4))).scalars().all()
        check("US28-16 Systemlog: vor und nach dem Löschen", any("werden gelöscht" in m for m in msgs)
              and any("beendet" in m for m in msgs), str(msgs))
    finally:
        if unmounted:
            mount(base_d)
        await restore_pause(found)


# ══════════════════════════════════════════════════════════════
# US-29: acknowledge errors
# An acknowledged error leaves the dashboard and the "Fehler" filter (it is
# listed under "Quittiert"), the job itself stays as it is; once the job
# runs again and fails, the error is back.
# ══════════════════════════════════════════════════════════════
async def ma_get(path):
    import httpx
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{MA_URL}{path}", headers={"Accept": "application/json"})
    return r.status_code, r.text


async def dashboard_errors():
    status, text = await ma_get("/api/dashboard")
    import json
    return json.loads(text)["stats"]["errors"] if status == 200 else None


async def listed(status, q):
    """Debug keys the job log lists for a status filter and search."""
    import re
    from urllib.parse import quote
    _, html = await ma_get(f"/logs?tab=jobs&status={status}&q={quote(q)}")
    return set(re.findall(r'data-key="([^"]+)"', html))


async def test_us29_acknowledge_errors():
    print("\n-- US-29: Fehler quittieren --")
    q = f"__e2e_us29_{TS}"
    message = "Datei nicht auffindbar — Retry abgebrochen"
    errs = []
    for n in (1, 2, 3):
        errs.append(await get_job(await insert_job(f"{q}_{n}.jpg", f"{INBOX}/{q}_{n}.jpg",
                                                   f"E2E-{TS}-{next(_JOB_NO):04d}", status="error",
                                                   error_message=message)))
    done = await get_job(await insert_job(f"{q}_done.jpg", f"{INBOX}/{q}_done.jpg",
                                          f"E2E-{TS}-{next(_JOB_NO):04d}", status="done"))
    e1, e2, e3 = errs
    before = await dashboard_errors()
    check("US29-01 Vorbereitung: drei Fehler im Filter „Fehler“",
          await listed("error", q) == {e.debug_key for e in errs}, str(await listed("error", q)))

    status, body = await ma_post("/api/jobs/acknowledge",
                                 {"target": {"kind": "jobs", "keys": [e1.debug_key, e2.debug_key, done.debug_key]}})
    check("US29-02 Auswahl quittiert: 2 Fehler, der fertige Job zählt nicht",
          status == 200 and body.get("changed") == 2 and body.get("skipped") == 1, f"{status} {body}")
    after = await dashboard_errors()
    check("US29-03 Dashboard zählt 2 Fehler weniger", after == before - 2, f"{before} -> {after}")
    check("US29-04 Filter „Fehler“ zeigt nur den offenen", await listed("error", q) == {e3.debug_key},
          str(await listed("error", q)))
    check("US29-05 Filter „Quittiert“ zeigt die quittierten",
          await listed("acknowledged", q) == {e1.debug_key, e2.debug_key}, str(await listed("acknowledged", q)))
    e1_now = await get_job(e1.id)
    check("US29-06 Job selbst unverändert (Status, Meldung, Zeitpunkt), Quittung vermerkt",
          e1_now.status == "error" and e1_now.error_message == message and e1_now.updated_at == e1.updated_at
          and e1_now.error_acknowledged_at is not None,
          f"{e1_now.status} {e1_now.updated_at} vs {e1.updated_at} ack={e1_now.error_acknowledged_at}")

    target = {"kind": "query", "status": "error", "q": q}
    status, body = await ma_post("/api/jobs/acknowledge", {"target": target, "expected": 3})
    check("US29-07 Alle Treffer: geänderte Trefferzahl abgelehnt (409)",
          status == 409 and body.get("error") == "changed", f"{status} {body}")
    status, body = await ma_post("/api/jobs/acknowledge", {"target": target, "expected": 1})
    check("US29-08 Alle Treffer quittiert", status == 200 and body.get("changed") == 1 and not await listed("error", q),
          f"{status} {body}")

    status, body = await ma_post("/api/jobs/acknowledge",
                                 {"target": {"kind": "jobs", "keys": [e1.debug_key]}, "undo": True})
    check("US29-09 Quittung aufgehoben: wieder unter „Fehler“",
          status == 200 and body.get("changed") == 1 and await listed("error", q) == {e1.debug_key},
          f"{status} {body} {await listed('error', q)}")

    _, page = await ma_get(f"/logs/job/{e3.debug_key}")
    check("US29-10 Job-Seite eines quittierten Fehlers: Quittung aufheben angeboten",
          f'/api/job/{e3.debug_key}/acknowledge' in page and 'name="undo"' in page)
    import httpx
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{MA_URL}/api/job/{e3.debug_key}/acknowledge", data={"undo": "1"},
                         headers={"Accept": "application/json"})
    check("US29-11 Job-Seite: Quittung aufheben", r.status_code == 200 and (await get_job(e3.id)).error_acknowledged_at is None,
          f"{r.status_code} {r.text[:200]}")
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{MA_URL}/api/job/{e3.debug_key}/acknowledge", headers={"Accept": "application/json"})
    check("US29-12 Job-Seite: quittieren", r.status_code == 200 and (await get_job(e3.id)).error_acknowledged_at is not None,
          f"{r.status_code} {r.text[:200]}")

    # Runs again and fails again (the file is still gone): the error is back
    status, body = await ma_post(f"/api/job/{e2.debug_key}/retry")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        e2_now = await get_job(e2.id)
        if e2_now.status == "error" and e2_now.error_acknowledged_at is None:
            break
        await asyncio.sleep(0.5)
    check("US29-13 erneut gescheitert: Fehler wieder offen",
          e2_now.status == "error" and e2_now.error_acknowledged_at is None
          and e2.debug_key in await listed("error", q), f"{status} {e2_now.status} ack={e2_now.error_acknowledged_at}")


# ══════════════════════════════════════════════════════════════
# US-30: language of the content (content_language.py, issue #56)
# Real AI and real geocoding. A photo from Giessen (DE) in Swiss German —
# no "ß" anywhere —, then the language switched to English and a photo
# from Bern: English groups, places, sentence and AI tags. The first job
# keeps its German tags until processed again: it counts as outdated and
# "Tags in Gruppen umstellen" lists it.
# ══════════════════════════════════════════════════════════════
async def test_us30_content_language():
    print("\n-- US-30: Sprache der Inhalte (Deutsch Schweiz, dann Englisch) --")
    import content_language as cl
    import job_view
    import tag_groups_migration as tgm
    from config import config_manager
    from immich_client import list_tags
    from pipeline import rerun as rerun_plan
    if not TG_TAGS_BEFORE:
        TG_TAGS_BEFORE.update(t.get("value") for t in await list_tags())
    before = await config_manager.get(cl.CONFIG_KEY)
    de, en = cl.get("de-CH"), cl.get("en")
    # The built-in prompt: a stored one without {language} (dev and live keep
    # an old copy of the default) stays in its language, as it should.
    async with RerunStage(), ConfigStage(ai__prompt=""):
        set_id = await tg_set("us30", groups=True)
        try:
            await config_manager.set(cl.CONFIG_KEY, "de-CH")
            first = f"{INBOX}/__e2e_us30a_{TS}.jpg"
            make_unique_jpg(first)
            add_gps(first, 50.5841, 8.6784)  # Giessen
            CLEANUP_FILES.append(first)
            j1 = await get_job(await create_and_run_job(os.path.basename(first), first, use_immich=True,
                                                        set_id=set_id))
            if j1.immich_asset_id:
                CLEANUP_ASSETS.append(j1.immich_asset_id)
            check("US30-01 Deutsch (Schweiz): Job fertig, Asset in Immich", j1.status == "done" and bool(j1.immich_asset_id),
                  f"{j1.status} {j1.error_message}")
            sr = j1.step_result or {}
            tags1 = await get_immich_tags(j1.immich_asset_id) if j1.immich_asset_id else []
            ai1 = sr.get("IA-05") or {}
            text1 = [*tags1, (sr.get("IA-07") or {}).get("description_written") or "", ai1.get("description") or "",
                     ai1.get("source") or "", *(ai1.get("tags") or []), *(str(v) for v in (sr.get("IA-03") or {}).values())]
            check("US30-02 Ort als 03 Orte/Deutschland/Giessen (Nominatim sagt Gießen)",
                  any(t.startswith("03 Orte/Deutschland/Giessen") for t in tags1), f"{tags1}")
            check("US30-03 nirgends ein ß: Tags, KI-Ergebnis, Ort, Beschreibung",
                  not [t for t in text1 if "ß" in t], f"{[t for t in text1 if 'ß' in t]}")
            check("US30-04 Satz zum Ort auf Deutsch, Gruppen-Wurzeln deutsch",
                  "Aufgenommen in" in ((sr.get("IA-07") or {}).get("description_written") or "")
                  and all(t.split("/")[0] in de.roots for t in tags1 if "/" in t), f"{tags1}")

            await config_manager.set(cl.CONFIG_KEY, "en")
            second = f"{INBOX}/__e2e_us30b_{TS}.jpg"
            make_unique_jpg(second)
            add_gps(second)  # Bern
            CLEANUP_FILES.append(second)
            j2 = await get_job(await create_and_run_job(os.path.basename(second), second, use_immich=True,
                                                        set_id=set_id))
            if j2.immich_asset_id:
                CLEANUP_ASSETS.append(j2.immich_asset_id)
            check("US30-05 Englisch: Job fertig, Asset in Immich", j2.status == "done" and bool(j2.immich_asset_id),
                  f"{j2.status} {j2.error_message}")
            sr2 = j2.step_result or {}
            tags2 = await get_immich_tags(j2.immich_asset_id) if j2.immich_asset_id else []
            check("US30-06 englische Gruppen: 01 Category, 02 Source, 03 Places/Switzerland/Bern",
                  any(t.startswith("01 Category/") for t in tags2) and any(t.startswith("02 Source/") for t in tags2)
                  and any(t.startswith("03 Places/Switzerland/Bern") for t in tags2), f"{tags2}")
            check("US30-07 keine deutsche Gruppe am neuen Asset",
                  not [t for t in tags2 if t.split("/")[0] in de.roots], f"{tags2}")
            ai2 = sr2.get("IA-05") or {}
            german = [t for t in [*(ai2.get("tags") or []), ai2.get("description") or ""] if set(t) & set("äöüÄÖÜß")]
            check("US30-08 KI auf Englisch: Tags da, keine deutschen Umlaute, Satz „Taken in …“",
                  bool(ai2.get("tags")) and not german
                  and "Taken in" in ((sr2.get("IA-07") or {}).get("description_written") or ""),
                  f"{ai2.get('tags')} {german} {(sr2.get('IA-07') or {}).get('description_written')}")
            rows = (await job_view.job_runs([j1.id]))[j1.id]
            stale = (await rerun_plan.stale_modules([j1], {j1.id: rows}))[j1.id]
            check("US30-09 der deutsche Job bleibt, wie er ist, gilt aber als veraltet (IA-03, IA-05, IA-07, IA-08)",
                  {"IA-03", "IA-05", "IA-07", "IA-08"} <= stale and not stale & {"IA-01", "IA-02"}
                  and sorted(await get_immich_tags(j1.immich_asset_id)) == sorted(tags1), f"{sorted(stale)}")
            overview = await tgm.job_overview(set_id)
            check("US30-10 „Tags in Gruppen umstellen“ führt den deutschen Job, nicht den englischen",
                  j1.debug_key in overview.get("to_convert", []) and j2.debug_key not in overview.get("to_convert", []),
                  f"{overview.get('to_convert')}")
            for ai in (ai1, ai2):
                TG_FLAT.extend(t for t in (ai.get("tags") or []) if t not in TG_TAGS_BEFORE)
        finally:
            await config_manager.set(cl.CONFIG_KEY, before if before is not None else "")


async def main():
    from config import config_manager
    from immich_client import get_immich_config

    print("=" * 60)
    print("  E2E User-Story Tests -- Release-Gate")
    print("=" * 60)

    immich_url, immich_key = await get_immich_config()
    if not immich_url or not immich_key:
        print("\nFATAL: Immich nicht konfiguriert -- E2E-Tests brauchen Immich!")
        sys.exit(1)
    print(f"Immich: {immich_url}")

    # Sicherstellen dass Filewatcher nicht dazwischenfunkt (die Testdateien
    # liegen ausserdem in E2E_ROOT, das kein Eingang ist)
    was_enabled = await config_manager.is_module_enabled("filewatcher")
    await config_manager.set_module_enabled("filewatcher", False)
    os.makedirs(INBOX, exist_ok=True)

    tests = [
        test_us1_inbox_to_immich,
        test_us2_inbox_to_local,
        test_us3_poller_handy_upload,
        test_us4_poller_skips_own,
        test_us5_duplicate_keep,
        test_us6_shared_asset_keep,
        test_us7_batch_clean,
        test_us8_not_duplicate,
        test_us9_retry_after_error,
        test_us10_folder_tags_album,
        test_us11_phash_duplicate,
        test_us12_keep_with_tag_merge,
        test_us13_batch_clean_all,
        test_us14_batch_clean_page,
        test_us15_rerun_geocoding_immich,
        test_us16_rerun_immich_work_copy,
        test_us17_rerun_library_city,
        test_us18_parallel_and_crash,
        test_us19_limits,
        test_us20_no_double_run,
        test_us21_tag_groups,
        test_us22_tag_groups_rerun,
        test_us23_ai_model_missing,
        test_us31_ai_failover,
        test_us32_model_that_thinks,
        test_us33_place_name_into_tree,
        test_us34_orphan_found_again,
        test_us35_damaged_tags,
        test_us36_delete_group,
        test_us37_database_busy,
        test_us38_reread_file_of_error_job,
        test_us39_recommend_only_with_file,
        test_us40_buttons_in_background,
        test_us41_unwritable_videos,
        test_us42_shared_donor_file,
        test_us43_old_archive,
        test_us49_take_from_archive,
        test_us44_tile_facts,
        test_us45_late_upload_answer,
        test_us46_word_is_no_place,
        test_us47_hung_after_own_move,
        test_us48_same_file_at_once,
        test_us24_immich_down,
        test_us25_geocoding_unusable,
        test_us26_library_drive_missing,
        test_us27_inbox_drive_missing,
        test_us28_delete_selection,
        test_us29_acknowledge_errors,
        test_us30_content_language,
    ]
    wanted = [a.lower() for a in sys.argv[1:]]
    if wanted:
        tests = [t for t in tests if any(t.__name__.startswith(f"test_{w}_") for w in wanted)]
    try:
        for test_fn in tests:
            try:
                await test_fn()
            except Exception as exc:
                FAIL.append(f"{test_fn.__name__} CRASHED: {exc}")
                print(f"  FAIL  {test_fn.__name__} CRASHED: {exc}")
    finally:
        await config_manager.set_module_enabled("filewatcher", was_enabled)
        await restore_set_folder_tags()
        await cleanup()
        await cleanup_tag_group_stories()
        await cleanup_rerun_stories()

    # Summary
    print("\n" + "=" * 60)
    total = len(PASS) + len(FAIL)
    print(f"  {len(PASS)}/{total} PASS, {len(FAIL)}/{total} FAIL")
    if FAIL:
        print(f"\n  FAILED:")
        for f in FAIL:
            print(f"    FAIL: {f}")
    print("=" * 60)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    asyncio.run(main())
