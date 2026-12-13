"""What MediaAssistant costs while it has nothing to do (live 2026-12-13: a
third of a CPU and 1.2 GB with an empty queue).

  Q  query plans on the jobs table: the dashboard's numbers (polled every 5 s
     by every open dashboard) and the Immich poll's lookup (every minute) use
     an index — before, both went through every job
  I  idle chatter: statements per second of the running app with an empty
     queue (worker, filewatcher tick, rerun feeder)
  D  diagnostics: process block (CPU, memory, requests of the last minutes),
     ?profile=<seconds> (threads, SQL), one profile at a time, token needed
  R  a job queued while the app idles still starts within seconds, and the
     memory its work took is handed back once the queue is empty

The pipeline must be idle (no queued jobs, no rerun in progress).

    docker exec mediaassistant-dev python /app/test_idle_load.py [Q I D R]
"""

import asyncio
import os
import secrets
import sys
import time
import uuid
from datetime import datetime

import httpx
from sqlalchemy import event, func, select, text

from config import config_manager
from database import async_session, engine
from models import Job, RerunItem
from routers.diagnostics import token_hash

APP = "http://localhost:8000"
TS = int(time.time())
TOKEN = secrets.token_urlsafe(32)
PASS, FAIL = [], []
# Statements per second of an idle app: worker every 3 s, sets and rerun
# feeder every 5 s, plus the scans of the sets. Before: about 7.
IDLE_STATEMENTS_PER_S = 2.0


def report(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'✅ PASS' if ok else '❌ FAIL'}  {name}" + (f" — {detail}" if detail else ""))


class Captured:
    """The statements SQLAlchemy sends while the block runs, with parameters."""

    def __enter__(self):
        self.statements = []
        event.listen(engine.sync_engine, "before_cursor_execute", self._note)
        return self

    def _note(self, conn, cursor, statement, parameters, context, executemany):
        self.statements.append((statement, parameters))

    def __exit__(self, *exc):
        event.remove(engine.sync_engine, "before_cursor_execute", self._note)


async def plans(captured: Captured, table: str = "jobs") -> list[tuple[str, str]]:
    """(statement, query plan) of every captured SELECT on the table."""
    out = []
    async with engine.connect() as conn:
        for statement, parameters in captured.statements:
            if f"FROM {table}" not in statement or not statement.lstrip().upper().startswith("SELECT"):
                continue
            rows = (await conn.exec_driver_sql("EXPLAIN QUERY PLAN " + statement, parameters)).all()
            out.append((" ".join(statement.split()), " / ".join(r[3] for r in rows)))
    return out


def full_scan(plan: str) -> bool:
    """A plan that reads every row of jobs: a scan without index, or a
    search on the status alone that then visits each of its rows."""
    return "SCAN jobs" in plan and "USING" not in plan


async def part_q():
    print("\n-- Q: Abfragepläne --")
    from routers import dashboard
    with Captured() as cap:
        await dashboard.dashboard_json()
    found = await plans(cap)
    throughput = [(s, p) for s, p in found if "completed_at" in s]
    report("Q1 Dashboard: Durchsatz in einer Abfrage", len(throughput) == 1, f"{len(throughput)} Abfragen")
    report("Q2 … über den Index auf completed_at, nicht über alle fertigen Jobs",
           bool(throughput) and all("idx_job_completed_at" in p for _s, p in throughput),
           "; ".join(p for _s, p in throughput)[:200])
    report("Q3 Dashboard: keine Abfrage liest die ganze Job-Tabelle", not [p for _s, p in found if full_scan(p)],
           "; ".join(p for _s, p in found if full_scan(p))[:200])
    recent = [s for s, _p in found if "ORDER BY jobs.updated_at DESC" in s]
    report("Q4 Dashboard: „Zuletzt“ lädt nicht die Modul-Ergebnisse von 20 Jobs",
           bool(recent) and all("jobs.step_result" not in s and "jobs.job_data" not in s for s in recent),
           recent[0][:120] if recent else "keine Abfrage")

    from inputs.immich import _known_asset_ids
    with Captured() as cap:
        await _known_asset_ids([{"id": str(uuid.uuid4())} for _ in range(40)])
    found = await plans(cap)
    report("Q5 Immich-Abruf: Suche nach Asset-IDs über einen Index",
           bool(found) and all("idx_job_immich_asset" in p for _s, p in found), "; ".join(p for _s, p in found)[:200])


