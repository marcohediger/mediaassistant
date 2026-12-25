"""OIDC authentication routes: login, callback, waiting page, logout.

The provider may be slow: on live it runs on the same NAS as the pipeline and
needs a minute or more per answer while large videos are copied. So nothing
here waits for it inside a request (the reverse proxy gives up after 60 s):
the work runs as a task, the browser gets a waiting page that asks again.
"""

import asyncio
import logging
import secrets
import time
from urllib.parse import quote, urlsplit

import httpx
from fastapi import APIRouter, Request
from starlette.responses import RedirectResponse

import system_logger
from auth import (
    AUTH_MODE, OIDC_ISSUER, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET,
    OIDC_REDIRECT_URI, OIDC_SCOPES, OIDC_ALLOWED_USERS,
    SESSION_LIFETIME_HOURS,
)

logger = logging.getLogger("mediaassistant.auth.oidc")
router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_TIMEOUT_S = 180      # how long the provider may take to confirm a login
_ANSWER_WITHIN_S = 3       # after that the browser gets the waiting page
_LOG_EVERY_S = 60          # one system log entry per kind of error
ERRORS = ("denied", "timeout", "unreachable", "failed", "expired")  # i18n: login.<code>

# Logins waiting for the provider: id in the session cookie → (started, task).
# In memory: the app is one process, and a restart only costs a new login.
_logins: dict[str, tuple[float, asyncio.Task]] = {}
_metadata: asyncio.Task | None = None
_log_tasks: set[asyncio.Task] = set()
_last_logged: dict[str, float] = {}

# ---------------------------------------------------------------------------
# Register OIDC provider (only when OIDC mode is active)
# ---------------------------------------------------------------------------
oauth = None
if AUTH_MODE == "oidc" and OIDC_ISSUER and OIDC_CLIENT_ID:
    from authlib.integrations.starlette_client import OAuth

    oauth = OAuth()

    # Normalize issuer URL
    issuer = OIDC_ISSUER.rstrip("/")
    metadata_url = issuer
    if not metadata_url.endswith("/.well-known/openid-configuration"):
        metadata_url = f"{issuer}/.well-known/openid-configuration"

    oauth.register(
        name="sso",
        server_metadata_url=metadata_url,
        client_id=OIDC_CLIENT_ID,
        client_secret=OIDC_CLIENT_SECRET,
        # httpx gives up after 5 s by default
        client_kwargs={"scope": OIDC_SCOPES, "timeout": LOGIN_TIMEOUT_S},
    )
    logger.info("OIDC provider registered: %s (client: %s)", issuer, OIDC_CLIENT_ID)
else:
    if AUTH_MODE == "oidc":
        logger.error("OIDC mode enabled but OIDC_ISSUER or OIDC_CLIENT_ID not set!")


def _get_redirect_uri(request: Request) -> str:
    """Return the OIDC redirect URI, preferring explicit config."""
    if OIDC_REDIRECT_URI:
        return OIDC_REDIRECT_URI
    # Auto-derive from request
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.url.netloc)
    return f"{scheme}://{host}/auth/callback"


def _safe_next(url: str | None) -> str:
    """The page to return to: a path of this app, else the start page."""
    url = url or "/"
    parts = urlsplit(url)
    if (parts.scheme or parts.netloc or not url.startswith("/") or url.startswith(("//", "/auth/"))
            or "\\" in url or any(ord(c) < 32 for c in url)):
        return "/"
    return url


def _error_code(exc: BaseException) -> str:
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout"
    if isinstance(exc, httpx.TransportError):
        return "unreachable"
    return "failed"


def _log_failure(code: str, exc: BaseException) -> None:
    """Into the system log, without waiting for it: the database is on the
    same busy disks. At most once a minute per kind, the pages are public."""
    logger.error("OIDC login failed (%s): %s: %s", code, type(exc).__name__, exc)
    now = time.monotonic()
    if now - _last_logged.get(code, float("-inf")) < _LOG_EVERY_S:
        return
    _last_logged[code] = now
    text = {"timeout": f"SSO-Server hat nicht innert {LOGIN_TIMEOUT_S} s geantwortet",
            "unreachable": "SSO-Server nicht erreichbar"}.get(code, "Anmeldung am SSO-Server fehlgeschlagen")
    task = asyncio.create_task(system_logger.log_warning("auth", text, f"{type(exc).__name__}: {exc}"))
    _log_tasks.add(task)
    task.add_done_callback(_log_tasks.discard)


def _to_login(request: Request, code: str) -> RedirectResponse:
    target = _safe_next(request.session.get("next"))
    return RedirectResponse(url=f"/auth/login?error={code}&next={quote(target, safe='/')}")


async def _waiting_page(request: Request, url: str):
    from template_engine import render
    response = await render(request, "login.html", {"refresh_url": url})
    response.headers["Cache-Control"] = "no-store"
    return response


async def _metadata_loaded() -> bool:
    """Whether the provider's metadata is there (loaded once per start).
    False: still loading. Raises when loading failed; the next call retries."""
    global _metadata
    if _metadata is None:
        _metadata = asyncio.create_task(asyncio.wait_for(oauth.sso.load_server_metadata(), LOGIN_TIMEOUT_S))
    task = _metadata
    done, _ = await asyncio.wait({task}, timeout=_ANSWER_WITHIN_S)
    if not done:
        return False
    if task.exception() is not None:
        if _metadata is task:
            _metadata = None
        raise task.exception()
    return True


