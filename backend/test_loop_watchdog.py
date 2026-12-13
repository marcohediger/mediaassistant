"""Event-loop watchdog (loop_watchdog.py) with the real faulthandler and the
real system log.

W1  the loop blocks longer than the limit: the stacks of all threads land in
    the system log with the duration, the blocking function is named, the
    dump file is empty again
W2  a dump a process did not live to report (it ended while hanging) is
    reported at the next start, the file emptied
W3  a loop that keeps running writes nothing
W4  readable as live needs it (live 2026-12-12: three hangs, the stacks named
    nothing): with many idle threads around (aiosqlite's), the loop thread
    comes first and names the blocking function within the first 600
    characters, the idle threads are counted, not listed
W5  a second hang right after a report still leaves a dump (live: "kein
    Abzug geschrieben" — the watchdog was switched off while it reported)
W6  the diagnostics API hands out the whole detail on request (?detail=)
W7  a report that waits for the database is not itself a hang (live
    2026-12-13: a chain of "App hing" 94 … 378 s without dump while the disks
    were busy — the watchdog had measured its own wait for the log write)

Runs its own loop in this process (not the app's), with a limit of 1 s and a
dump file in a temporary folder. Removes its own system log rows.

    docker exec mediaassistant-dev python /app/test_loop_watchdog.py
"""
import asyncio
import os
import queue
import secrets
import sys
import tempfile
import threading
import time
from datetime import datetime

sys.path.insert(0, "/app")
os.environ.setdefault("DATABASE_PATH", "/app/data/mediaassistant.db")

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" -- {detail}" if detail else ""))


def _blocking_call_for_the_watchdog_test(seconds):
    time.sleep(seconds)  # the loop thread blocked, as in a sync call that hangs


def _second_blocking_call(seconds):
    time.sleep(seconds)


def dumped(path) -> bool:
    """A dump is in the file (beyond the line naming the loop thread)."""
    import re
    with open(path) as f:
        return re.search(r"^(?:Current thread|Thread) 0x", f.read(), re.M) is not None


class IdleThreads:
    """Threads that wait on a queue, like aiosqlite's connection threads."""

    def __init__(self, n):
        self.queues = [queue.SimpleQueue() for _ in range(n)]
        self.threads = [threading.Thread(target=q.get, daemon=True) for q in self.queues]

    def __enter__(self):
        for t in self.threads:
            t.start()
        return self

    def __exit__(self, *exc):
        for q in self.queues:
            q.put(None)
        for t in self.threads:
            t.join(5)


async def _messages(since):
    from database import async_session
    from models import SystemLog
    from sqlalchemy import select
    async with async_session() as s:
        return (await s.execute(select(SystemLog.message, SystemLog.detail).where(
            SystemLog.source == "system", SystemLog.created_at >= since,
            SystemLog.message.like("App hing%")))).all()


async def _run_watchdog(path, body):
    import loop_watchdog
    stop = asyncio.Event()
    task = asyncio.create_task(loop_watchdog.run(stop, stall_s=1, heartbeat_s=0.2, path=path))
    await asyncio.sleep(0.5)
    try:
        await body()
    finally:
        stop.set()
        await task


