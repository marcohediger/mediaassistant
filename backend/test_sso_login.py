"""SSO login against a slow, unreachable or refusing provider.

Live 2026-12-25: the NAS was busy with large videos, its SSO server took 33 to
more than 90 s per answer. MediaAssistant gave up the token request after 5 s
(the default of httpx) and sent the user back to the login page without a word.

The app's own login routes and middleware run here on a port of their own (not
main.py: a second worker on the same database), the provider is a stand-in
with real HTTP and signed tokens whose answers can be delayed.

  A  fast provider: logged in, back to the page asked for (with its query)
  B  slow token, slow keys: a waiting page, then logged in
  C  no answer at all: a message on the login page and in the system log
  D  provider unreachable / slow before the redirect
  E  refused user, foreign or reused waiting page, targets outside the app

docker exec mediaassistant-dev python /app/test_sso_login.py
"""
import asyncio
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, "/app")
os.chdir("/app")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


IDP_PORT, APP_PORT = free_port(), free_port()
IDP, APP = f"http://127.0.0.1:{IDP_PORT}", f"http://127.0.0.1:{APP_PORT}"
os.environ.update(AUTH_MODE="oidc", OIDC_ISSUER=IDP, OIDC_CLIENT_ID="ma-test", OIDC_CLIENT_SECRET="stand-in",
                  OIDC_REDIRECT_URI=f"{APP}/auth/callback", OIDC_SCOPES="openid profile email",
                  OIDC_ALLOWED_USERS="anna", SESSION_SECRET="test-sso-login")

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from joserfc import jwt  # noqa: E402
from joserfc.jwk import KeySet, RSAKey  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402

from auth import AuthMiddleware, get_session_secret  # noqa: E402
from database import async_session  # noqa: E402
from models import SystemLog  # noqa: E402
from routers import auth_oidc  # noqa: E402

KEY = RSAKey.generate_key(2048, {"kid": "k1", "use": "sig", "alg": "RS256"})
results: list[bool] = []


def report(name: str, ok: bool, detail: str = "") -> None:
    results.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" -- {detail}" if detail else ""), flush=True)


class Provider(BaseHTTPRequestHandler):
    delay: dict[str, float] = {}
    user = "anna"
    nonces: dict[str, str] = {}
    calls: list[str] = []

    def log_message(self, *a):
        pass

    def answer(self, data: dict, status: int = 200):
        body = json.dumps(data).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the client gave up waiting

    def do_GET(self):
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.calls.append(url.path)
        time.sleep(self.delay.get(url.path, 0))
        if url.path == "/.well-known/openid-configuration":
            self.answer({"issuer": IDP, "authorization_endpoint": f"{IDP}/authorize", "token_endpoint": f"{IDP}/token",
                         "jwks_uri": f"{IDP}/jwks", "id_token_signing_alg_values_supported": ["RS256"]})
        elif url.path == "/jwks":
            self.answer(KeySet([KEY]).as_dict(private=False))
        elif url.path == "/authorize":
            code = f"code{len(self.nonces)}"
            self.nonces[code] = q["nonce"]
            self.send_response(302)
            self.send_header("Location", q["redirect_uri"] + "?" + urlencode({"code": code, "state": q["state"]}))
            self.end_headers()
        else:
            self.answer({}, 404)

    def do_POST(self):
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
        self.calls.append("/token")
        time.sleep(self.delay.get("/token", 0))
        nonce = self.nonces.pop(form.get("code", ""), None)  # a code works once
        if nonce is None:
            return self.answer({"error": "invalid_grant"}, 400)
        now = int(time.time())
        claims = {"iss": IDP, "aud": "ma-test", "sub": self.user, "preferred_username": self.user, "name": "Anna Test",
                  "email": f"{self.user}@example.invalid", "nonce": nonce, "iat": now, "exp": now + 300}
        self.answer({"access_token": "t", "token_type": "Bearer", "expires_in": 300,
                     "id_token": jwt.encode({"alg": "RS256", "kid": "k1"}, claims, KEY)})


