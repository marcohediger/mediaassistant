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

Live 2026-12-12 three hangs (67, 134 and 93 s) named nothing: the raw dump
began with a dozen of aiosqlite's idle threads, the diagnostics API cut it
after 600 characters, the loop thread was not recognisable, and the second
hang had no dump at all — the timer was switched off while the first one was
being reported. So the dump file starts with a line naming the loop thread,
the report puts that thread first and only counts the threads that wait, and
the timer stays armed while a hang is reported.
"""
import asyncio
import faulthandler
import logging
import os
import re
import threading
import time

from database import DATABASE_PATH
from system_logger import log_warning

logger = logging.getLogger("mediaassistant.loop_watchdog")

STALL_S = 60
HEARTBEAT_S = 5
DUMP_FILE = os.path.join(os.path.dirname(DATABASE_PATH), "loop_stalls.log")
_KEEP = 8000  # characters of a dump kept in the system log

_MARKER = "# Event-Loop-Thread "
_THREAD = re.compile(r"^(?:Current thread|Thread) (0x[0-9a-f]+)")
_FRAME = re.compile(r'File "(?P<file>[^"]+)", line \d+ in (?P<func>\S+)')
# Top frames of a thread that only waits for work.
_IDLE = {
    ("core.py", "_connection_worker_thread"),  # aiosqlite, waiting for the next statement
    ("threading.py", "wait"), ("threading.py", "_wait_for_tstate_lock"),
    ("queue.py", "get"), ("thread.py", "_worker"),  # thread pool of asyncio.to_thread
    ("selectors.py", "select"), ("process_stats.py", "_sample_forever"),
    # A C function as the thread's target (e.g. SimpleQueue.get): no Python
    # frame below run(), the thread waits in C.
    ("threading.py", "run"),
}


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


def _blocks(dump: str) -> list[tuple[str, list[str]]]:
    """(thread id, frame lines) of every thread in one dump."""
    out = []
    for line in dump.splitlines():
        found = _THREAD.match(line.strip())
        if found:
            out.append((found.group(1), []))
        elif out and line.strip().startswith("File "):
            out[-1][1].append(line.strip())
    return out


def _idle(frames: list[str]) -> bool:
    top = _FRAME.search(frames[0]) if frames else None
    return top is not None and (os.path.basename(top.group("file")), top.group("func")) in _IDLE


def _readable(text: str) -> str:
    """The dumps as a report: the loop thread first (each distinct stack it
    was seen in), then other threads at work, the waiting ones counted; the
    raw dump follows as far as there is room."""
    marker = re.search(rf"^{re.escape(_MARKER)}(0x[0-9a-f]+)", text, re.M)
    loop_id = marker.group(1) if marker else None
    dumps = [d for d in re.split(r"^Timeout \([^)]*\)!\s*$", text, flags=re.M)
             if re.search(r"^(?:Current thread|Thread) 0x", d, re.M)]
    loop_stacks: list[str] = []
    busy: dict[str, str] = {}
    waiting = set()
    for dump in dumps:
        for thread, frames in _blocks(dump):
            stack = "\n".join(f"  {f}" for f in frames)
            if thread == loop_id:
                if stack not in loop_stacks:
                    loop_stacks.append(stack)
            elif _idle(frames):
                waiting.add(thread)
            else:
                busy[thread] = stack
    parts = []
    if loop_stacks:
        parts.append(f"Thread der Event-Loop ({loop_id}), innerste Stelle zuerst"
                     + (f", {len(loop_stacks)} verschiedene Stellen:" if len(loop_stacks) > 1 else ":"))
        parts.extend(loop_stacks[:3])
    elif loop_id is None:
        parts.append("Thread der Event-Loop nicht bekannt.")
    else:
        parts.append(f"Thread der Event-Loop ({loop_id}) nicht im Abzug.")
    for thread, stack in busy.items():
        parts.append(f"\nAnderer Thread in Arbeit ({thread}):\n{stack}")
    if waiting:
        parts.append(f"\n{len(waiting)} weitere Threads warten auf Arbeit (Datenbank, Thread-Pool).")
    summary = "\n".join(parts)
    raw = re.sub(rf"^{re.escape(_MARKER)}.*\n?", "", text, flags=re.M).strip()
    room = _KEEP - len(summary) - 40
    if room > 200 and raw:
        summary += "\n\n--- Rohabzug (Ende) ---\n" + raw[-room:]
    return summary[:_KEEP]


def _detail(text: str) -> str:
    if not text or not re.search(r"^(?:Current thread|Thread) 0x", text, re.M):
        return "Stacks aller Threads (faulthandler):\n\n(kein Abzug geschrieben)"
    return "Stacks aller Threads (faulthandler):\n\n" + _readable(text)


def _mark(dump) -> None:
    """Name the loop thread at the top of the dump file, so a dump read
    after a restart (another process) still tells which thread hung."""
    dump.write(f"{_MARKER}0x{threading.get_ident():016x}\n")
    dump.flush()


async def _report(seconds: float, path: str, dump) -> None:
    """Report one hang: take the dumps, name the loop thread again at the top
    of the file, write the system log. A task of its own, so that a slow
    write (a database that waits for its disks) does not hold up the
    heartbeat and is not itself taken for a hang."""
    text = await asyncio.to_thread(_take, path)
    _mark(dump)
    logger.warning("event loop stalled for %.0f s", seconds)
    await log_warning("system", f"App hing {seconds:.0f} s (Event-Loop blockiert)", _detail(text))


async def run(shutdown_event: asyncio.Event, *, stall_s: float = STALL_S,
              heartbeat_s: float = HEARTBEAT_S, path: str = DUMP_FILE) -> None:
    left = await asyncio.to_thread(_take, path)
    if left and re.search(r"^(?:Current thread|Thread) 0x", left, re.M):
        await log_warning("system", "App hing vor dem letzten Neustart (Event-Loop blockiert)", _detail(left))
    dump = open(path, "a", encoding="utf-8")
    _mark(dump)
    logger.info("loop watchdog started (stall %ss, dump %s)", stall_s, path)
    reports: set[asyncio.Task] = set()
    last = time.monotonic()
    try:
        while not shutdown_event.is_set():
            # Re-armed on every round and never switched off while running:
            # a hang while an earlier one is reported leaves its own dump.
            faulthandler.dump_traceback_later(stall_s, repeat=True, file=dump)
            try:
                await asyncio.wait_for(shutdown_event.wait(), timeout=heartbeat_s)
            except asyncio.TimeoutError:
                pass
            now = time.monotonic()
            if now - last > stall_s:
                task = asyncio.create_task(_report(now - last, path, dump))
                reports.add(task)
                task.add_done_callback(reports.discard)
            last = now
        if reports:
            await asyncio.gather(*reports, return_exceptions=True)
    finally:
        faulthandler.cancel_dump_traceback_later()
        dump.close()
