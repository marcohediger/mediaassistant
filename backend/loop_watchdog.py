"""Event-loop watchdog: a stalled loop leaves the stacks of all threads behind.

Live 2026-12-09: the app answered nothing for four minutes — no log line, not
even the Immich poll of every minute — and then ended with exit code 0; nothing
said where it hung. Every HEARTBEAT_S the loop re-arms faulthandler's timer.
When the loop does not come round for STALL_S, faulthandler's own C thread
writes the stacks of all threads into DUMP_FILE, and again every STALL_S while
the loop hangs — also when a C call holds the GIL or stdout is blocked, which
is why it is a file and not the Docker log. Once the loop runs again, the
dump goes into the system log with how long the loop hung; a dump the process
did not live to report (it ended while hanging) is reported at the next start.
"""
import asyncio
import faulthandler
import logging
import os
import time

from database import DATABASE_PATH
from system_logger import log_warning

logger = logging.getLogger("mediaassistant.loop_watchdog")

STALL_S = 60
HEARTBEAT_S = 5
DUMP_FILE = os.path.join(os.path.dirname(DATABASE_PATH), "loop_stalls.log")
_KEEP = 8000  # characters of a dump kept in the system log


def _take(path: str) -> str:
    """The dumps written so far; the file is emptied."""
    try:
        with open(path, "r+", encoding="utf-8", errors="replace") as f:
            text = f.read()
            f.seek(0)
            f.truncate()
    except FileNotFoundError:
        return ""
    return text.strip()


def _detail(text: str) -> str:
    return "Stacks aller Threads (faulthandler):\n\n" + (text[-_KEEP:] if text else "(kein Abzug geschrieben)")


async def run(shutdown_event: asyncio.Event, *, stall_s: float = STALL_S,
              heartbeat_s: float = HEARTBEAT_S, path: str = DUMP_FILE) -> None:
    left = await asyncio.to_thread(_take, path)
    if left:
        await log_warning("system", "App hing vor dem letzten Neustart (Event-Loop blockiert)", _detail(left))
    dump = open(path, "a", encoding="utf-8")
    logger.info("loop watchdog started (stall %ss, dump %s)", stall_s, path)
    last = time.monotonic()
    try:
        while not shutdown_event.is_set():
            faulthandler.dump_traceback_later(stall_s, repeat=True, file=dump)
            try:
                await asyncio.wait_for(shutdown_event.wait(), timeout=heartbeat_s)
            except asyncio.TimeoutError:
                pass
            now = time.monotonic()
            if now - last > stall_s:
                faulthandler.cancel_dump_traceback_later()
                text = await asyncio.to_thread(_take, path)
                logger.warning("event loop stalled for %.0f s", now - last)
                await log_warning("system", f"App hing {now - last:.0f} s (Event-Loop blockiert)", _detail(text))
            last = now
    finally:
        faulthandler.cancel_dump_traceback_later()
        dump.close()