async def main():
    from database import async_session
    from models import SystemLog
    from sqlalchemy import delete
    started = datetime.now()
    box = tempfile.TemporaryDirectory(prefix="ma_watchdog_")
    path = os.path.join(box.name, "loop_stalls.log")
    try:
        print("\n-- W1: Loop blockiert länger als die Grenze --")

        async def block():
            _blocking_call_for_the_watchdog_test(2.5)
            await asyncio.sleep(0.6)  # the loop comes round again and reports
        await _run_watchdog(path, block)
        rows = await _messages(started)
        hung = [r for r in rows if "Neustart" not in r.message]
        check("W1-01 eine Meldung „App hing … s“ im Systemlog", len(hung) == 1, f"{[r.message for r in rows]}")
        detail = hung[0].detail if hung else ""
        check("W1-02 der Abzug nennt die blockierende Funktion",
              "_blocking_call_for_the_watchdog_test" in detail and "Thread" in detail, detail[:300])
        check("W1-03 kein Abzug mehr in der Datei", not dumped(path), open(path).read()[:200])

        print("\n-- W2: Abzug eines Prozesses, der beim Hängen endete --")
        with open(path, "w") as f:
            f.write("Timeout (0:01:00)!\nThread 0x00007f (most recent call first):\n"
                    "  File \"/app/somewhere.py\", line 1 in left_over_frame\n")
        since = datetime.now()

        async def nothing():
            await asyncio.sleep(0.5)
        await _run_watchdog(path, nothing)
        rows = await _messages(since)
        check("W2-01 beim Start als „vor dem letzten Neustart“ gemeldet, mit dem Abzug",
              len(rows) == 1 and "Neustart" in rows[0].message and "left_over_frame" in rows[0].detail,
              f"{[r.message for r in rows]}")
        check("W2-02 kein Abzug mehr in der Datei", not dumped(path))

        print("\n-- W4: lesbar wie auf Live --")
        since = datetime.now()

        async def block_among_idle_threads():
            with IdleThreads(14):
                _blocking_call_for_the_watchdog_test(2.5)
                await asyncio.sleep(0.6)
        await _run_watchdog(path, block_among_idle_threads)
        rows = [r for r in await _messages(since) if "Neustart" not in r.message]
        detail = rows[0].detail if rows else ""
        check("W4-01 die ersten 600 Zeichen nennen die blockierende Funktion",
              "_blocking_call_for_the_watchdog_test" in detail[:600], detail[:600])
        check("W4-02 der Thread der Event-Loop steht zuerst und heisst so",
              detail.find("Event-Loop") != -1 and detail.find("Event-Loop") < detail.find("_blocking_call"),
              detail[:200])
        summary = detail.split("--- Rohabzug")[0]
        check("W4-03 wartende Threads werden gezählt, nicht aufgelistet",
              "weitere Threads warten" in summary and "Anderer Thread in Arbeit" not in summary, summary[:1500])

        print("\n-- W5: zweiter Hänger gleich nach einer Meldung --")
        since = datetime.now()

        import loop_watchdog
        real_log = loop_watchdog.log_warning
        state = {"blocked": False}

        async def report_while_the_loop_blocks_again(source, message, detail=""):
            # The loop blocks again while the watchdog reports the first hang.
            if not state["blocked"] and message.startswith("App hing"):
                state["blocked"] = True
                _second_blocking_call(2.5)
            return await real_log(source, message, detail)

        async def block_once():
            _blocking_call_for_the_watchdog_test(2.5)
            await asyncio.sleep(4.5)  # time for the watchdog to notice the second hang too
        loop_watchdog.log_warning = report_while_the_loop_blocks_again
        try:
            await _run_watchdog(path, block_once)
        finally:
            loop_watchdog.log_warning = real_log
        rows = [r for r in await _messages(since) if "Neustart" not in r.message]
        details = " ".join(r.detail for r in rows)
        check("W5-01 beide Hänger gemeldet", len(rows) >= 2, f"{[r.message for r in rows]}")
        check("W5-02 der zweite hat einen Abzug mit seiner Funktion",
              "_second_blocking_call" in details and "kein Abzug" not in details,
              " | ".join(r.detail[:160] for r in rows))

        print("\n-- W6: ganzer Abzug über die Diagnose --")
        import httpx
        from config import config_manager
        from routers.diagnostics import token_hash
        token = secrets.token_urlsafe(32)
        tokens = await config_manager.get("diagnostics.tokens", None)
        await config_manager.set("diagnostics.tokens", [*(tokens or []), {
            "id": f"test-watchdog-{int(time.time())}", "label": "test_loop_watchdog",
            "created": datetime.now().isoformat(timespec="seconds"), "hash": token_hash(token), "active": True}])
        try:
            async with httpx.AsyncClient(timeout=60) as c:
                headers = {"Authorization": f"Bearer {token}"}
                short = (await c.get("http://localhost:8000/api/diagnostics",
                                     params={"job": "App hing", "logs": 5}, headers=headers)).json()
                full = (await c.get("http://localhost:8000/api/diagnostics",
                                    params={"job": "App hing", "logs": 5, "detail": 8000}, headers=headers)).json()
        finally:
            await config_manager.set("diagnostics.tokens", tokens if tokens is not None else [])
        longest_short = max((len(l["detail"]) for l in short["recent_logs"]), default=0)
        longest_full = max((len(l["detail"]) for l in full["recent_logs"]), default=0)
        check("W6-01 ohne ?detail höchstens 600 Zeichen", 0 < longest_short <= 600, str(longest_short))
        check("W6-02 mit ?detail=8000 der ganze Abzug", longest_full > 600, str(longest_full))

        print("\n-- W7: Meldung wartet auf die Datenbank --")
        since = datetime.now()
        slow = {"reports": []}

        async def report_on_a_slow_database(source, message, detail=""):
            slow["reports"].append(message)
            await asyncio.sleep(2.5)  # the write waits for the disks; the loop runs on
            return await real_log(source, message, detail)

        async def one_real_hang_then_idle():
            _blocking_call_for_the_watchdog_test(1.5)
            await asyncio.sleep(9)
        loop_watchdog.log_warning = report_on_a_slow_database
        try:
            await _run_watchdog(path, one_real_hang_then_idle)
        finally:
            loop_watchdog.log_warning = real_log
        check("W7-01 nur der echte Hänger gemeldet, keine Folge-Meldungen", len(slow["reports"]) == 1,
              f"{slow['reports']}")

        print("\n-- W3: Loop läuft normal --")
        since = datetime.now()

        async def busy_but_fine():
            for _ in range(10):
                await asyncio.sleep(0.2)
        await _run_watchdog(path, busy_but_fine)
        check("W3-01 keine Meldung, kein Abzug", not await _messages(since) and not dumped(path))
    finally:
        async with async_session() as s:
            await s.execute(delete(SystemLog).where(SystemLog.source == "system", SystemLog.created_at >= started,
                                                    SystemLog.message.like("App hing%")))
            await s.commit()
        box.cleanup()
    print(f"\n  {len(PASS)}/{len(PASS) + len(FAIL)} PASS, {len(FAIL)}/{len(PASS) + len(FAIL)} FAIL")
    for name in FAIL:
        print(f"    FAIL: {name}")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
