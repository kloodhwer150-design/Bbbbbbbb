import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
import httpx
from pydantic import BaseModel, Field

BOT_BRAND = "𝐎𝐑𝐈𝐍𝐀 𝐁𝐎𝐓"
DATA_DIR = Path((os.getenv("DATA_DIR") or ".").strip())
STATE_FILE = Path((os.getenv("SYNC_STATE_FILE_PATH") or str(DATA_DIR / "orina_backend_state.json")).strip())
SUBS_FILE = Path((os.getenv("SUBS_FILE_PATH") or str(DATA_DIR / "orina_subscriptions.json")).strip())
LOGO_FILE = Path((os.getenv("LOGO_FILE_PATH") or str(DATA_DIR / "orina_logo.png")).strip())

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
COLORS_MAP = {"rating": 0xD4AF37, "issue": 0xDC2626, "suggestion": 0x2563EB}

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()
DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
DISCORD_REDIRECT_URI = (os.getenv("DISCORD_REDIRECT_URI") or "").strip()
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "change-me-in-production").encode("utf-8")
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
    raw.setdefault("guilds_meta", {})
    raw.setdefault("queue", [])
    raw.setdefault("responses", [])
    raw.setdefault("feedback_inbox", [])
    raw.setdefault("auto_replies", [])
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


def require_owner(request: Request) -> dict:
    session = require_auth(request)
    if not is_owner_user(session):
        raise HTTPException(status_code=403, detail="هذه القائمة مخصصة لمالك الداشبورد @xn_9o")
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
        "has_bot_token": bool(BOT_TOKEN),
    }


@app.get("/assets/orina-logo.png")
def orina_logo():
    if LOGO_FILE.exists():
        return Response(content=LOGO_FILE.read_bytes(), media_type="image/png")
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240">'
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#374151"/><stop offset="50%" stop-color="#d1d5db"/><stop offset="100%" stop-color="#1f2937"/>'
        '</linearGradient></defs><rect width="240" height="240" rx="48" fill="url(#bg)"/>'
        '<text x="120" y="120" text-anchor="middle" font-family="Tahoma,sans-serif" font-size="48" font-weight="900" fill="#111827">اورينا</text>'
        '<path d="M120 148 v28 M104 160 q16 12 32 0 M84 186 q36-18 72 0" stroke="#111827" stroke-width="6" fill="none" stroke-linecap="round"/>'
        '</svg>'
    )
    return Response(content=svg.encode("utf-8"), media_type="image/svg+xml")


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
    guilds_meta = state.get("guilds_meta") or {}
    gid = str(payload.guild_id or GUILD_ID)
    guilds_meta[gid] = {
        "guild_id": gid,
        "channels": [c.model_dump() for c in payload.channels[:300]],
        "roles": [r.model_dump() for r in payload.roles[:250]],
        "updated_at": time.time(),
    }
    state["guilds_meta"] = guilds_meta
    save_state(state)
    return {"ok": True}


@app.get("/api/guild/options")
async def api_guild_options(guild_id: str = str(GUILD_ID), refresh: int = 0, user: dict = Depends(require_auth)):
    gid = re.sub(r"[^0-9]", "", guild_id) or str(GUILD_ID)
    state = load_state()
    meta = (state.get("guilds_meta") or {}).get(gid) or {}
    channels = meta.get("channels") or []
    roles = meta.get("roles") or []
    source = "cache"
    error = ""

    if BOT_TOKEN and (refresh == 1 or not channels or not roles):
        headers = {"Authorization": f"Bot {BOT_TOKEN}"}
        async with httpx.AsyncClient(timeout=12) as client:
            ch_res = await client.get(f"https://discord.com/api/v10/guilds/{gid}/channels", headers=headers)
            rl_res = await client.get(f"https://discord.com/api/v10/guilds/{gid}/roles", headers=headers)
            if ch_res.status_code == 200 and isinstance(ch_res.json(), list):
                channels = [
                    {
                        "id": str(c["id"]),
                        "name": str(c.get("name") or ""),
                        "type": "category" if c.get("type") == 4 else "text",
                    }
                    for c in ch_res.json()
                    if c.get("type") in (0, 4, 5)
                ][:300]
                source = "discord_api"
            else:
                error = f"channels_status={ch_res.status_code}"

            if rl_res.status_code == 200 and isinstance(rl_res.json(), list):
                roles = [
                    {"id": str(r["id"]), "name": str(r.get("name") or ""), "type": "role"}
                    for r in rl_res.json()
                    if str(r.get("name")) != "@everyone"
                ][:250]
                source = "discord_api"
            elif not error:
                error = f"roles_status={rl_res.status_code}"

            if channels or roles:
                guilds_meta = state.get("guilds_meta") or {}
                guilds_meta[gid] = {
                    "guild_id": gid,
                    "channels": channels,
                    "roles": roles,
                    "updated_at": time.time(),
                }
                state["guilds_meta"] = guilds_meta
                save_state(state)
    elif not BOT_TOKEN and not channels and not roles:
        error = "BOT_TOKEN_MISSING"

    return {"guild_id": gid, "channels": channels, "roles": roles, "source": source, "error": error}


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
    responses.append(payload.model_dump() | {"ts": time.time()})
    state["responses"] = responses[-300:]
    save_state(state)
    return {"ok": True}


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
    "prime_bot_avatar",
]