app = FastAPI()
app.add_middleware(AuthMiddleware)
app.add_middleware(SessionMiddleware, secret_key=get_session_secret())
app.include_router(auth_oidc.router)


@app.get("/{path:path}")
async def page(request: Request, path: str):
    return {"user": request.state.user, "path": request.url.path, "query": request.url.query}


class Login:
    """What a browser does: follow redirects and the refresh of the waiting page."""

    def __init__(self):
        self.client = httpx.AsyncClient(base_url=APP, timeout=60, follow_redirects=False)
        self.waited, self.slowest, self.outside = 0, 0.0, None

    async def open(self, url: str, limit_s: float = 40) -> httpx.Response:
        end = time.monotonic() + limit_s
        while True:
            t = time.monotonic()
            r = await self.client.get(url)
            if url.startswith("/") or url.startswith(APP):
                self.slowest = max(self.slowest, time.monotonic() - t)
            if r.is_redirect:
                url = str(httpx.URL(str(r.request.url)).join(r.headers["location"]))
                if not url.startswith((APP, IDP)):
                    self.outside = url
                    return r
                continue
            m = re.search(r'http-equiv="refresh" content="(\d+);\s*url=([^"]+)"', r.text)
            if not m or time.monotonic() > end:
                return r
            self.waited += 1
            await asyncio.sleep(int(m.group(1)))
            url = m.group(2)

    async def sso(self, target: str = "/", **kw) -> httpx.Response:
        """Open a page without a session, press the button on the login page."""
        r = await self.open(target)
        m = re.search(r'href="(/auth/sso\?[^"]*)"', r.text)
        return await self.open(m.group(1).replace("&amp;", "&"), **kw) if m else r


def user_of(r: httpx.Response) -> str | None:
    try:
        return r.json().get("user")
    except ValueError:
        return None


def alert(r: httpx.Response) -> str:
    m = re.search(r'role="alert".*?ui-alert-text">(.*?)</p>', r.text, re.S)
    return m.group(1).strip() if m else ""


def forget_provider(keys_only: bool = False) -> None:
    """As after a restart of the app: metadata and keys not loaded yet."""
    if keys_only:
        auth_oidc.oauth.sso.server_metadata.pop("jwks", None)
        return
    auth_oidc.oauth.sso.server_metadata.clear()
    auth_oidc._metadata = None


async def logged(since_id: int, text: str) -> str | None:
    for _ in range(20):
        async with async_session() as session:
            row = (await session.execute(select(SystemLog.message, SystemLog.detail).where(
                SystemLog.id > since_id, SystemLog.source == "auth", SystemLog.message.like(f"%{text}%")))).first()
        if row:
            return f"{row[0]} | {row[1]}"
        await asyncio.sleep(0.25)
    return None


async def last_log_id() -> int:
    async with async_session() as session:
        return (await session.execute(select(SystemLog.id).order_by(SystemLog.id.desc()).limit(1))).scalar() or 0