async def diag(c: httpx.AsyncClient, token=TOKEN, **params) -> httpx.Response:
    return await c.get("/api/diagnostics", params=params, headers={"Authorization": f"Bearer {token}"} if token else {})


async def part_i(c: httpx.AsyncClient):
    print("\n-- I: Abfragen im Leerlauf --")
    async with async_session() as s:
        queued = (await s.execute(select(func.count(Job.id)).where(Job.status.in_(("queued", "processing"))))).scalar()
        reruns = (await s.execute(select(func.count(RerunItem.id)).where(
            RerunItem.state.in_(("pending", "deferred", "preparing", "queued", "running"))))).scalar()
    report("I0 Vorbedingung: nichts in der Warteschlange, kein Neu-Ausführen offen", not queued and not reruns,
           f"queued/processing={queued} reruns={reruns}")
    profile = (await diag(c, profile=20)).json()["profile"]
    seconds = profile["seconds"]

    def per_s(*needles):
        return sum(s["count"] for s in profile["sql"] if any(n in s["statement"] for n in needles)) / seconds

    rate = profile["sql_statements"] / seconds
    top = "; ".join(f"{s['count']}× {s['statement'][:50]}" for s in profile["sql"][:4])
    report(f"I1 höchstens {IDLE_STATEMENTS_PER_S:.0f} Abfragen pro Sekunde im Leerlauf", rate <= IDLE_STATEMENTS_PER_S,
           f"{rate:.1f}/s — {top}")
    report("I2 Neu-Ausführen ohne Auftrag: eine Abfrage alle 5 s", per_s("FROM rerun") <= 0.4,
           f"{per_s('FROM rerun'):.2f}/s")
    report("I3 Einstellungen werden im Leerlauf nicht jede Sekunde gelesen", per_s("FROM config") <= 0.5,
           f"{per_s('FROM config'):.2f}/s")
    report("I4 Worker ohne Arbeit: eine Abfrage alle 3 s", per_s("FROM jobs WHERE jobs.status = ?") <= 0.5,
           f"{per_s('FROM jobs WHERE jobs.status = ?'):.2f}/s")
    sets = per_s("SELECT processing_sets.id")  # the statement is cut before its FROM
    report("I5 Taktgeber liest die Sets alle 5 s", 0 < sets <= 0.4, f"{sets:.2f}/s")


async def part_d(c: httpx.AsyncClient):
    print("\n-- D: Diagnose --")
    for _ in range(3):
        await c.get("/api/dashboard")
    await c.get(f"/logs/job/MA-{TS}-1")
    d = (await diag(c)).json()
    p = d.get("process") or {}
    report("D1 Prozess: Speicher, CPU, Threads", (p.get("memory_mb") or {}).get("now", 0) > 20
           and "1min" in (p.get("cpu_percent_of_one_core") or {}) and p.get("threads", 0) >= 2, str(p)[:160])
    reqs = {r["request"]: r["count"] for r in p.get("requests_5min") or []}
    report("D2 Anfragen der letzten Minuten: das Dashboard dreimal", reqs.get("GET /api/dashboard", 0) >= 3, str(reqs)[:200])
    report("D3 … ohne Namen einzelner Jobs", "GET /logs/job/…" in reqs and not any(str(TS) in r for r in reqs),
           str([r for r in reqs if "logs" in r]))
    report("D4 ohne ?profile keine Stichprobe", d.get("profile") is None)
    first = asyncio.create_task(diag(c, profile=3))
    await asyncio.sleep(1)
    second = (await diag(c, profile=1)).json()["profile"]
    prof = (await first).json()["profile"]
    report("D5 Stichprobe: Dauer, CPU, Threads, SQL", 2.5 <= prof.get("seconds", 0) <= 5 and "threads" in prof
           and isinstance(prof.get("sql"), list) and prof.get("cpu_percent_of_one_core") is not None, str(prof)[:160])
    report("D6 nur eine Stichprobe gleichzeitig", "error" in second, str(second)[:80])
    report("D7 Stichprobe nennt keine Parameter", not any("MA-" in s["statement"] for s in prof["sql"]))
    r = await diag(c, token=None, profile=1)
    report("D8 ohne Token keine Antwort", r.status_code == 404, str(r.status_code))
    short = (await diag(c, profile="x")).json()["profile"]
    report("D9 ungültige Dauer wird abgelehnt", "error" in (short or {}), str(short))


