"""Old archive (archive_check.py, routers/archive.py) against the real dev Immich.

An archive below /archive (created in the container when it is not mounted,
removed again afterwards) with pictures whose content is in Immich, only in
its trash, not there; another name for the same content; empty, system and
other files; a link; Synology folders; a folder with MediaAssistant's marker.

  P  page and folder chooser, refusals (outside, link out, marker, nothing checked)
  C  check over HTTP: findings, skipped files, second check reads nothing again
  D  delete over HTTP: count changed → refused; Immich asked again; changed file
     and asset gone from Immich stay; thumbnails and empty folders go; ledger
     and system log per file; root and other files untouched
  G  diagnostics: summary read only, ?task=archive, no route that writes;
     the page's routes are not reachable with the token alone
  F  fileops refuses a file in a folder of MediaAssistant
  X  cancel a check in the middle: result kept as cancelled, rows of earlier files stay

    docker exec mediaassistant-dev python /app/test_archive.py [P C D G F X]
"""

import asyncio
import os
import random
import secrets
import shutil
import sys
import time
import uuid
from datetime import datetime

import httpx
from PIL import Image
from sqlalchemy import delete, select

import archive_check
import auth
import fileops
import immich_client as ic
from config import config_manager
from database import async_session
from models import ArchiveFile, FileOp, MaintenanceResult, SystemLog
from routers.diagnostics import token_hash
from test_support.actions import post_form, settle

APP = "http://localhost:8000"
TS = int(time.time())
ROOT = archive_check.ARCHIVE_ROOT
NAME = f"__ma_test_archive_{TS}"
BASE = f"{ROOT}/{NAME}"
TOKEN = secrets.token_urlsafe(32)
PASS, FAIL = [], []


def report(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'✅ PASS' if ok else '❌ FAIL'}  {name}" + (f" — {detail}" if detail else ""))