async def main() -> int:
    first_log = await last_log_id()
    provider = ThreadingHTTPServer(("127.0.0.1", IDP_PORT), Provider)
    provider.daemon_threads = True
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=APP_PORT, log_level="critical"))
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    try:
        print("\nA  schneller SSO-Server")
        b = Login()
        r = await b.sso("/logs?status=error&page=2")
        report("A1 angemeldet", user_of(r) == "anna", r.text[:120])
        report("A2 zurück auf der gewünschten Seite, samt allen Parametern",
               r.request.url.path == "/logs" and r.request.url.query == b"status=error&page=2", str(r.request.url))
        report("A3 ohne Warteseite", b.waited == 0, f"{b.waited}")
        r = await b.client.get("/logs")
        report("A4 die Sitzung bleibt", user_of(r) == "anna")

        print("\nB  SSO-Server braucht länger als 5 s")
        Provider.delay = {"/token": 7, "/jwks": 6}
        forget_provider(keys_only=True)
        b = Login()
        r = await b.sso("/duplicates")
        report("B1 angemeldet trotz 13 s Wartezeit", user_of(r) == "anna", alert(r) or r.text[:80].replace("\n", " "))
        report("B2 dabei eine Warteseite", b.waited >= 1, f"{b.waited}")
        report("B3 jede Antwort an den Browser kommt rasch (Reverse Proxy: 60 s)", b.slowest < 5, f"{b.slowest:.1f}s")
        report("B4 der Code wird nur einmal eingelöst", Provider.calls.count("/token") == 2, f"{Provider.calls.count('/token')}")

        print("\nC  SSO-Server antwortet nie")
        old = getattr(auth_oidc, "LOGIN_TIMEOUT_S", None)
        auth_oidc.LOGIN_TIMEOUT_S = 6
        Provider.delay = {"/token": 25}
        since = await last_log_id()
        b = Login()
        r = await b.sso("/")
        report("C1 Anmeldeseite nennt den Grund", "SSO" in alert(r) and user_of(r) is None, alert(r) or "keine Meldung")
        report("C2 Eintrag im Systemlog", bool(await logged(since, "SSO")), str(await logged(since, "SSO")))
        auth_oidc.LOGIN_TIMEOUT_S = old

        print("\nD  SSO-Server vor der Weiterleitung")
        Provider.delay = {"/.well-known/openid-configuration": 7}
        forget_provider()
        b = Login()
        r = await b.sso("/")
        report("D1 langsam: angemeldet", user_of(r) == "anna", f"HTTP {r.status_code} {alert(r)}")
        Provider.delay = {}
        forget_provider()
        good = auth_oidc.oauth.sso._server_metadata_url
        auth_oidc.oauth.sso._server_metadata_url = f"http://127.0.0.1:{free_port()}/.well-known/openid-configuration"
        b = Login()
        r = await b.sso("/")
        report("D2 nicht erreichbar: Meldung statt Serverfehler", r.status_code == 200 and "SSO" in alert(r),
               f"HTTP {r.status_code} {alert(r)}")
        auth_oidc.oauth.sso._server_metadata_url = good
        r = await b.sso("/")
        report("D3 wieder da: Anmeldung geht ohne Neustart", user_of(r) == "anna", alert(r))

        print("\nE  Zugriff")
        Provider.user = "bert"
        b = Login()
        r = await b.sso("/")
        report("E1 nicht erlaubter Benutzer: abgelehnt mit Meldung", user_of(r) is None and bool(alert(r)), alert(r))
        r = await b.client.get("/logs")
        report("E2 und ohne Sitzung", r.is_redirect, f"HTTP {r.status_code}")
        Provider.user = "anna"
        b = Login()
        r = await b.open("/auth/wait")
        report("E3 Warteseite ohne laufende Anmeldung meldet niemanden an",
               user_of(r) is None and user_of(await b.open("/logs")) is None, f"HTTP {r.status_code}")
        b = Login()
        r = await b.open("/auth/callback?code=x&state=y")
        report("E4 Rückkehr ohne eigene Anfrage: Meldung, keine Sitzung", user_of(r) is None and bool(alert(r)), alert(r))
        for n, target in enumerate(("//evil.invalid/x", "https://evil.invalid/x", "/\\evil.invalid", "/auth/logout"), 5):
            b = Login()
            r = await b.open("/auth/sso?" + urlencode({"next": target}))
            report(f"E{n} Ziel {target} → Startseite", b.outside is None and user_of(r) == "anna"
                   and r.request.url.path == "/", b.outside or str(r.request.url.path))
    finally:
        server.should_exit = True
        await serving
        provider.shutdown()
        async with async_session() as session:
            await session.execute(delete(SystemLog).where(SystemLog.id > first_log, SystemLog.source == "auth"))
            await session.commit()
    print("=" * 60)
    print(f"{sum(results)}/{len(results)} bestanden")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
