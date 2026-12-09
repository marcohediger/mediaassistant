"""Event-loop watchdog (loop_watchdog.py) with the real faulthandler and the
real system log.

W1  the loop blocks longer than the limit: the stacks of all threads land in
    the system log with the duration, the blocking function is named, the
    dump file is empty again
W2  a dump a process did not live to report (it ended while hanging) is
    reported at the next start, the file emptied
W3  a loop that keeps running writes nothing

Runs its own loop in this process (not the app's), with a limit of 1 s and a
dump file in a temporary folder. Removes its own system log rows.

    docker exec mediaassistant-dev python /app/test_loop_watchdog.py
"""
import asyncio
import os
import sys
import tempfile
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
        check("W1-03 die Abzugsdatei ist wieder leer", os.path.getsize(path) == 0, f"{os.path.getsize(path)} Bytes")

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
        check("W2-02 die Datei ist danach leer", os.path.getsize(path) == 0)

        print("\n-- W3: Loop läuft normal --")
        since = datetime.now()

        async def busy_but_fine():
            for _ in range(10):
                await asyncio.sleep(0.2)
        await _run_watchdog(path, busy_but_fine)
        check("W3-01 keine Meldung, kein Abzug", not await _messages(since) and os.path.getsize(path) == 0)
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