async def part_r(c: httpx.AsyncClient):
    print("\n-- R: Reaktionszeit und Speicher --")
    import immich_client as ic
    import worker
    from PIL import Image
    from file_operations import sha256
    from inputs.common import create_job_safe
    from models import ProcessingSet
    from test_support.invariants import delete_test_jobs
    async with async_session() as s:
        ps = (await s.execute(select(ProcessingSet).where(ProcessingSet.active == True)  # noqa: E712
                              .order_by(ProcessingSet.position, ProcessingSet.id))).scalars().first()
    path = f"/app/data/__idle_{TS}.jpg"  # not below an inbox
    Image.merge("RGB", [Image.effect_noise((1600, 1200), 64) for _ in range(3)]).save(path, "JPEG", quality=90)
    before = ((await diag(c)).json()["process"] or {}).get("memory_released")
    job = await create_job_safe(filename=os.path.basename(path), original_path=path, source_label="test_idle_load",
                                set_id=ps.id, use_immich=ps.target_mode == "immich",
                                file_hash=await asyncio.to_thread(sha256, path))
    queued_at = time.monotonic()
    asset = None
    try:
        status, picked_after = "queued", None
        deadline = queued_at + 240
        while time.monotonic() < deadline:
            async with async_session() as s:
                row = (await s.execute(select(Job.status, Job.immich_asset_id).where(Job.id == job.id))).one()
            status, asset = row
            if status != "queued" and picked_after is None:
                picked_after = time.monotonic() - queued_at
            if status not in ("queued", "processing"):
                break
            await asyncio.sleep(0.2)
        report(f"R1 Job startet innerhalb von {worker.IDLE_POLL_S + 2:.0f} s",
               picked_after is not None and picked_after <= worker.IDLE_POLL_S + 2,
               f"nach {picked_after:.1f} s" if picked_after is not None else "nicht gestartet")
        report("R2 Job läuft durch", status in ("done", "review"), status)
        released = None
        for _ in range(40):
            released = ((await diag(c)).json()["process"] or {}).get("memory_released")
            if released and released != before:
                break
            await asyncio.sleep(0.5)
        report("R3 nach der Arbeit gibt der Worker Speicher zurück", bool(released) and released != before
               and released["after_mb"] <= released["before_mb"], str(released))
    finally:
        if asset:
            try:
                await ic.delete_asset(asset, force=True)
            except Exception as exc:
                print(f"  cleanup: Asset: {exc}")
        await delete_test_jobs([job.id])
        for leftover in (path, path + ".xmp"):
            if os.path.exists(leftover):
                os.remove(leftover)


async def main() -> int:
    wanted = {a.upper() for a in sys.argv[1:]} or set("QIDR")
    print("=" * 60)
    print("Last im Leerlauf")
    print("=" * 60)
    tokens = await config_manager.get("diagnostics.tokens", None)
    await config_manager.set("diagnostics.tokens", [*(tokens or []), {
        "id": f"test-{TS}", "label": "test_idle_load", "created": datetime.now().isoformat(timespec="seconds"),
        "hash": token_hash(TOKEN), "active": True}])
    try:
        if "Q" in wanted:
            await part_q()
        async with httpx.AsyncClient(base_url=APP, timeout=120) as c:
            if "I" in wanted:
                await part_i(c)
            if "D" in wanted:
                await part_d(c)
            if "R" in wanted:
                await part_r(c)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        FAIL.append(f"crashed: {type(exc).__name__}: {exc}")
    finally:
        await config_manager.set("diagnostics.tokens", tokens if tokens is not None else [])
    print("\n" + "=" * 60)
    print(f"{len(PASS)} PASS, {len(FAIL)} FAIL")
    for name in FAIL:
        print(f"  FAIL: {name}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
