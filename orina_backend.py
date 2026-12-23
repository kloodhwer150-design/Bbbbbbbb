import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import time
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field

BOT_BRAND = "𝐎𝐑𝐈𝐍𝐀 𝐁𝐎𝐓"
DATA_DIR = Path((os.getenv("DATA_DIR") or ".").strip())
SUBS_FILE = Path((os.getenv("SUBS_FILE_PATH") or str(DATA_DIR / "orina_subscriptions.json")).strip())
SYNC_STATE_FILE = Path((os.getenv("SYNC_STATE_FILE_PATH") or str(DATA_DIR / "orina_backend_state.json")).strip())

GUILD_ID = int((os.getenv("GUILD_ID") or "1583842545463599176").strip() or "1583842545463599176")
CHANNEL_MAP = {
    "rating": int((os.getenv("RATING_CHANNEL_ID") or "1585014992695074928").strip() or "1585014992695074928"),
    "suggestion": int((os.getenv("SUGGESTION_CHANNEL_ID") or "1583896276536393890").strip() or "1583896276536393890"),
    "issue": int((os.getenv("ISSUE_CHANNEL_ID") or "1583893605834031255").strip() or "1583893605834031255"),
}
TITLES_MAP = {
    "rating": f"⭐ تقييم جديد — {BOT_BRAND}",
    "suggestion": f"💡 اقتراح جديد — {BOT_BRAND}",
    "issue": f"🛠️ بلاغ مشكلة — {BOT_BRAND}",
}
COLORS_MAP = {
    "rating": 0xF59E0B,
    "suggestion": 0x1D4ED8,
    "issue": 0xDC2626,
}

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()
DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
DISCORD_REDIRECT_URI = (os.getenv("DISCORD_REDIRECT_URI") or "").strip()
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "change-me-in-production").encode("utf-8")
ADMIN_IDS = {x.strip() for x in (os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
ONLINE_WINDOW_SECONDS = int((os.getenv("BOT_ONLINE_WINDOW") or "30").strip() or "30")
COOKIE_NAME = "orina_session"

ALLOWED_ORIGINS = [
    o.strip()
    for o in (
        os.getenv("ALLOWED_ORIGINS")
        or "https://aurina-dashboard.onrender.com,https://aurina-dashboardd.onrender.com"
    ).split(",")
    if o.strip()
]

app = FastAPI(title=f"{BOT_BRAND} Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_subs() -> dict:
    raw = _load_json(SUBS_FILE, {})
    return raw if isinstance(raw, dict) else {}


def save_subs(data: dict) -> None:
    _save_json(SUBS_FILE, data)


def load_state() -> dict:
    raw = _load_json(SYNC_STATE_FILE, {})
    if not isinstance(raw, dict):
        raw = {}
    raw.setdefault("bot_stats", {"bot_name": BOT_BRAND, "guilds_count": 0, "members_count": 0, "last_seen": 0.0})
    raw.setdefault("queue", [])
    raw.setdefault("responses", [])
    return raw


def save_state(data: dict) -> None:
    _save_json(SYNC_STATE_FILE, data)


def is_prime_active(record: dict | None) -> bool:
    if not record or not record.get("prime"):
        return False
    exp = record.get("prime_expires_at")
    if not exp:
        return True
    try:
        return datetime.fromisoformat(exp) > datetime.now(timezone.utc)
    except Exception:
        return False


def user_has_prime(user_id: int | str) -> bool:
    uid = str(user_id)
    if uid in ADMIN_IDS:
        return True
    return is_prime_active(load_subs().get(uid))


def upsert_registered_user(session_data: dict) -> dict:
    subs = load_subs()
    uid = str(session_data["user_id"])
    existing = subs.get(uid, {})
    subs[uid] = {
        "user_id": uid,
        "username": session_data.get("username") or existing.get("username") or "مستخدم",
        "avatar": session_data.get("avatar") or existing.get("avatar"),
        "in_guild": bool(session_data.get("in_guild", existing.get("in_guild", False))),
        "is_admin": uid in ADMIN_IDS,
        "prime": bool(existing.get("prime", False)),
        "prime_expires_at": existing.get("prime_expires_at"),
        "last_login": datetime.now(timezone.utc).isoformat(),
    }
    save_subs(subs)
    return subs[uid]


def sign_session(data: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(data).encode("utf-8")).decode("ascii")
    sig = hmac.new(SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session(token: str | None) -> dict | None:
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


def require_auth(request: Request) -> dict:
    session = verify_session(request.cookies.get(COOKIE_NAME))
    if not session:
        raise HTTPException(status_code=401, detail="سجّل دخولك بحساب Discord أولاً")
    return session


def require_controller(request: Request) -> dict:
    session = require_auth(request)
    if ADMIN_IDS and str(session.get("user_id")) not in ADMIN_IDS:
        raise HTTPException(status_code=403, detail="حسابك غير مخوّل للتحكم بالداشبورد")
    return session


def verify_bot_secret(
    x_bot_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    if not BOT_SYNC_SECRET:
        return
    token = (x_bot_secret or "").strip()
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not hmac.compare_digest(token, BOT_SYNC_SECRET):
        raise HTTPException(status_code=401, detail="رمز مزامنة البوت غير صحيح")


def get_bot_status() -> dict:
    state = load_state()
    stats = state.get("bot_stats") or {}
    last_seen = float(stats.get("last_seen") or 0.0)
    age = max(0.0, time.time() - last_seen) if last_seen > 0 else None
    online = bool(last_seen > 0 and age <= ONLINE_WINDOW_SECONDS)
    return {
        "online": online,
        "bot_configured": bool(online or BOT_TOKEN),
        "last_seen": last_seen,
        "seconds_ago": round(age, 1) if age is not None else None,
        "bot_name": stats.get("bot_name") or BOT_BRAND,
        "guilds_count": int(stats.get("guilds_count") or 0),
        "members_count": int(stats.get("members_count") or 0),
    }


@app.get("/health")
def health():
    return {"status": "ok", **get_bot_status()}


@app.get("/api/bot/status")
def api_bot_status():
    return get_bot_status()


class BotStatsPayload(BaseModel):
    bot_name: str = BOT_BRAND
    guilds_count: int = 0
    members_count: int = 0


@app.post("/api/bot/stats", dependencies=[Depends(verify_bot_secret)])
def api_bot_stats(payload: BotStatsPayload):
    state = load_state()
    state["bot_stats"] = {
        "bot_name": payload.bot_name or BOT_BRAND,
        "guilds_count": max(0, int(payload.guilds_count)),
        "members_count": max(0, int(payload.members_count)),
        "last_seen": time.time(),
    }
    save_state(state)
    return {"ok": True, **get_bot_status()}


@app.get("/api/bot/poll", dependencies=[Depends(verify_bot_secret)])
@app.get("/api/bot/commands", dependencies=[Depends(verify_bot_secret)])
def api_bot_poll():
    state = load_state()
    pending = [item for item in (state.get("queue") or []) if not item.get("acked")]
    return {"commands": pending[:25]}


class BotAckPayload(BaseModel):
    ids: list[str] = Field(default_factory=list)


@app.post("/api/bot/ack", dependencies=[Depends(verify_bot_secret)])
def api_bot_ack(payload: BotAckPayload):
    ids_set = {str(x) for x in payload.ids if str(x)}
    state = load_state()
    queue = state.get("queue") or []
    acked = 0
    for item in queue:
        if str(item.get("id")) in ids_set:
            item["acked"] = True
            acked += 1
    state["queue"] = queue[-250:]
    save_state(state)
    return {"ok": True, "acked": acked}


class BotRespondPayload(BaseModel):
    command_id: str
    guild_id: str = ""
    command: str = ""
    ok: bool = True
    message: str = ""


@app.post("/api/bot/respond", dependencies=[Depends(verify_bot_secret)])
def api_bot_respond(payload: BotRespondPayload):
    state = load_state()
    responses = state.get("responses") or []
    responses.append(
        {
            "command_id": payload.command_id,
            "guild_id": payload.guild_id,
            "command": payload.command,
            "ok": payload.ok,
            "message": payload.message,
            "ts": time.time(),
        }
    )
    state["responses"] = responses[-250:]
    save_state(state)
    return {"ok": True}


class EnqueueCommandPayload(BaseModel):
    guild_id: str = str(GUILD_ID)
    channel_id: str = ""
    command: str
    data: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/commands")
@app.post("/api/command")
def enqueue_command(payload: EnqueueCommandPayload, user: dict = Depends(require_controller)):
    state = load_state()
    queue = state.get("queue") or []
    cmd_id = f"cmd_{int(time.time() * 1000)}_{len(queue) + 1}"
    queue.append(
        {
            "id": cmd_id,
            "guild_id": str(payload.guild_id or GUILD_ID),
            "channel_id": str(payload.channel_id or ""),
            "command": payload.command,
            "data": payload.data,
            "by": str(user["user_id"]),
            "created_at": time.time(),
            "acked": False,
        }
    )
    state["queue"] = queue[-250:]
    save_state(state)
    return {"ok": True, "command_id": cmd_id}


@app.get("/api/responses")
def list_responses(user: dict = Depends(require_auth)):
    state = load_state()
    return {"responses": list(reversed((state.get("responses") or [])[-50:]))}


@app.get("/auth/discord/login")
def discord_login():
    if not DISCORD_CLIENT_ID or not DISCORD_REDIRECT_URI:
        raise HTTPException(status_code=500, detail="إعدادات Discord OAuth2 غير مكتملة")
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
    async with httpx.AsyncClient(timeout=15) as client:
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
            return RedirectResponse("/?auth_error=token_failed")
        headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}
        user = (await client.get("https://discord.com/api/users/@me", headers=headers)).json()
        guilds = (await client.get("https://discord.com/api/users/@me/guilds", headers=headers)).json()

    uid = str(user["id"])
    is_admin = (uid in ADMIN_IDS) if ADMIN_IDS else True
    session_data = {
        "user_id": uid,
        "username": user.get("username"),
        "global_name": user.get("global_name"),
        "avatar": user.get("avatar"),
        "in_guild": any(int(g.get("id") or 0) == GUILD_ID for g in guilds) if isinstance(guilds, list) else False,
        "is_admin": is_admin,
        "exp": int(time.time()) + 86400 * 7,
    }
    upsert_registered_user(session_data)
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    resp = RedirectResponse("/?logged_in=1")
    resp.set_cookie(
        COOKIE_NAME,
        sign_session(session_data),
        httponly=True,
        secure=is_https,
        samesite="lax",
        path="/",
        max_age=86400 * 7,
    )
    return resp


@app.get("/auth/me")
def auth_me(request: Request):
    session = verify_session(request.cookies.get(COOKIE_NAME))
    if not session:
        return JSONResponse({"authenticated": False, "is_admin": False}, status_code=200)
    uid = str(session["user_id"])
    is_admin = (uid in ADMIN_IDS) if ADMIN_IDS else True
    return {"authenticated": True, **session, "is_admin": is_admin}


@app.post("/auth/logout")
def auth_logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


@app.get("/api/prime/status")
def prime_status(request: Request):
    session = verify_session(request.cookies.get(COOKIE_NAME))
    if not session:
        return {"authenticated": False, "prime": False, "is_admin": False}
    uid = str(session["user_id"])
    rec = load_subs().get(uid, {})
    return {
        "authenticated": True,
        "user_id": uid,
        "username": session.get("username"),
        "is_admin": (uid in ADMIN_IDS) if ADMIN_IDS else True,
        "prime": user_has_prime(uid),
        "prime_expires_at": rec.get("prime_expires_at"),
    }


@app.get("/api/admin/users")
def list_users(user: dict = Depends(require_controller)):
    subs = load_subs()
    rows = [{**rec, "prime_active": is_prime_active(rec)} for rec in subs.values()]
    rows.sort(key=lambda x: x.get("last_login", ""), reverse=True)
    return {"users": rows}


class GrantPrimePayload(BaseModel):
    user_id: str
    prime: bool
    days: int | None = 30


@app.post("/api/admin/prime")
def set_user_prime(payload: GrantPrimePayload, user: dict = Depends(require_controller)):
    subs = load_subs()
    uid = payload.user_id.strip()
    rec = subs.get(
        uid,
        {
            "user_id": uid,
            "username": f"User {uid}",
            "avatar": None,
            "in_guild": False,
            "is_admin": uid in ADMIN_IDS,
        },
    )
    rec["prime"] = payload.prime
    rec["prime_expires_at"] = (
        (datetime.now(timezone.utc) + timedelta(days=payload.days)).isoformat()
        if payload.prime and payload.days and payload.days > 0
        else None
    )
    subs[uid] = rec
    save_subs(subs)
    return {"ok": True, "user": {**rec, "prime_active": is_prime_active(rec)}}


class FeedbackPayload(BaseModel):
    kind: Literal["rating", "suggestion", "issue"]
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=2, max_length=1800)


@app.post("/api/feedback")
async def post_feedback(payload: FeedbackPayload, session: dict = Depends(require_auth)):
    if not BOT_TOKEN:
        raise HTTPException(status_code=503, detail="BOT_TOKEN غير مضبوط في سيرفر الباك-إند")
    channel_id = CHANNEL_MAP[payload.kind]
    embed = {
        "title": TITLES_MAP[payload.kind],
        "description": payload.message.strip(),
        "color": COLORS_MAP[payload.kind],
        "fields": [
            {"name": "المرسل", "value": f"<@{session['user_id']}> (`{session.get('username')}`)", "inline": True},
        ],
        "footer": {"text": f"{BOT_BRAND} Dashboard"},
    }
    if payload.kind == "rating" and payload.rating:
        embed["fields"].append({"name": "التقييم", "value": "⭐" * payload.rating + f" ({payload.rating}/5)", "inline": True})

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={"Authorization": f"Bot {BOT_TOKEN}", "Content-Type": "application/json"},
            json={"embeds": [embed]},
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"تعذر إرسال الرسالة لـ Discord ({resp.status_code})")
    return {"ok": True, "channel_id": channel_id}


@app.get("/dashboard", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
def dashboard_index():
    html_file = Path("index.html")
    if html_file.exists():
        return html_file.read_text(encoding="utf-8")
    return JSONResponse({"status": "ok", "service": BOT_BRAND})
