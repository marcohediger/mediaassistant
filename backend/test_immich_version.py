"""Which Immich answers: version shown, untested major version named, change
of version logged, and the way an asset is changed (PATCH since Immich 3,
PUT before; Immich drops PUT in version 5).

    docker exec mediaassistant-dev python /app/test_immich_version.py [V S L P R]

    V  the version as the real Immich reports it, in the module state
    S  stand-in Immich of a newer major version: named, but nothing stops
    L  first version and every change logged once, nothing without an answer
    P  stand-ins that know only PUT, or only PATCH: the change arrives
    R  real Immich: description, rating and archiving take effect

The stand-ins are small HTTP servers in this process; only this process talks
to them (immich_client._resolve_api_key), the running app keeps its Immich.
"""
import asyncio
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/app")

import httpx
from sqlalchemy import delete, select

import immich_client as ic
from config import config_manager
from database import async_session
from models import SystemLog

passed = failed = 0


def report(name: str, ok: bool, detail: str = "") -> None:
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))


class StandIn:
    """An Immich that only tells its version and takes changes by `methods`."""

    def __init__(self, version: dict | None, methods: tuple[str, ...] = ("PATCH", "PUT")):
        self.calls: list[tuple[str, str, dict]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self, status: int, data=None):
                body = b"" if data is None else json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/api/server/version" and version is not None:
                    return self._answer(200, version)
                if self.path == "/api/users/me":
                    return self._answer(200, {"name": "Stand-in", "email": "stand-in@example.org"})
                if self.path.startswith("/api/assets/"):
                    return self._answer(200, {"id": self.path.rsplit("/", 1)[1], "visibility": "archive"})
                self._answer(404, {"message": f"Cannot GET {self.path}"})

            def _change(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                outer.calls.append((self.command, self.path, body))
                if self.command not in methods:
                    return self._answer(404, {"message": f"Cannot {self.command} {self.path}"})
                if self.path == "/api/assets":
                    return self._answer(204)
                self._answer(200, {"id": self.path.rsplit("/", 1)[1]})

            do_PUT = do_PATCH = _change

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def __enter__(self):
        self._real = ic._resolve_api_key

        async def resolve(api_key_override=None):
            return self.url, api_key_override or "stand-in"

        ic._resolve_api_key = resolve
        return self

    def __exit__(self, *exc):
        ic._resolve_api_key = self._real
        self.server.shutdown()
        self.server.server_close()


def version(major: int, minor: int = 0, patch: int = 0, prerelease=None) -> dict:
    return {"major": major, "minor": minor, "patch": patch, "prerelease": prerelease}


async def module_state() -> dict:
    """The Immich row of the services menu, checked afresh."""
    from i18n import load_lang
    from routers.dashboard import _get_module_status
    rows = await _get_module_status(load_lang("de"), record=False)
    return next(r for r in rows if r["name"] == "immich")


async def logged(after_id: int) -> list[SystemLog]:
    async with async_session() as session:
        return list((await session.execute(
            select(SystemLog).where(SystemLog.id > after_id, SystemLog.source == "immich")
            .order_by(SystemLog.id))).scalars())


async def last_log_id() -> int:
    async with async_session() as session:
        return (await session.execute(select(SystemLog.id).order_by(SystemLog.id.desc()).limit(1))).scalar() or 0


async def part_v() -> None:
    print("\nV  Version des echten Immich")
    url, _ = await ic.get_immich_config()
    async with httpx.AsyncClient(timeout=10) as client:
        raw = (await client.get(f"{url}/api/server/version")).json()
    expected = f"{raw['major']}.{raw['minor']}.{raw['patch']}"
    found = await ic.server_version()
    report("V1 server_version nennt, was Immich meldet", str(found) == expected, f"{found} statt {expected}")
    state = await module_state()
    report("V2 Dienste-Menü: verbunden, mit Version",
           state["status"] == "ready" and expected in state["detail"], str(state))
    report("V3 das laufende Immich ist eine getestete Hauptversion",
           raw["major"] <= ic.TESTED_MAJOR, f"{raw['major']} > {ic.TESTED_MAJOR}")


async def part_s() -> None:
    print("\nS  ungetestete Hauptversion")
    import services
    newer = ic.TESTED_MAJOR + 1
    with StandIn(version(newer, 1, 2)):
        state = await module_state()
        report("S1 eigener Zustand, Version und Hinweis genannt",
               state["status"] == "warning" and f"{newer}.1.2" in state["detail"]
               and "nicht getestet" in state["detail"], str(state))
        ok, detail = await services.check("immich_unreachable")
        report("S2 kein fehlender Dienst: die Pipeline hält nicht an", ok is True, detail)
    with StandIn(version(newer, 0, 0, 3)):
        found = await ic.server_version()
        report("S3 Vorabversion erkennbar", str(found) == f"{newer}.0.0-rc.3", str(found))
    with StandIn(version(ic.TESTED_MAJOR, 99, 0)):
        state = await module_state()
        report("S4 neue Nebenversion: kein Hinweis", state["status"] == "ready", str(state))
    with StandIn(version(2, 6, 3)):
        state = await module_state()
        report("S5 ältere Hauptversion: kein Hinweis", state["status"] == "ready", str(state))
    with StandIn(None):
        state = await module_state()
        report("S6 Version nicht lesbar: verbunden, ohne Version",
               state["status"] == "ready" and state["detail"] == "Verbunden", str(state))


async def part_l() -> None:
    print("\nL  Wechsel der Version im Systemlog")
    import health_watcher
    before = await config_manager.get("immich.version", "")
    first = await last_log_id()
    try:
        await config_manager.set("immich.version", "")
        start = await last_log_id()
        with StandIn(version(3, 4, 2)):
            await health_watcher.note_immich_version()
            rows = await logged(start)
            report("L1 erste Version gemerkt und einmal genannt",
                   len(rows) == 1 and "3.4.2" in rows[0].message and "→" not in rows[0].message,
                   str([r.message for r in rows]))
            await health_watcher.note_immich_version()
            report("L2 dieselbe Version: keine zweite Zeile", len(await logged(start)) == 1)
        start = await last_log_id()
        with StandIn(version(3, 4, 3)):
            await health_watcher.note_immich_version()
            rows = await logged(start)
            report("L3 Wechsel: vorher → nachher",
                   len(rows) == 1 and "3.4.2 → 3.4.3" in rows[0].message and rows[0].level == "INFO",
                   str([(r.level, r.message) for r in rows]))
        start = await last_log_id()
        newer = ic.TESTED_MAJOR + 1
        with StandIn(version(newer)):
            await health_watcher.note_immich_version()
            rows = await logged(start)
            report("L4 ungetestete Hauptversion: Warnung, dass sie nicht getestet ist",
                   len(rows) == 1 and rows[0].level == "WARNING" and f"→ {newer}.0.0" in rows[0].message
                   and "nicht getestet" in f"{rows[0].message} {rows[0].detail}",
                   str([(r.level, r.message, r.detail) for r in rows]))
        start = await last_log_id()
        with StandIn(None):
            await health_watcher.note_immich_version()
            report("L5 keine Antwort: nichts vergessen, nichts geloggt",
                   not await logged(start) and await config_manager.get("immich.version") == f"{newer}.0.0")
    finally:
        await config_manager.set("immich.version", before)
        async with async_session() as session:
            await session.execute(delete(SystemLog).where(
                SystemLog.id > first, SystemLog.source == "immich", SystemLog.message.like("Immich-Version:%")))
            await session.commit()


async def part_p() -> None:
    print("\nP  PATCH, sonst PUT")
    asset = str(uuid.uuid4())
    changes = [
        ("Beschreibung", lambda: ic.update_asset_description(asset, "Text"), f"/api/assets/{asset}", {"description": "Text"}),
        ("Bewertung", lambda: ic.set_asset_rating(asset, 4), f"/api/assets/{asset}", {"rating": 4}),
        ("Archivieren", lambda: ic.archive_asset(asset), "/api/assets", {"ids": [asset], "visibility": "archive"}),
        ("Sperren", lambda: ic.lock_asset(asset), "/api/assets", {"ids": [asset], "visibility": "locked"}),
    ]
    for name, run, path, body in changes:
        with StandIn(version(5), methods=("PATCH",)) as server:
            await run()
            report(f"P1 {name}: ein Aufruf, PATCH", server.calls == [("PATCH", path, body)], str(server.calls))
        with StandIn(version(2, 6, 3), methods=("PUT",)) as server:
            await run()
            report(f"P2 {name}: Immich ohne PATCH bekommt dasselbe als PUT",
                   server.calls == [("PATCH", path, body), ("PUT", path, body)], str(server.calls))
    with StandIn(version(3), methods=()) as server:
        try:
            await ic.update_asset_description(asset, "Text")
            report("P3 abgelehnt ist ein Fehler", False, "keine Ausnahme")
        except RuntimeError as exc:
            report("P3 abgelehnt ist ein Fehler", "404" in str(exc), str(exc))


async def part_r() -> None:
    print("\nR  echtes Immich")
    from PIL import Image
    path = f"/app/data/__version_{uuid.uuid4().hex[:8]}.jpg"
    asset = None
    real, used = httpx.AsyncClient.request, []

    async def request(self, method, url, *args, **kwargs):
        resp = await real(self, method, url, *args, **kwargs)
        if method in ("PATCH", "PUT") and "/api/assets" in str(url):
            used.append((method, resp.status_code))
        return resp

    try:
        Image.frombytes("RGB", (64, 48), os.urandom(64 * 48 * 3)).save(path, quality=90)
        asset = (await ic.upload_asset(path))["id"]
        httpx.AsyncClient.request = request
        await ic.update_asset_description(asset, "Geändert mit PATCH")
        await ic.set_asset_rating(asset, 4)
        info = await ic.get_asset_info(asset)
        exif = (info or {}).get("exifInfo") or {}
        report("R1 Beschreibung und Bewertung stehen in Immich",
               exif.get("description") == "Geändert mit PATCH" and exif.get("rating") == 4, str(exif)[:200])
        await ic.archive_asset(asset)
        info = await ic.get_asset_info(asset)
        report("R2 archiviert", (info or {}).get("visibility") == "archive", str((info or {}).get("visibility")))
        report("R3 alles mit PATCH, ohne zweiten Versuch",
               len(used) == 3 and all(m == "PATCH" and s in (200, 204) for m, s in used), str(used))
    finally:
        httpx.AsyncClient.request = real
        if asset:
            await ic.delete_asset(asset, force=True)
        if os.path.exists(path):
            os.remove(path)


async def main() -> int:
    parts = {"V": part_v, "S": part_s, "L": part_l, "P": part_p, "R": part_r}
    chosen = [a.upper() for a in sys.argv[1:]] or list(parts)
    for key in chosen:
        try:
            await parts[key]()
        except Exception as exc:
            report(f"{key} abgebrochen", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{passed}/{passed + failed} bestanden")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