def jpeg(path: str) -> str:
    """Random pixels: new to Immich on every run."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rnd = random.Random()
    img = Image.new("RGB", (64, 48))
    img.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(64 * 48)])
    img.save(path, "JPEG", quality=90)
    return path


def rel(path: str) -> str:
    return os.path.relpath(path, ROOT)


async def last(kind: str) -> dict:
    return (await archive_check.last_results()).get(kind) or {}


async def ledger_since(op_id: int) -> list:
    async with async_session() as s:
        return (await s.execute(select(FileOp).where(FileOp.id > op_id, FileOp.src_kind == "archive")
                                .order_by(FileOp.id))).scalars().all()


async def logs_since(log_id: int) -> list[str]:
    async with async_session() as s:
        return [m for (m,) in (await s.execute(select(SystemLog.message).where(SystemLog.id > log_id)))]


async def max_ids() -> tuple[int, int]:
    from sqlalchemy import func
    async with async_session() as s:
        op = (await s.execute(select(func.max(FileOp.id)))).scalar() or 0
        log = (await s.execute(select(func.max(SystemLog.id)))).scalar() or 0
    return op, log


class Story:
    def __init__(self):
        self.assets: list[str] = []
        self.f = {}

    async def upload(self, path: str) -> str:
        res = await ic.upload_asset(path)
        self.assets.append(res["id"])
        return res["id"]

    async def build(self):
        f = self.f
        f["a"] = jpeg(f"{BASE}/Ferien/a.jpg")
        f["copy"] = f"{BASE}/Ferien/Kopie unter anderem Namen.JPG"
        shutil.copy2(f["a"], f["copy"])
        f["b"] = jpeg(f"{BASE}/Ferien/b.jpg")
        f["c"] = jpeg(f"{BASE}/Ferien/c.jpg")
        f["d"] = jpeg(f"{BASE}/Ferien/d.jpg")
        f["e"] = jpeg(f"{BASE}/Leer danach/e.jpg")
        f["g"] = jpeg(f"{BASE}/Unterordner/g.jpg")
        f["managed"] = jpeg(f"{BASE}/Eingang/f.jpg")
        open(f"{BASE}/Eingang/.mediaassistant", "w").close()
        f["sys"] = jpeg(f"{BASE}/@eaDir/x.jpg")
        f["thumbs"] = jpeg(f"{BASE}/Ferien/@eaDir/a.jpg/SYNOPHOTO_THUMB_M.jpg")
        os.makedirs(f"{BASE}/Leer danach/@eaDir", exist_ok=True)
        f["txt"] = f"{BASE}/Ferien/notiz.txt"
        with open(f["txt"], "w") as fh:
            fh.write("keine Bilddatei")
        f["junk"] = f"{BASE}/Ferien/Thumbs.db"
        with open(f["junk"], "wb") as fh:
            fh.write(b"\0" * 10)
        f["empty"] = f"{BASE}/Ferien/leer.jpg"
        open(f["empty"], "w").close()
        f["link"] = f"{BASE}/Ferien/link.jpg"
        os.symlink(f["a"], f["link"])
        os.symlink("/app/data", f"{BASE}/aussen")
        for key in ("a", "d", "e", "g", "managed"):
            self.f[f"{key}_asset"] = await self.upload(f[key])
        self.f["c_asset"] = await self.upload(f["c"])
        await ic.trash_asset(self.f["c_asset"])

    async def cleanup(self):
        for asset_id in self.assets:
            try:
                await ic.delete_asset(asset_id, force=True)
            except Exception as exc:
                print(f"  cleanup: Asset {asset_id}: {exc}")


async def part_p(c: httpx.AsyncClient, st: Story):
    print("\n-- P: Seite, Ordnerwahl, Ablehnungen --")
    r = await c.get("/tools/ablage")
    report("P1 Seite lädt", r.status_code == 200 and "ar-folder-title" in r.text, str(r.status_code))
    data = (await c.get("/tools/ablage/api/folders", params={"path": NAME})).json()
    names = {f["name"]: f for f in data["folders"]}
    report("P2 Unterordner ohne Synology-Ordner und Links",
           set(names) == {"Eingang", "Ferien", "Leer danach", "Unterordner"}, str(sorted(names)))
    report("P3 Ordner mit Markierung ist als MediaAssistant-Ordner gekennzeichnet",
           names.get("Eingang", {}).get("managed") is True and names["Ferien"]["managed"] is False)
    for label, folder, code in (("P4 ausserhalb der Ablage", "../app/data", "outside"),
                                ("P5 Link nach draussen", f"{NAME}/aussen", "outside"),
                                ("P6 Ordner mit Markierung", f"{NAME}/Eingang", "managed"),
                                ("P7 Ordner fehlt", f"{NAME}/gibtsnicht", "folder_missing")):
        status, msg = await post_form("/tools/ablage/check", {"folder": folder, "account": "0"})
        report(f"{label} → abgelehnt ({code})", msg.get("msg") == code, str(msg))
    status, msg = await post_form("/tools/ablage/delete", {"folder": NAME, "account": "0", "expected": "1"})
    report("P8 Löschen ohne Prüfung → nichts zu löschen", msg.get("msg") == "nothing_to_delete", str(msg))
    report("P9 Löschen und Prüfen liegen hinter dem Login (nicht ausgenommen wie die Diagnose)",
           not any(p.startswith(prefix) for prefix in auth.EXEMPT_PREFIXES
                   for p in ("/tools/ablage/delete", "/tools/ablage/check", "/tools/ablage/cancel")))


async def part_c(st: Story):
    print("\n-- C: Prüfen --")
    status, msg = await post_form("/tools/ablage/check", {"folder": NAME, "account": "0"})
    report("C1 Prüfung fertig", msg.get("msg") == "check_done", str(msg))
    res = await last("check")
    counts = {k: v["files"] for k, v in (res.get("counts") or {}).items()}
    report("C2 in Immich: a, Kopie unter anderem Namen, d, e, g", counts.get("in_immich") == 5, str(counts))
    report("C3 nur im Papierkorb: c", counts.get("trashed") == 1, str(counts))
    report("C4 nicht in Immich: b", counts.get("missing") == 1, str(counts))
    report("C5 andere Datei (notiz.txt) zählt nur, wird nicht gelesen",
           res.get("other_files") == 1 and res.get("other_bytes") == len("keine Bilddatei"), str(res.get("other_files")))
    report("C6 leere Datei, Thumbs.db, Link übersprungen", res.get("skipped_files") == 3, str(res.get("skipped_files")))
    report("C7 Synology-Ordner und Ordner-Link nicht durchsucht", res.get("skipped_folders") == 4,
           str(res.get("skipped_folders")))
    report("C8 Ordner mit Markierung übersprungen", res.get("managed_folders") == [f"{NAME}/Eingang"],
           str(res.get("managed_folders")))
    async with async_session() as s:
        rows = {r.path: r for r in (await s.execute(
            select(ArchiveFile).where(ArchiveFile.path.like(f"{BASE}/%")))).scalars().all()}
    report("C9 Asset in der Zeile ist das hochgeladene",
           rows.get(st.f["a"]) is not None and rows[st.f["a"]].asset_id == st.f["a_asset"]
           and rows[st.f["copy"]].asset_id == st.f["a_asset"])
    report("C10 nichts aus dem Ordner mit Markierung gelesen", st.f["managed"] not in rows)
    status, msg = await post_form("/tools/ablage/check", {"folder": NAME, "account": "0"})
    res = await last("check")
    report("C11 zweite Prüfung liest nichts neu (gleiche Grösse und Änderungszeit)",
           res.get("reused") == 7 and res.get("read_bytes") == 0, f"reused={res.get('reused')} read={res.get('read_bytes')}")
    async with httpx.AsyncClient(base_url=APP, timeout=60) as c:
        page = (await c.get("/tools/ablage/api/files", params={"folder": NAME, "finding": "in_immich"})).json()
        csv_text = (await c.get("/tools/ablage/export.csv", params={"folder": NAME})).text
    report("C12 Liste: Filter in Immich, Link zum Asset", page["total"] == 5
           and all(f["asset_url"] and f["asset_url"].endswith(f"/photos/{st.f['a_asset']}")
                   for f in page["files"] if f["path"] == "Ferien/a.jpg"), str(page["total"]))
    report("C13 CSV mit allen 7 Dateien", csv_text.count("\n") == 8 and "Ferien/b.jpg" in csv_text,
           str(csv_text.count("\n")))


async def part_d(st: Story):
    print("\n-- D: Löschen --")
    f = st.f
    # Between check and delete: d changes, g's asset leaves Immich for good.
    t = time.time() + 5
    os.utime(f["d"], (t, t))
    await ic.delete_asset(f["g_asset"], force=True)
    st.assets.remove(f["g_asset"])
    for _ in range(30):
        if await ic.get_asset_state(f["g_asset"]) == ic.ASSET_MISSING:
            break
        await asyncio.sleep(1)
    status, msg = await post_form("/tools/ablage/delete", {"folder": NAME, "account": "0", "expected": "4",
                                                           "prune": "1"})
    report("D1 andere Anzahl als gezeigt → abgelehnt, nichts gelöscht",
           msg.get("msg") == "changed" and os.path.exists(f["a"]), str(msg))
    op_before, log_before = await max_ids()
    status, msg = await post_form("/tools/ablage/delete", {"folder": NAME, "account": "0", "expected": "5",
                                                           "prune": "1"})
    report("D2 Löschen fertig: 3 gelöscht, 2 übersprungen",
           msg.get("msg") == "delete_done" and msg.get("deleted") == "3" and msg.get("kept") == "2", str(msg))
    gone = [k for k in ("a", "copy", "e") if not os.path.lexists(f[k])]
    report("D3 a, Kopie und e gelöscht", gone == ["a", "copy", "e"], str(gone))
    stay = [k for k in ("b", "c", "d", "g", "managed", "sys", "txt", "junk", "empty") if os.path.exists(f[k])]
    report("D4 b, c, d (geändert), g (nicht mehr in Immich), Eingang, Synology-Ordner, andere bleiben",
           len(stay) == 9, str(stay))
    report("D5 Link bleibt (nicht gefolgt)", os.path.islink(f["link"]))
    report("D6 Vorschaubilder von a mit entfernt, Ferien bleibt",
           not os.path.exists(f"{BASE}/Ferien/@eaDir/a.jpg") and os.path.isdir(f"{BASE}/Ferien"))
    report("D7 leer gewordener Ordner (mit leerem @eaDir) entfernt, gewählter Ordner bleibt",
           not os.path.exists(f"{BASE}/Leer danach") and os.path.isdir(BASE))
    report("D8 Bild in Immich unverändert da", await ic.get_asset_state(f["a_asset"]) == ic.ASSET_PRESENT)
    ops = await ledger_since(op_before)
    report("D9 Protokoll: je gelöschte Datei eine Zeile purge/archive done mit Asset",
           len(ops) == 3 and all(o.op == "purge" and o.state == "done" and o.job_id is None
                                 and (o.detail or {}).get("immich_asset") for o in ops),
           str([(o.op, o.state, os.path.basename(o.src)) for o in ops]))
    report("D10 Protokoll nennt die Vorschaubilder", any((o.detail or {}).get("thumbnails") for o in ops))
    logs = await logs_since(log_before)
    report("D11 Systemlog vor und nach jeder Datei",
           sum(m.startswith("Alte Ablage Wird endgültig gelöscht") for m in logs) == 3
           and sum(m.startswith("Alte Ablage Endgültig gelöscht") for m in logs) == 3, str(len(logs)))
    report("D12 Systemlog je Paket und am Ende",
           any(m.startswith("Alte Ablage: Paket 1 von 1 wird gelöscht") for m in logs)
           and any(m.startswith("Alte Ablage: Löschen fertig") for m in logs))
    report("D13 Systemlog: leerer Ordner entfernt", any("Leeren Ordner entfernt: Leer danach" in m for m in logs))
    async with async_session() as s:
        rows = {r.path: r for r in (await s.execute(
            select(ArchiveFile).where(ArchiveFile.path.like(f"{BASE}/%")))).scalars().all()}
    report("D14 Zeilen: gelöscht, geändert, nicht mehr in Immich",
           rows[f["a"]].finding == "deleted" and rows[f["d"]].finding == "in_immich"
           and rows[f["d"]].note == "changed" and rows[f["g"]].finding == "missing"
           and rows[f["g"]].note == "gone_from_immich",
           f"{rows[f['d']].finding}/{rows[f['d']].note} {rows[f['g']].finding}/{rows[f['g']].note}")
    res = await last("delete")
    report("D15 Ergebnis gespeichert", res.get("deleted") == 3 and res.get("folders_removed") == 1, str(res)[:200])
    # A new check sees the changed d as a new file: in Immich still (same content).
    status, msg = await post_form("/tools/ablage/check", {"folder": NAME, "account": "0"})
    res = await last("check")
    counts = {k: v["files"] for k, v in (res.get("counts") or {}).items()}
    report("D16 neue Prüfung: Gelöschte verschwinden aus der Liste, d wieder in Immich",
           counts.get("in_immich") == 1 and "deleted" not in counts and res.get("reused") == 3, str(counts))


async def part_g(st: Story):
    print("\n-- G: Diagnose --")
    async with httpx.AsyncClient(base_url=APP, timeout=60) as c:
        h = {"Authorization": f"Bearer {TOKEN}"}
        d = (await c.get("/api/diagnostics", headers=h)).json()
        arch = d.get("archive") or {}
        report("G1 Zusammenfassung in der Diagnose", arch.get("mounted") is True and "check" in arch.get("last", {}),
               str(arch)[:200])
        report("G2 ohne Ordnerlisten im Überblick", "managed_folders" not in arch["last"]["check"]
               and "problems" not in arch["last"]["check"])
        task = (await c.get("/api/diagnostics", headers=h, params={"task": "archive"})).json()["task_results"]
        report("G3 ?task=archive liefert Prüfung und Löschen", {t["key"] for t in task} >= {"archive:check",
                                                                                          "archive:delete"})
        r = await c.post("/api/diagnostics", headers=h)
        report("G4 Diagnose nimmt keine Schreib-Anfrage an", r.status_code in (404, 405), str(r.status_code))
        r = await c.post("/api/diagnostics/archive/delete", headers=h)
        report("G5 kein Löschen unter der Diagnose", r.status_code in (404, 405), str(r.status_code))


async def part_f():
    print("\n-- F: fileops verweigert Ordner von MediaAssistant --")
    path = f"/app/data/__ma_test_archive_{TS}.jpg"
    jpeg(path)
    try:
        st = os.stat(path)
        try:
            await fileops.remove_archive_file(path, size=st.st_size, mtime_ns=st.st_mtime_ns, sha1="x",
                                              asset_id="x", actor="test", reason="test")
            report("F1 Datei in /app/data verweigert", False, "nicht verweigert")
        except fileops.FileOpRefused as exc:
            report("F1 Datei in /app/data verweigert", os.path.exists(path), str(exc))
    finally:
        if os.path.exists(path):
            os.remove(path)


async def part_x(st: Story):
    print("\n-- X: Abbrechen --")
    folder = f"{BASE}/Gross"
    os.makedirs(folder, exist_ok=True)
    for i in range(4):
        with open(f"{folder}/v{i}.mp4", "wb") as fh:
            fh.truncate(60 * 2**20)
    saved = archive_check.READ_CHUNK
    archive_check.READ_CHUNK = 4096
    try:
        action = await archive_check.start_check(f"{NAME}/Gross", 0)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            run = archive_check._run
            if run is not None and run.bytes_done > 0:
                break
            await asyncio.sleep(0.05)
        report("X1 Abbruch angenommen", archive_check.cancel())
        await settle()
    finally:
        archive_check.READ_CHUNK = saved
    res = await last("check")
    report("X2 Ergebnis als abgebrochen gespeichert", res.get("cancelled") is True and res.get("folder") == f"{NAME}/Gross",
           str({k: res.get(k) for k in ('cancelled', 'folder', 'files')}))
    async with async_session() as s:
        n = len((await s.execute(select(ArchiveFile.id).where(
            ArchiveFile.path.like(f"{BASE}/%"), ArchiveFile.path.not_like(f"{BASE}/Gross/%")))).all())
    report("X3 Zeilen der anderen Ordner bleiben (b, c, d, g)", n == 4, str(n))
    report("X4 nichts mehr am Laufen", archive_check._run is None and archive_check.user_actions.held(["archive"]) is None)


async def main() -> int:
    wanted = {a.upper() for a in sys.argv[1:]} or set("PCDGFX")
    print("=" * 60)
    print("Alte Ablage gegen Dev-Immich")
    print("=" * 60)
    created_root = not os.path.isdir(ROOT)
    os.makedirs(BASE, exist_ok=True)
    async with async_session() as s:
        saved = {r.key: (r.task, r.started_at, r.finished_at, r.error, r.result) for r in (await s.execute(
            select(MaintenanceResult).where(MaintenanceResult.task == "archive"))).scalars().all()}
    tokens = await config_manager.get("diagnostics.tokens", None)
    await config_manager.set("diagnostics.tokens", [*(tokens or []), {
        "id": f"test-{TS}", "label": "test_archive", "created": datetime.now().isoformat(timespec="seconds"),
        "hash": token_hash(TOKEN), "active": True}])
    st = Story()
    try:
        ok, detail = await ic.check_connection()
        report("Verbindung zu Immich", ok, detail if not ok else "")
        if not ok:
            return 1
        await st.build()
        async with httpx.AsyncClient(base_url=APP, timeout=60) as c:
            if "P" in wanted:
                await part_p(c, st)
        if "C" in wanted or "D" in wanted or "G" in wanted:
            await part_c(st)
        if "D" in wanted:
            await part_d(st)
        if "G" in wanted:
            await part_g(st)
        if "F" in wanted:
            await part_f()
        if "X" in wanted:
            await part_x(st)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        FAIL.append(f"crashed: {type(exc).__name__}: {exc}")
    finally:
        await settle()
        await st.cleanup()
        await config_manager.set("diagnostics.tokens", tokens if tokens is not None else [])
        async with async_session() as s:
            await s.execute(delete(ArchiveFile).where(ArchiveFile.path.like(f"{BASE}/%")))
            await s.execute(delete(MaintenanceResult).where(MaintenanceResult.task == "archive"))
            for key, (task, started, finished, error, result) in saved.items():
                s.add(MaintenanceResult(key=key, task=task, started_at=started, finished_at=finished,
                                        error=error, result=result))
            await s.commit()
        shutil.rmtree(BASE, ignore_errors=True)
        if created_root and os.path.isdir(ROOT) and not os.listdir(ROOT):
            os.rmdir(ROOT)
    print("\n" + "=" * 60)
    print(f"{len(PASS)} PASS, {len(FAIL)} FAIL")
    for name in FAIL:
        print(f"  FAIL: {name}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