@router.get("/login")
async def login(request: Request, next: str = "/", logged_out: str = "", error: str = ""):
    """Show login screen."""
    if AUTH_MODE != "oidc" or oauth is None:
        return RedirectResponse(url="/")

    from template_engine import render

    # render() brings language and theme; the page used to be German and
    # dark only. The template translates the error code.
    return await render(request, "login.html", {
        "next_url": _safe_next(next),
        "logged_out": bool(logged_out),
        "error": error if error in ERRORS else "",
    })


@router.get("/sso")
async def sso_redirect(request: Request, next: str = "/"):
    """Redirect to OIDC provider for authentication."""
    if AUTH_MODE != "oidc" or oauth is None:
        return RedirectResponse(url="/")

    # Store the target URL so we can redirect after callback
    target = request.session["next"] = _safe_next(next)
    try:
        if not await _metadata_loaded():
            return await _waiting_page(request, f"/auth/sso?next={quote(target, safe='/')}")
        return await oauth.sso.authorize_redirect(request, _get_redirect_uri(request))
    except Exception as e:
        code = _error_code(e)
        _log_failure(code, e)
        return _to_login(request, code)


async def _fetch_userinfo(request: Request) -> dict:
    """Redeem the code of a callback for the claims of the user."""
    token = await oauth.sso.authorize_access_token(request)
    # From the id_token, else from the userinfo endpoint
    userinfo = token.get("userinfo") or await oauth.sso.userinfo(request=request, token=token)
    if not userinfo:
        raise ValueError("no userinfo in the token response")
    return dict(userinfo)


@router.get("/callback")
async def callback(request: Request):
    """Handle OIDC provider callback after successful authentication."""
    if AUTH_MODE != "oidc" or oauth is None:
        return RedirectResponse(url="/")

    # Only the browser that started this login may finish it, and only once.
    state = request.query_params.get("state") or ""
    if not await oauth.sso.framework.get_state_data(request.session, state):
        logger.warning("OIDC callback without a login of this browser")
        return _to_login(request, "expired")

    # The task gets a session of its own: this one is written to the cookie
    # with the answer, long before the task is done.
    own = Request({**request.scope, "session": dict(request.session)})
    await oauth.sso.framework.clear_state_data(request.session, state)

    now = time.monotonic()
    for old, (started, _) in list(_logins.items()):
        if now - started > LOGIN_TIMEOUT_S + 600:  # the browser never came back
            del _logins[old]
    login_id = secrets.token_urlsafe(24)
    _logins[login_id] = (now, asyncio.create_task(asyncio.wait_for(_fetch_userinfo(own), LOGIN_TIMEOUT_S)))
    request.session["login"] = login_id
    return await _finish_login(request)


@router.get("/wait")
async def wait(request: Request):
    """The waiting page asks here whether the provider has answered."""
    if AUTH_MODE != "oidc" or oauth is None:
        return RedirectResponse(url="/")
    return await _finish_login(request)


async def _finish_login(request: Request):
    login_id = request.session.get("login")
    if login_id not in _logins:
        request.session.pop("login", None)
        return _to_login(request, "expired")
    task = _logins[login_id][1]
    done, _ = await asyncio.wait({task}, timeout=_ANSWER_WITHIN_S)
    if not done:
        return await _waiting_page(request, "/auth/wait")
    _logins.pop(login_id, None)
    del request.session["login"]
    if task.exception() is not None:
        code = _error_code(task.exception())
        _log_failure(code, task.exception())
        return _to_login(request, code)
    userinfo = task.result()

    # Extract claims
    username = (
        userinfo.get("preferred_username")
        or userinfo.get("sub")
        or userinfo.get("email", "unknown")
    )
    display_name = userinfo.get("name", "")
    email = userinfo.get("email", "")

    # Check allowed users list (if configured)
    if OIDC_ALLOWED_USERS:
        allowed = [u.lower() for u in OIDC_ALLOWED_USERS]
        if (username.lower() not in allowed
                and email.lower() not in allowed
                and userinfo.get("sub", "").lower() not in allowed):
            logger.warning("OIDC access denied for user: %s (%s)", username, email)
            return _to_login(request, "denied")

    # Store in session
    request.session["user"] = username
    request.session["user_name"] = display_name
    request.session["user_email"] = email
    request.session["exp"] = int(time.time()) + (SESSION_LIFETIME_HOURS * 3600)

    logger.info("OIDC login successful: %s (%s)", username, email)

    # Redirect to original target
    return RedirectResponse(url=_safe_next(request.session.pop("next", "/")))


@router.get("/logout")
async def logout(request: Request):
    """Clear session and redirect to login screen."""
    username = request.session.get("user", "unknown")
    request.session.clear()
    logger.info("User logged out: %s", username)

    # Try RP-initiated logout if the provider supports it
    if oauth is not None:
        try:
            loaded = await _metadata_loaded()
            end_session_url = oauth.sso.server_metadata.get("end_session_endpoint") if loaded else None
            if end_session_url:
                redirect_uri = _get_redirect_uri(request).replace("/callback", "/login")
                return RedirectResponse(
                    url=f"{end_session_url}?post_logout_redirect_uri={redirect_uri}"
                )
        except Exception as e:
            logger.warning("OIDC logout at the provider skipped: %s", e)

    return RedirectResponse(url="/auth/login?logged_out=1")
