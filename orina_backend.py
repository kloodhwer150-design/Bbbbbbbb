import base64
from collections import defaultdict, deque
import hashlib
import hmac
import json
import os
from pathlib import Path
import threading
import time
from typing import Any
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field
import uvicorn

APP_NAME = "ORINA BOT Backend"
BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "change-me-in-production").encode("utf-8")

DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
DISCORD_REDIRECT_URI = (os.getenv("DISCORD_REDIRECT_URI") or "").strip()
GUILD_ID = int((os.getenv("GUILD_ID") or "1583842545463599176").strip() or "1583842545463599176")
OWNER_ID = int((os.getenv("OWNER_ID") or "0").strip() or "0")
ADMIN_IDS = {x.strip() for x in (os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
if OWNER_ID:
    ADMIN_IDS.add(str(OWNER_ID))

ALLOWED_ORIGINS = [
    o.strip()
    for o in (
        os.getenv("ALLOWED_ORIGINS")
        or "https://aurina-dashboard.onrender.com,https://aurina-dashboardd.onrender.com"
    ).split(",")
    if o.strip()
]

app = FastAPI(title=APP_NAME)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_LOCK = threading.Lock()
_QUEUES: dict[str, deque[dict[str, Any]]] = defaultdict(deque)
_INFLIGHT: dict[str, dict[str, Any]] = {}
_RESPONSES: dict[str, list[dict[str, Any]]] = defaultdict(list)
_BOT_STATS: dict[str, dict[str, Any]] = {}
_GUILDS_BY_TIER: dict[str, list[dict[str, Any]]] = defaultdict(list)


def _verify_bot_secret(
    authorization: str | None = Header(default=None),
    x_bot_secret: str | None = Header(default=None),
) -> None:
    if not BOT_SYNC_SECRET:
        return
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif x_bot_secret:
        token = x_bot_secret.strip()
    if not hmac.compare_digest(token, BOT_SYNC_SECRET):
        raise HTTPException(status_code=401, detail="Invalid bot sync secret")


def sign_session(data: dict[str, Any]) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(data).encode("utf-8")).decode("ascii")
    sig = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload.encode("utf-8")).decode("utf-8"))
    except Exception:
        return None
    if data.get("exp", 0) < time.time():
        return None
    return data


def require_auth(request: Request) -> dict[str, Any]:
    session = verify_session(request.cookies.get("orina_session"))
    if not session:
        raise HTTPException(status_code=401, detail="سجّل دخولك أولاً")
    return session


class DispatchPayload(BaseModel):
    guild_id: str
    command: str
    channel_id: str | int | None = None
    tier: str = "standard"
    data: dict[str, Any] = Field(default_factory=dict)


class BotStatsPayload(BaseModel):
    bot_name: str = "ORINA BOT"
    bot_tier: str = "standard"
    guilds_count: int = 0
    members_count: int = 0
    guilds: list[dict[str, Any]] = Field(default_factory=list)


class BotRespondPayload(BaseModel):
    command_id: str
    guild_id: str = ""
    command: str = ""
    ok: bool = True
    message: str = ""


class BotAckPayload(BaseModel):
    ids: list[str] = Field(default_factory=list)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "secret_enabled": bool(BOT_SYNC_SECRET),
        "bots": _BOT_STATS,
        "queues": {k: len(v) for k, v in _QUEUES.items()},
    }