class EnqueueCommandPayload(BaseModel):
    guild_id: str = str(GUILD_ID)
    channel_id: str = ""
    command: CommandName
    data: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/commands")
@app.post("/api/command")
async def enqueue_command(payload: EnqueueCommandPayload, user: dict = Depends(require_auth)):
    gid = re.sub(r"[^0-9]", "", str(payload.guild_id or GUILD_ID)) or str(GUILD_ID)
    managed_ids = {str(g.get("id")) for g in (user.get("managed_guilds") or [])}
    if managed_ids and gid not in managed_ids and not is_owner_user(user):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إدارية على هذا السيرفر")

    state = load_state()
    if payload.command == "prime_bot_avatar":
        uid = str(user["user_id"])
        sub = load_subs().get(uid) or {}
        if not is_owner_user(user) and not sub.get("prime_active"):
            raise HTTPException(status_code=403, detail="تغيير صورة البوت متاح لمشتركي البرايم فقط")

    if payload.command == "auto_reply_panel":
        trigger = str(payload.data.get("trigger") or "").strip()
        reply = str(payload.data.get("reply") or "").strip()
        role_id = str(payload.data.get("role_id") or "").strip()
        if trigger and reply:
            ars = [
                r
                for r in (state.get("auto_replies") or [])
                if not (r.get("trigger") == trigger and str(r.get("guild_id")) == gid)
            ]
            ars.append({"trigger": trigger, "reply": reply, "role_id": role_id, "guild_id": gid})
            state["auto_replies"] = ars[-200:]

    queue = state.get("queue") or []
    cmd_id = f"cmd_{int(time.time() * 1000)}_{len(queue) + 1}"
    queue.append(
        {
            "id": cmd_id,
            "guild_id": gid,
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

    direct_sent = False
    ch_id = re.sub(r"[^0-9]", "", str(payload.data.get("channel_id") or payload.channel_id or ""))
    titles = {
        "id_panel": "الهوية 🪪",
        "welcome_panel": "الترحيب 🛬",
        "16_ticket_panel": "التكت 🎫",
        "05_bank_panel": "البنك 🏦 — خدمات المواطنين",
        "06_bank_admin_panel": "البنك 🏦 — إدارة البنك",
        "interior_fines_panel": "شؤون الداخليه 👮 — المخالفات",
        "08_phone_panel": "الجوال 📱",
        "17_announce_panel": "ارسل إعلانك 📣",
    }
    if BOT_TOKEN and ch_id and payload.command in titles:
        desc = ""
        if payload.command == "welcome_panel":
            desc = str(payload.data.get("message") or "أهلاً بك")
        elif payload.command == "17_announce_panel":
            desc = f"روم الإعلان: <#{payload.data.get('announce_channel_id')}>"
        async with httpx.AsyncClient(timeout=12) as client:
            r = await client.post(
                f"https://discord.com/api/v10/channels/{ch_id}/messages",
                headers={"Authorization": f"Bot {BOT_TOKEN}", "Content-Type": "application/json"},
                json={"embeds": [{"title": titles[payload.command], "description": desc, "color": 0xD4AF37}]},
            )
            direct_sent = r.status_code in (200, 201)

    return {"ok": True, "command_id": cmd_id, "direct_sent": direct_sent}


@app.get("/api/commands/{command_id}/status")
def command_status(command_id: str, user: dict = Depends(require_auth)):
    state = load_state()
    for r in reversed(state.get("responses") or []):
        if str(r.get("command_id")) == command_id:
            return {"found": True, "response": r}
    for q in reversed(state.get("queue") or []):
        if str(q.get("id")) == command_id:
            return {"found": True, "acked": bool(q.get("acked")), "response": None}
    return {"found": False, "response": None}


@app.get("/api/auto-replies")
def list_auto_replies(guild_id: str | None = None, user: dict = Depends(require_auth)):
    state = load_state()
    items = state.get("auto_replies") or []
    if guild_id:
        gid = re.sub(r"[^0-9]", "", guild_id)
        items = [r for r in items if str(r.get("guild_id")) == gid]
    return {"items": items}


@app.delete("/api/auto-replies/{trigger}")
def delete_auto_reply(trigger: str, guild_id: str | None = None, user: dict = Depends(require_auth)):
    state = load_state()
    before = state.get("auto_replies") or []
    after = [
        r
        for r in before
        if not (
            str(r.get("trigger")) == trigger
            and (not guild_id or str(r.get("guild_id")) == re.sub(r"[^0-9]", "", guild_id))
        )
    ]
    state["auto_replies"] = after
    save_state(state)
    return {"ok": True, "removed": len(before) - len(after)}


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

    managed_guilds = []
    if isinstance(guilds, list):
        for g in guilds:
            perms = int(g.get("permissions") or 0)
            is_owner_g = bool(g.get("owner"))
            has_admin = bool(perms & 0x8) or bool(perms & 0x20)
            if is_owner_g or has_admin:
                managed_guilds.append({"id": str(g.get("id")), "name": str(g.get("name") or ""), "owner": is_owner_g})

    uid = str(user["id"])
    session_data = {
        "user_id": uid,
        "username": user.get("username"),
        "global_name": user.get("global_name"),
        "avatar": user.get("avatar"),
        "managed_guilds": managed_guilds[:60],
        "exp": int(time.time()) + 86400 * 7,
    }
    subs = load_subs()
    existing = subs.get(uid) or {}
    subs[uid] = {
        "user_id": uid,
        "username": session_data["username"] or "مستخدم",
        "global_name": session_data["global_name"] or "",
        "prime_plan": existing.get("prime_plan", "none"),
        "prime_active": bool(existing.get("prime_active", False)),
        "prime_expires_at": existing.get("prime_expires_at"),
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
        return JSONResponse({"authenticated": False, "is_owner": False}, status_code=200)
    return {
        "authenticated": True,
        "user_id": session["user_id"],
        "username": session.get("username"),
        "global_name": session.get("global_name"),
        "managed_guilds": session.get("managed_guilds") or [],
        "is_owner": is_owner_user(session),
    }


@app.post("/auth/logout")
def auth_logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


class FeedbackPayload(BaseModel):
    kind: Literal["rating", "issue", "suggestion"]
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=2, max_length=1800)


@app.post("/api/feedback")
async def post_feedback(payload: FeedbackPayload, session: dict = Depends(require_auth)):
    state = load_state()
    inbox = state.get("feedback_inbox") or []
    entry = {
        "id": f"fb_{int(time.time() * 1000)}_{len(inbox) + 1}",
        "kind": payload.kind,
        "rating": payload.rating,
        "message": payload.message.strip(),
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
            "fields": [{"name": "المرسل", "value": f"<@{session['user_id']}> (`{session.get('username')}`)", "inline": True}],
            "footer": {"text": f"{BOT_BRAND} Dashboard"},
        }
        if payload.kind == "rating" and payload.rating:
            embed["fields"].append({"name": "التقييم", "value": "⭐" * payload.rating + f" ({payload.rating}/5)", "inline": True})
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={"Authorization": f"Bot {BOT_TOKEN}", "Content-Type": "application/json"},
                json={"embeds": [embed]},
            )
    return {"ok": True, "item": entry}


class PrimeGrantPayload(BaseModel):
    user_id: str
    duration: Literal["permanent", "month", "week", "day"]


@app.get("/api/owner/overview")
def owner_overview(owner: dict = Depends(require_owner)):
    state = load_state()
    subs = sorted(load_subs().values(), key=lambda x: x.get("last_login") or "", reverse=True)
    return {
        "title": "مالك الداشبورد 🤖",
        "stats": get_bot_status(),
        "feedback": list(reversed((state.get("feedback_inbox") or [])[-120:])),
        "members": subs,
    }


@app.post("/api/owner/prime")
def owner_grant_prime(payload: PrimeGrantPayload, owner: dict = Depends(require_owner)):
    subs = load_subs()
    uid = re.sub(r"[^0-9]", "", payload.user_id)
    if not uid:
        raise HTTPException(status_code=400, detail="معرف المستخدم غير صحيح")
    row = subs.get(uid) or {"user_id": uid, "username": uid}
    now = datetime.now(timezone.utc)
    mapping = {
        "permanent": (None, "دائم 💎"),
        "month": ((now + timedelta(days=30)).isoformat(), "شهر"),
        "week": ((now + timedelta(days=7)).isoformat(), "اسبوع"),
        "day": ((now + timedelta(days=1)).isoformat(), "يوم"),
    }
    exp, label = mapping[payload.duration]
    row["prime_active"] = True
    row["prime_plan"] = label
    row["prime_expires_at"] = exp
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
