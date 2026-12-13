"""What the process is doing, for the diagnostics API. Read only.

Live 2026-12-13: the container showed a third of a CPU and 1.2 GB of memory
with an empty queue, and nothing told what it was busy with — no shell on
the NAS, no profiler in the image. This module keeps what answers that:

- history(): CPU time and memory of the process, sampled every SAMPLE_EVERY_S
  by a small thread, so "idle" and "busy" show as numbers over the last hour.
- requests(): which pages and endpoints were asked for in the last minutes —
  an open dashboard polls every few seconds.
- profile(seconds): a short sample on request — CPU per thread, the stacks
  the threads were in (idle waits apart), and the SQL statements by time.

Nothing here changes state. Stacks and statements carry names of the code
and of tables and columns, never parameters or file names.
"""

import asyncio
import ctypes
import gc
import os
import sys
import threading
import time
from collections import Counter, deque
from datetime import datetime

SAMPLE_EVERY_S = 10
HISTORY_S = 3600
REQUEST_WINDOW_S = 300
PROFILE_MAX_S = 30
PROFILE_EVERY_S = 0.02
STACK_DEPTH = 6

_CLK = os.sysconf("SC_CLK_TCK")
_PAGE_KB = os.sysconf("SC_PAGE_SIZE") // 1024