@app.get("/auth/discord/login")
def discord_login():
    if not DISCORD_CLIENT_ID or not DISCORD_REDIRECT_URI:
        raise HTTPException(status_code=500, detail="إعدادات OAuth2 غير مكتملة")
    params = urlencode(
        {
            "client_id": DISCORD_CLIENT_ID,
            "redirect_uri": DISCORD_REDIRECT_URI,
            "response_type": "code",
            "scope": "identify guilds",
        }
    )
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@app.get("/auth/discord/callback")
async def discord_callback(code: str, request: Request):
    async with httpx.AsyncClient(timeout=15.0) as client:
        tok = await client.post(
            "https://discord.com/api/oauth2/token",
            data={
                "client_id": DISCORD_CLIENT_ID,
                "client_secret": DISCORD_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": DISCORD_REDIRECT_URI,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if tok.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبادل الرمز")
        access = tok.json()["access_token"]
        headers = {"Authorization": f"Bearer {access}"}
        user = (await client.get("https://discord.com/api/users/@me", headers=headers)).json()
        guilds = (await client.get("https://discord.com/api/users/@me/guilds", headers=headers)).json()

    uid = str(user["id"])
    session_data = {
        "user_id": uid,
        "username": user.get("username"),
        "avatar": user.get("avatar"),
        "in_guild": any(str(g.get("id")) == str(GUILD_ID) for g in guilds) if isinstance(guilds, list) else False,
        "is_admin": uid in ADMIN_IDS,
        "exp": int(time.time()) + 86400 * 7,
    }
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    resp = RedirectResponse("/")
    resp.set_cookie(
        "orina_session",
        sign_session(session_data),
        httponly=True,
        secure=is_https,
        samesite="lax",
        path="/",
        max_age=86400 * 7,
    )
    return resp


@app.get("/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    session = verify_session(request.cookies.get("orina_session"))
    if not session:
        return {"authenticated": False, "is_admin": False}
    uid = str(session["user_id"])
    return {"authenticated": True, **session, "is_admin": uid in ADMIN_IDS}


@app.get("/api/dashboard/status")
def dashboard_status(tier: str = Query(default="standard")) -> dict[str, Any]:
    t = (tier or "standard").strip().lower()
    with _LOCK:
        bot_info = _BOT_STATS.get(t) or next(iter(_BOT_STATS.values()), None)
        guilds = _GUILDS_BY_TIER.get(t) or [g for lst in _GUILDS_BY_TIER.values() for g in lst]
        queue_len = len(_QUEUES.get(t, ()))
    return {
        "ok": True,
        "tier": t,
        "bot": bot_info,
        "guilds": guilds,
        "queue_length": queue_len,
    }


@app.post("/api/dashboard/dispatch")
def dispatch_command(payload: DispatchPayload, session: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    tier = (payload.tier or "standard").strip().lower()
    cmd_id = f"cmd_{int(time.time() * 1000)}_{os.urandom(3).hex()}"
    item = {
        "id": cmd_id,
        "guild_id": str(payload.guild_id).strip(),
        "command": payload.command.strip(),
        "channel_id": str(payload.channel_id or "").strip(),
        "data": payload.data or {},
        "requested_by": str(session["user_id"]),
        "created_at": time.time(),
    }
    with _LOCK:
        _QUEUES[tier].append(item)
    return {"ok": True, "id": cmd_id, "tier": tier}


@app.get("/api/dashboard/responses")
def get_responses(guild_id: str = Query(default=""), session: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    gid = guild_id.strip()
    with _LOCK:
        rows = list(_RESPONSES.get(gid, [])) if gid else [r for lst in _RESPONSES.values() for r in lst]
    return {"responses": rows[-50:]}


@app.post("/api/bot/stats", dependencies=[Depends(_verify_bot_secret)])
def bot_stats(payload: BotStatsPayload) -> dict[str, Any]:
    tier = (payload.bot_tier or "standard").strip().lower()
    with _LOCK:
        _BOT_STATS[tier] = {
            "bot_name": payload.bot_name,
            "bot_tier": tier,
            "guilds_count": payload.guilds_count,
            "members_count": payload.members_count,
            "updated_at": time.time(),
        }
        if payload.guilds:
            _GUILDS_BY_TIER[tier] = payload.guilds[:200]
    return {"ok": True}


@app.get("/api/bot/poll", dependencies=[Depends(_verify_bot_secret)])
def bot_poll(tier: str = Query(default="standard"), limit: int = Query(default=20, ge=1, le=50)) -> dict[str, Any]:
    t = (tier or "standard").strip().lower()
    pulled: list[dict[str, Any]] = []
    with _LOCK:
        q = _QUEUES[t]
        while q and len(pulled) < limit:
            item = q.popleft()
            _INFLIGHT[item["id"]] = item
            pulled.append(item)
    return {"commands": pulled}


@app.post("/api/bot/respond", dependencies=[Depends(_verify_bot_secret)])
def bot_respond(payload: BotRespondPayload) -> dict[str, Any]:
    rec = {
        "command_id": payload.command_id,
        "guild_id": payload.guild_id,
        "command": payload.command,
        "ok": payload.ok,
        "message": payload.message,
        "ts": time.time(),
    }
    gid = payload.guild_id.strip()
    with _LOCK:
        _RESPONSES[gid].append(rec)
        _RESPONSES[gid] = _RESPONSES[gid][-100:]
    return {"ok": True}


@app.post("/api/bot/ack", dependencies=[Depends(_verify_bot_secret)])
def bot_ack(payload: BotAckPayload) -> dict[str, Any]:
    with _LOCK:
        for cid in payload.ids:
            _INFLIGHT.pop(cid, None)
    return {"ok": True, "acked": len(payload.ids)}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    html_path = Path("index.html")
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    return "<h1>ORINA BOT Backend Running</h1>"


if __name__ == "__main__":
    port = int((os.getenv("PORT") or "10000").strip() or "10000")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
