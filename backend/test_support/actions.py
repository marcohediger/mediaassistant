"""Buttons whose work runs in the background (user_actions.py), seen from a test.

A test process cannot wait on the app's tasks; it asks GET /api/actions until
nothing is pending any more and reads what the finished actions reported.
"""

import asyncio
import time
from urllib.parse import parse_qs, urlparse

import httpx

APP = "http://localhost:8000"


async def settle() -> None:
    """In the test's own process (endpoints called directly): wait until the
    actions they started there are done."""
    import user_actions
    while user_actions._TASKS:
        await asyncio.gather(*list(user_actions._TASKS), return_exceptions=True)


async def seq(base: str = APP) -> int:
    """The newest finished action so far: pass it as `after` to wait_actions."""
    async with httpx.AsyncClient(timeout=30) as c:
        return (await c.get(f"{base}/api/actions")).json()["seq"]


async def wait_actions(after: int = 0, *, timeout: float = 600, base: str = APP) -> list[dict]:
    """Wait until no action is pending; the actions finished after `after`."""
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=30) as c:
        while True:
            data = (await c.get(f"{base}/api/actions", params={"after": after})).json()
            if not data["pending"] or time.monotonic() > deadline:
                return data["finished"]
            await asyncio.sleep(0.5)


async def wait_action(action_id: str, *, timeout: float = 600, base: str = APP) -> dict | None:
    """The finished entry of one action (None if it vanished or timed out)."""
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=30) as c:
        while time.monotonic() < deadline:
            data = (await c.get(f"{base}/api/actions")).json()
            done = next((f for f in data["finished"] if f["id"] == action_id), None)
            if done is not None:
                return done
            if not any(a["id"] == action_id for a in data["pending"]):
                return None
            await asyncio.sleep(0.5)
    return None


def as_query(notice: dict | None) -> dict:
    """A finished action's notice in the shape of a redirect's message query."""
    if not notice:
        return {}
    return {"msg": notice["code"], "tone": notice["tone"], **(notice.get("params") or {})} \
        if notice.get("code") else {"tone": notice.get("tone"), "text": notice.get("text")}


async def post_form(path: str, data, *, base: str = APP, timeout: float = 600) -> tuple[int, dict]:
    """A form post as a page without JavaScript sends it: (status, message).

    The message is the one of the redirect when nothing was started (a
    refusal), else the one of the action the post started, once it is done
    ({} when it reported nothing)."""
    before = await seq(base)
    async with httpx.AsyncClient(timeout=120, follow_redirects=False) as c:
        r = await c.post(f"{base}{path}", data=data)
    query = {k: v[0] for k, v in parse_qs(urlparse(r.headers.get("location", "")).query).items()}
    if query.get("msg"):
        return r.status_code, query
    finished = await wait_actions(before, timeout=timeout, base=base)
    last = next((f for f in reversed(finished) if f.get("notice") or f.get("failed")), None)
    if last is None:
        return r.status_code, {}
    if last.get("failed"):
        return r.status_code, {"msg": "failed", "detail": last["failed"]}
    return r.status_code, as_query(last["notice"])
