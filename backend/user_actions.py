"""Actions a user starts that take longer than a click: they run in the background.

A request checks and claims what it works on, hands the rest to start() and
answers at once; the page lists the action as in progress (GET /api/actions)
until it is done, and shows what came of it. Live 2026-12-09: nine video
duplicate groups kept within a minute ran inside their requests, side by
side; each copied and checked its file on the NAS and took 16–91 s. The
reverse proxy gave up after 60 s and the page looked as if the app had
crashed, while the work went on behind it.

One action at a time in each lane: file actions ("files") share the disks
and the database with the pipeline, and side by side they only slow each
other down; checking AI models ("ai") waits for the AI backend only. A
waiting action holds the debug keys it works on (held()), so a second click
on the same file is refused instead of queued twice.

An action lives in this process only. One a restart cut short leaves what it
claimed in the database (a duplicate group stays 'resolving' with its plan,
a deleted job keeps its files): each kind of action takes that up the way it
did before.
"""

import asyncio
import itertools
import logging
import uuid
from collections import deque
from datetime import datetime

logger = logging.getLogger("mediaassistant.user_actions")

_LOCKS: dict[str, asyncio.Lock] = {}  # lane -> one action at a time
_PENDING: dict[str, dict] = {}        # id -> action, in the order they were started
_FINISHED: deque = deque(maxlen=200)  # finished actions, oldest first
_SEQ = itertools.count(1)
_last_seq = 0
_TASKS: set[asyncio.Task] = set()


def new(page: str, action: str, name: str, keys=(), *, id: str | None = None, lane: str = "files") -> dict:
    """An action for start() / run(): `page` is where it is shown, `action`
    what it does (the label common.work.actions.<action>), `keys` the debug
    keys it works on, `lane` the queue it waits in."""
    return {"id": id or uuid.uuid4().hex, "page": page, "action": action, "name": name or "",
            "keys": sorted({k for k in keys if k}), "lane": lane, "state": "waiting",
            "since": datetime.now().isoformat(timespec="seconds"), "done": None, "total": None}


def held(keys) -> dict | None:
    """The waiting or running action that works on one of these debug keys."""
    keys = set(keys)
    return next((a for a in _PENDING.values() if keys & set(a["keys"])), None)


def progress(action: dict, done: int, total: int) -> None:
    action["done"], action["total"] = done, total


def start(action: dict, work) -> dict:
    """Run `work()` in the background, after the actions before it.

    `work` returns a notice for the page ({"tone": …, "text": …}) or None;
    an exception is shown as the action having failed. Returns the action.
    """
    _PENDING[action["id"]] = action
    task = asyncio.create_task(_run(action, work))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return action


async def run(action: dict, work):
    """Run `work()` now, after the actions before it, listed as in progress
    meanwhile — for callers that wait for the result (batch clean, resuming
    an interrupted duplicate resolution). Returns what `work()` returns."""
    _PENDING[action["id"]] = action
    try:
        return await _one_at_a_time(action, work)
    finally:
        _PENDING.pop(action["id"], None)


async def _one_at_a_time(action: dict, work):
    async with _LOCKS.setdefault(action["lane"], asyncio.Lock()):
        action["state"] = "running"
        return await work()


async def _run(action: dict, work) -> None:
    global _last_seq
    notice, failed = None, None
    try:
        notice = await _one_at_a_time(action, work)
    except Exception as exc:
        failed = f"{type(exc).__name__}: {exc}"
        logger.exception("user action %s (%s) failed", action["action"], action["name"])
    finally:
        # Off the pending list and onto the finished one in the same step:
        # a poll in between would see the action nowhere.
        _PENDING.pop(action["id"], None)
        _last_seq = next(_SEQ)
        _FINISHED.append({**action, "state": "finished", "seq": _last_seq,
                          "notice": notice, "failed": failed})
    if failed is not None:
        from system_logger import log_error
        await log_error("actions", f"Aktion abgebrochen: {action['action']} ({action['name']})", failed)


def status(page: str | None = None, after: int = 0, key: str | None = None) -> dict:
    """What is in progress and what finished after `after` (a seq of an
    earlier answer), for one page or one debug key."""
    def shown(a):
        return (page is None or a["page"] == page) and (key is None or key in a["keys"])

    pending, places = [], {}
    for a in _PENDING.values():
        # position: the place in its lane, which all pages share (1 = running)
        places[a["lane"]] = places.get(a["lane"], 0) + 1
        if shown(a):
            pending.append({**a, "position": places[a["lane"]]})
    finished = [a for a in _FINISHED if a["seq"] > after and shown(a)]
    return {"pending": pending, "finished": finished, "seq": _last_seq}


def wants_json(request) -> bool:
    """The page's fetch asks for JSON; a plain form post wants a redirect."""
    if request is None:
        return False
    return ("application/json" in request.headers.get("accept", "")
            or request.headers.get("x-requested-with", "") == "fetch")


async def message(section: str, key: str, **params) -> str:
    """A translated text in the configured UI language, its {placeholders} filled in."""
    text = (await texts(section)).get(key) or key
    for name, value in params.items():
        text = text.replace("{" + name + "}", "" if value is None else str(value))
    return text


async def texts(section: str) -> dict:
    """A section of the texts in the configured UI language."""
    from config import config_manager
    from i18n import DEFAULT_LANGUAGE, load_lang
    return load_lang(await config_manager.get("ui.language", DEFAULT_LANGUAGE)).get(section, {})


def note(code: str, tone: str = "error", **params) -> dict:
    """A message for a page: the text t.<section>.msg_<code> with its placeholders."""
    return {"code": code, "tone": tone, "params": {k: str(v)[:500] for k, v in params.items() if v is not None}}


async def told(section: str, note: dict | None) -> dict | None:
    """A note translated, for a finished action or the page's fetch."""
    if note is None:
        return None
    return {"code": note["code"], "tone": note["tone"], "params": note["params"],
            "text": await message(section, f"msg_{note['code']}", **note["params"])}


async def answer(request, url: str, section: str, note: dict | None = None, *, action: dict | None = None):
    """The answer to a button: JSON for the page's fetch (the action now in
    the background, or why nothing was started), else back to the page `url`
    with the message (msg, tone and its placeholders in the query)."""
    from urllib.parse import urlencode
    from fastapi.responses import JSONResponse, RedirectResponse
    if wants_json(request):
        return JSONResponse({"ok": action is not None, "action": action, "notice": await told(section, note)})
    if note is not None:
        url = f"{url}?{urlencode({'msg': note['code'], 'tone': note['tone'], **note['params']})}"
    return RedirectResponse(url=url, status_code=303)