_history: deque = deque(maxlen=HISTORY_S // SAMPLE_EVERY_S)  # (time, cpu seconds, rss kB)
_requests: deque = deque(maxlen=5000)                         # (time, "GET /path")
_sampler: threading.Thread | None = None
_profiling = threading.Lock()
_last_release: dict | None = None

# Frames a thread waits in: sampled there, it is doing nothing.
_IDLE = {
    ("selectors.py", "select"), ("threading.py", "wait"), ("threading.py", "_wait_for_tstate_lock"),
    ("queue.py", "get"), ("thread.py", "_worker"), ("socket.py", "accept"),
    ("subprocess.py", "_try_wait"), ("process_stats.py", "_sample_forever"),
    # aiosqlite's thread waiting for the next statement, and the event loop
    # (uvloop, in C) waiting for the next event: no Python frame below these.
    ("core.py", "_connection_worker_thread"), ("runners.py", "run"),
}


def _cpu_s() -> float:
    t = os.times()
    return t.user + t.system


def _rss_kb() -> int:
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * _PAGE_KB
    except (OSError, ValueError, IndexError):
        return 0


def _sample_forever() -> None:
    while True:
        _history.append((time.time(), _cpu_s(), _rss_kb()))
        time.sleep(SAMPLE_EVERY_S)


def start() -> None:
    """Start the sampler thread (once per process)."""
    global _sampler
    if _sampler is None or not _sampler.is_alive():
        _sampler = threading.Thread(target=_sample_forever, name="process-stats", daemon=True)
        _sampler.start()


def release_memory() -> tuple[int, int]:
    """Give memory the work no longer needs back to the system: collect
    garbage, then let glibc trim its heaps. Python and glibc keep what they
    once took — after a day of pictures and video frames the process sat at
    1.2 GB with nothing to do. Returns the memory before and after, in MB."""
    global _last_release
    before = _rss_kb()
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not glibc: nothing to trim
    after = _rss_kb()
    _last_release = {"at": datetime.now().isoformat(timespec="seconds"), "before_mb": before // 1024,
                     "after_mb": after // 1024}
    return before // 1024, after // 1024


def _shape(path: str) -> str:
    """A path without what names a single job or file: /logs/job/… ."""
    parts = path.split("/")
    if len(parts) > 1 and parts[1] == "static":
        return "/static/…"
    return "/".join("…" if any(ch.isdigit() for ch in p) else p for p in parts[:6])


def note_request(method: str, path: str) -> None:
    _requests.append((time.time(), f"{method} {_shape(path)}"))


def requests(window_s: float = REQUEST_WINDOW_S, since: float | None = None) -> list[dict]:
    start_at = since if since is not None else time.time() - window_s
    counts: Counter = Counter()
    last: dict[str, float] = {}
    for at, what in list(_requests):
        if at >= start_at:
            counts[what] += 1
            last[what] = at
    return [{"request": what, "count": n, "last": datetime.fromtimestamp(last[what]).isoformat(timespec="seconds")}
            for what, n in counts.most_common(25)]


def _percent(window_s: float) -> float | None:
    """CPU of the last window_s seconds, in percent of one core."""
    points = list(_history)
    if len(points) < 2:
        return None
    newest = points[-1]
    oldest = next((p for p in points if p[0] >= newest[0] - window_s), points[0])
    if newest[0] - oldest[0] < SAMPLE_EVERY_S / 2:
        return None
    return round((newest[1] - oldest[1]) / (newest[0] - oldest[0]) * 100, 1)


def snapshot() -> dict:
    """Memory, CPU over the last hour and the requests of the last minutes."""
    points = list(_history)
    rss = [p[2] for p in points] or [_rss_kb()]
    peak = 0
    try:
        with open("/proc/self/status") as f:
            peak = next((int(line.split()[1]) for line in f if line.startswith("VmHWM")), 0)
    except OSError:
        pass
    import inputs.inbox
    return {
        "pid": os.getpid(),
        "cores": os.cpu_count(),
        "cpu_percent_of_one_core": {"1min": _percent(60), "5min": _percent(300), "15min": _percent(900),
                                    "60min": _percent(3600)},
        "cpu_seconds_total": round(_cpu_s(), 1),
        "memory_mb": {"now": _rss_kb() // 1024, "min_60min": min(rss) // 1024, "max_60min": max(rss) // 1024,
                      "peak": peak // 1024},
        # The last time the worker went idle and gave memory back (release_memory)
        "memory_released": _last_release,
        "threads": threading.active_count(),
        "python": {"allocated_blocks": sys.getallocatedblocks(), "gc_counts": list(gc.get_count()),
                   "gc_objects": len(gc.get_objects())},
        "caches": {"inbox_hashes": len(inputs.inbox._hash_cache)},
        "requests_5min": requests(),
    }


def _thread_cpu() -> dict[int, float]:
    """CPU seconds per native thread id."""
    out = {}
    try:
        for tid in os.listdir("/proc/self/task"):
            with open(f"/proc/self/task/{tid}/stat") as f:
                rest = f.read().rsplit(")", 1)[1].split()
            out[int(tid)] = (int(rest[11]) + int(rest[12])) / _CLK
    except (OSError, ValueError, IndexError):
        pass
    return out


def _stack(frame) -> tuple[tuple[str, ...], bool]:
    """The innermost frames as "dir/file.py:function", and whether the
    thread only waits there."""
    code = frame.f_code
    idle = (os.path.basename(code.co_filename), code.co_name) in _IDLE
    out = []
    while frame is not None and len(out) < STACK_DEPTH:
        code = frame.f_code
        folder = os.path.basename(os.path.dirname(code.co_filename))
        out.append(f"{folder}/{os.path.basename(code.co_filename)}:{code.co_name}")
        frame = frame.f_back
    return tuple(out), idle


def _sample_stacks(seconds: float, stop: threading.Event) -> dict:
    """{thread name: {"busy": Counter of stacks, "idle": n}}, sampled every
    PROFILE_EVERY_S from a thread of its own."""
    me = threading.get_ident()
    found: dict[str, dict] = {}
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not stop.is_set():
        names = {t.ident: t.name for t in threading.enumerate()}
        for ident, frame in sys._current_frames().items():
            if ident == me:
                continue
            stack, idle = _stack(frame)
            entry = found.setdefault(names.get(ident, f"thread-{ident}"), {"busy": Counter(), "idle": 0})
            if idle:
                entry["idle"] += 1
            else:
                entry["busy"][stack] += 1
        time.sleep(PROFILE_EVERY_S)
    return found


async def profile(seconds: float) -> dict:
    """Where the time goes during the next `seconds`: CPU per thread, the
    stacks seen (busy ones), SQL statements by total time, requests."""
    from sqlalchemy import event
    from database import engine

    seconds = max(1.0, min(float(seconds), PROFILE_MAX_S))
    if not _profiling.acquire(blocking=False):
        return {"error": "a profile is already running"}
    statements: dict[str, list] = {}

    started_at: dict[int, float] = {}

    def before(conn, cursor, statement, parameters, context, executemany):
        started_at[id(cursor)] = time.perf_counter()

    def after(conn, cursor, statement, parameters, context, executemany):
        took = time.perf_counter() - started_at.pop(id(cursor), time.perf_counter())
        entry = statements.setdefault(" ".join(statement.split())[:300], [0, 0.0, 0.0])
        entry[0] += 1
        entry[1] += took
        entry[2] = max(entry[2], took)

    stop = threading.Event()
    try:
        event.listen(engine.sync_engine, "before_cursor_execute", before)
        event.listen(engine.sync_engine, "after_cursor_execute", after)
        natives = {t.native_id: t.name for t in threading.enumerate()}
        cpu_before, threads_before, started = _cpu_s(), _thread_cpu(), time.time()
        stacks = await asyncio.to_thread(_sample_stacks, seconds, stop)
        took = time.time() - started
        threads_after = _thread_cpu()
        natives.update({t.native_id: t.name for t in threading.enumerate()})
    finally:
        stop.set()
        event.remove(engine.sync_engine, "before_cursor_execute", before)
        event.remove(engine.sync_engine, "after_cursor_execute", after)
        _profiling.release()

    by_name: Counter = Counter()
    for tid, cpu in threads_after.items():
        by_name[natives.get(tid, f"native-{tid}")] += cpu - threads_before.get(tid, 0.0)
    threads = []
    for name, entry in stacks.items():
        busy = sum(entry["busy"].values())
        if not busy and by_name.get(name, 0) < 0.01:
            continue
        threads.append({
            "name": name, "cpu_s": round(by_name.get(name, 0.0), 2), "busy_samples": busy,
            "idle_samples": entry["idle"],
            "top": [{"samples": n, "stack": list(stack)} for stack, n in entry["busy"].most_common(8)]})
    threads.sort(key=lambda t: (t["cpu_s"], t["busy_samples"]), reverse=True)
    sql = sorted(statements.items(), key=lambda kv: kv[1][1], reverse=True)[:15]
    return {
        "seconds": round(took, 1),
        "cpu_percent_of_one_core": round((_cpu_s() - cpu_before) / took * 100, 1) if took else None,
        "threads": threads[:20],
        "sql": [{"statement": text, "count": n, "total_ms": round(total * 1000, 1), "max_ms": round(worst * 1000, 1)}
                for text, (n, total, worst) in sql],
        "sql_total_ms": round(sum(v[1] for v in statements.values()) * 1000, 1),
        "sql_statements": sum(v[0] for v in statements.values()),
        "requests": requests(since=started),
    }
