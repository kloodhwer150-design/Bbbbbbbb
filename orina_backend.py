import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Literal
from urllib.parse import urlencode
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field

BOT_BRAND = "𝐎𝐑𝐈𝐍𝐀 𝐁𝐎𝐓"
DATA_DIR = Path((os.getenv("DATA_DIR") or ".").strip())
UPLOADS_DIR = DATA_DIR / "uploads"
STATE_FILE = Path((os.getenv("SYNC_STATE_FILE_PATH") or str(DATA_DIR / "orina_backend_state.json")).strip())
SUBS_FILE = Path((os.getenv("SUBS_FILE_PATH") or str(DATA_DIR / "orina_subscriptions.json")).strip())

GUILD_ID = int((os.getenv("GUILD_ID") or "1583842545463599176").strip() or "1583842545463599176")
CHANNEL_MAP = {
    "rating": int((os.getenv("RATING_CHANNEL_ID") or "1585014992695074928").strip() or "1585014992695074928"),
    "issue": int((os.getenv("ISSUE_CHANNEL_ID") or "1583893605834031255").strip() or "1583893605834031255"),
    "suggestion": int((os.getenv("SUGGESTION_CHANNEL_ID") or "1583896276536393890").strip() or "1583896276536393890"),
}
TITLES_MAP = {
    "rating": f"🤍 تقييم البوت — {BOT_BRAND}",
    "issue": f"⚠️ رفع مشكلة — {BOT_BRAND}",
    "suggestion": f"🗳️ اقتراحاتكم — {BOT_BRAND}",
}
COLORS_MAP = {
    "rating": 0x3B82F6,
    "issue": 0xEF4444,
    "suggestion": 0x2563EB,
}

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()
DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
DISCORD_REDIRECT_URI = (os.getenv("DISCORD_REDIRECT_URI") or "").strip()
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "change-me-in-production").encode("utf-8")
ADMIN_IDS = {x.strip() for x in (os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
OWNER_IDS = {x.strip() for x in (os.getenv("OWNER_IDS") or os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
ONLINE_WINDOW_SECONDS = int((os.getenv("BOT_ONLINE_WINDOW") or "35").strip() or "35")
COOKIE_NAME = "orina_session"

ALLOWED_ORIGINS = [
    o.strip()
    for o in (
        os.getenv("ALLOWED_ORIGINS")
        or "https://aurina-dashboardd.onrender.com,https://aurina-dashboard.onrender.com"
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


def load_state() -> dict:
    raw = _load_json(STATE_FILE, {})
    if not isinstance(raw, dict):
        raw = {}
    raw.setdefault("bot_stats", {"bot_name": BOT_BRAND, "guilds_count": 0, "members_count": 0, "last_seen": 0.0})
    raw.setdefault("guild_meta", {"channels": [], "roles": [], "updated_at": 0.0})
    raw.setdefault("queue", [])
    raw.setdefault("responses", [])
    raw.setdefault("feedback_inbox", [])
    return raw


def save_state(data: dict) -> None:
    _save_json(STATE_FILE, data)


def load_subs() -> dict:
    raw = _load_json(SUBS_FILE, {})
    return raw if isinstance(raw, dict) else {}


def save_subs(data: dict) -> None:
    _save_json(SUBS_FILE, data)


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


def is_owner_user(session: dict) -> bool:
    uid = str(session.get("user_id") or "")
    uname = str(session.get("username") or "").lower()
    if OWNER_IDS:
        return uid in OWNER_IDS
    return uname == "xn_9o"


def require_controller(request: Request) -> dict:
    session = require_auth(request)
    if ADMIN_IDS and str(session.get("user_id")) not in ADMIN_IDS:
        raise HTTPException(status_code=403, detail="حسابك غير مخوّل للتحكم باللوحة")
    return session


def require_owner(request: Request) -> dict:
    session = require_auth(request)
    if not is_owner_user(session):
        raise HTTPException(status_code=403, detail="هذه القائمة مخصصة للمالك @xn_9o فقط")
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
    invite_url = (
        f"https://discord.com/oauth2/authorize?client_id={DISCORD_CLIENT_ID}&scope=bot%20applications.commands&permissions=8"
        if DISCORD_CLIENT_ID
        else ""
    )
    return {
        "online": online,
        "last_seen": last_seen,
        "seconds_ago": round(age, 1) if age is not None else None,
        "bot_name": stats.get("bot_name") or BOT_BRAND,
        "guilds_count": int(stats.get("guilds_count") or 0),
        "members_count": int(stats.get("members_count") or 0),
        "invite_url": invite_url,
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


class GuildOption(BaseModel):
    id: str
    name: str
    type: str = "text"


class BotGuildDataPayload(BaseModel):
    guild_id: str = str(GUILD_ID)
    channels: list[GuildOption] = Field(default_factory=list)
    roles: list[GuildOption] = Field(default_factory=list)


@app.post("/api/bot/guild-data", dependencies=[Depends(verify_bot_secret)])
def api_bot_guild_data(payload: BotGuildDataPayload):
    state = load_state()
    state["guild_meta"] = {
        "guild_id": payload.guild_id,
        "channels": [c.model_dump() for c in payload.channels[:300]],
        "roles": [r.model_dump() for r in payload.roles[:250]],
        "updated_at": time.time(),
    }
    save_state(state)
    return {"ok": True}


@app.get("/api/guild/options")
def api_guild_options(user: dict = Depends(require_auth)):
    state = load_state()
    meta = state.get("guild_meta") or {}
    return {
        "channels": meta.get("channels") or [],
        "roles": meta.get("roles") or [],
        "updated_at": meta.get("updated_at") or 0.0,
    }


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
    state["queue"] = queue[-300:]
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
    state["responses"] = responses[-300:]
    save_state(state)
    return {"ok": True}


class UploadImagePayload(BaseModel):
    data_url: str
    section: str = "general"


@app.post("/api/upload-image")
def upload_image(payload: UploadImagePayload, user: dict = Depends(require_auth)):
    match = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,([A-Za-z0-9+/=]+)$", payload.data_url.strip())
    if not match:
        raise HTTPException(status_code=400, detail="صيغة الصورة غير مدعومة")
    ext = "jpg" if match.group(1) == "jpeg" else match.group(1)
    raw = base64.b64decode(match.group(2))
    if len(raw) > 6 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم الصورة يتجاوز 6MB")
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_sec = re.sub(r"[^a-zA-Z0-9_-]", "", payload.section) or "general"
    name = f"{safe_sec}_{uuid.uuid4().hex[:12]}.{ext}"
    path = UPLOADS_DIR / name
    path.write_bytes(raw)
    return {"ok": True, "filename": name, "url": f"/uploads/{name}"}


@app.get("/uploads/{filename}")
def get_uploaded_image(filename: str):
    safe = Path(filename).name
    path = UPLOADS_DIR / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="الصورة غير موجودة")
    return FileResponse(path)


CommandName = Literal[
    "id_panel",
    "welcome_panel",
    "16_ticket_panel",
    "auto_reply_panel",
    "05_bank_panel",
    "06_bank_admin_panel",
    "interior_fines_panel",
    "08_phone_panel",
    "17_announce_panel",
    "ping",
    "say",
    "broadcast_dm",
]


class EnqueueCommandPayload(BaseModel):
    guild_id: str = str(GUILD_ID)
    channel_id: str = ""
    command: CommandName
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
    state["queue"] = queue[-300:]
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
        access_token = tok.json().get("access_token")
        headers = {"Authorization": f"Bearer {access_token}"}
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
    subs = load_subs()
    subs[uid] = {
        "user_id": uid,
        "username": session_data["username"] or "مستخدم",
        "global_name": session_data["global_name"] or "",
        "in_guild": session_data["in_guild"],
        "is_admin": is_admin,
        "plan": subs.get(uid, {}).get("plan", "free"),
        "active": bool(subs.get(uid, {}).get("active", False)),
        "last_login": datetime.now(timezone.utc).isoformat(),
    }
    save_subs(subs)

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
        return JSONResponse({"authenticated": False, "is_admin": False, "is_owner": False}, status_code=200)
    uid = str(session["user_id"])
    is_admin = (uid in ADMIN_IDS) if ADMIN_IDS else True
    return {"authenticated": True, **session, "is_admin": is_admin, "is_owner": is_owner_user(session)}


@app.post("/auth/logout")
def auth_logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


class FeedbackPayload(BaseModel):
    kind: Literal["rating", "issue", "suggestion"]
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=2, max_length=1800)
    image_url: str | None = None


@app.post("/api/feedback")
async def post_feedback(payload: FeedbackPayload, session: dict = Depends(require_auth)):
    state = load_state()
    inbox = state.get("feedback_inbox") or []
    entry = {
        "id": f"fb_{int(time.time() * 1000)}_{len(inbox) + 1}",
        "kind": payload.kind,
        "rating": payload.rating,
        "message": payload.message.strip(),
        "image_url": payload.image_url,
        "user_id": str(session["user_id"]),
        "username": session.get("username") or "",
        "ts": time.time(),
    }
    inbox.append(entry)
    state["feedback_inbox"] = inbox[-300:]
    save_state(state)

    if BOT_TOKEN:
        channel_id = CHANNEL_MAP[payload.kind]
        embed: dict[str, Any] = {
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
        if payload.image_url and payload.image_url.startswith("/uploads/"):
            base_url = str(os.getenv("PUBLIC_BASE_URL") or "https://aurina-dashboardd.onrender.com").rstrip("/")
            embed["image"] = {"url": f"{base_url}{payload.image_url}"}
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={"Authorization": f"Bot {BOT_TOKEN}", "Content-Type": "application/json"},
                json={"embeds": [embed]},
            )
    return {"ok": True, "item": entry}


class SubUpdatePayload(BaseModel):
    user_id: str
    plan: str = "vip"
    active: bool = True


@app.get("/api/owner/overview")
def owner_overview(owner: dict = Depends(require_owner)):
    state = load_state()
    subs = load_subs()
    return {
        "owner": "xn_9o",
        "stats": get_bot_status(),
        "subscriptions": list(subs.values()),
        "feedback": list(reversed((state.get("feedback_inbox") or [])[-100:])),
    }


@app.post("/api/owner/subscriptions")
def owner_update_sub(payload: SubUpdatePayload, owner: dict = Depends(require_owner)):
    subs = load_subs()
    uid = payload.user_id.strip()
    row = subs.get(uid) or {"user_id": uid, "username": uid}
    row["plan"] = payload.plan.strip() or "vip"
    row["active"] = bool(payload.active)
    row["updated_at"] = datetime.now(timezone.utc).isoformat()
    subs[uid] = row
    save_subs(subs)
    return {"ok": True, "subscription": row}


@app.get("/dashboard", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
def dashboard_index():
    html_file = Path("index.html")
    if html_file.exists():
        return html_file.read_text(encoding="utf-8")
    return JSONResponse({"status": "ok", "service": BOT_BRAND})
