import base64
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

APP_TITLE = "ORINA BOT Dashboard"
DISCORD_API_BASE = "https://discord.com/api/v10"
DEFAULT_REDIRECT_URI = "https://aurina-dashboardd.onrender.com/auth/discord/callback"
BOT_CLIENT_ID = "1583202191920074794"
OWNER_ID = "1306531127242129462"
OWNER_HANDLE = "xn_9o"
DATA_FILE = Path(os.getenv("ORINA_DATA_FILE", "orina_data.json"))
SESSION_COOKIE_NAME = "orina_session"
SESSION_MAX_AGE = 86400 * 7

STATE_LOCK = threading.Lock()
OAUTH_STATES: dict[str, float] = {}

DEFAULT_STORE: dict[str, Any] = {
    "sessions": {},
    "guild_configs": {},
    "subscriptions": {},
    "bot_commands_queue": [],
    "bot_responses": [],
    "owner_inbox": [],
    "bot_profile": {"avatar_data_url": ""},
}


def _clean_env(*names: str) -> str:
    for n in names:
        v = os.getenv(n)
        if v and v.strip():
            return v.strip()
    return ""


def _support_guild_id() -> str:
    raw = _clean_env("SUPPORT_GUILD_ID", "SUPPORT_SERVER_ID")
    return re.sub(r"\D", "", raw) if raw else ""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_store() -> dict[str, Any]:
    with STATE_LOCK:
        if not DATA_FILE.exists():
            store = json.loads(json.dumps(DEFAULT_STORE))
            DATA_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
            return store
        try:
            raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            merged = json.loads(json.dumps(DEFAULT_STORE))
            merged.update(raw)
            return merged
        except Exception:
            return json.loads(json.dumps(DEFAULT_STORE))


def _save_store(store: dict[str, Any]) -> None:
    with STATE_LOCK:
        tmp = DATA_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(DATA_FILE)


def _bot_headers() -> dict[str, str] | None:
    token = _clean_env("DISCORD_BOT_TOKEN", "BOT_TOKEN")
    return {"Authorization": f"Bot {token}"} if token else None


def _snowflake(val: str | None) -> str:
    s = re.sub(r"\D", "", str(val or ""))
    return s if len(s) >= 15 else ""


def _is_owner(user: dict[str, Any]) -> bool:
    return str(user.get("id")) == OWNER_ID or str(user.get("username", "")).lower() == OWNER_HANDLE


def _has_high_guild_access(guild: dict[str, Any]) -> bool:
    if guild.get("owner"):
        return True
    try:
        perms = int(guild.get("permissions", "0") or 0)
    except Exception:
        perms = 0
    return bool((perms & 0x8) or (perms & 0x20))


def _compute_expiry(duration_type: str, custom_date: str = "") -> str:
    now = datetime.now(timezone.utc)
    if duration_type == "permanent":
        return ""
    if duration_type == "month":
        return (now + timedelta(days=30)).date().isoformat()
    if duration_type == "week":
        return (now + timedelta(days=7)).date().isoformat()
    if duration_type == "day":
        return (now + timedelta(days=1)).date().isoformat()
    if duration_type == "custom":
        return custom_date.strip()
    return ""


def _is_subscription_active(sub: dict[str, Any] | None) -> bool:
    if not sub:
        return True
    if sub.get("status") != "active":
        return False
    if sub.get("duration_type") == "permanent":
        return True
    exp = sub.get("expires_at")
    if exp:
        try:
            dt = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt < datetime.now(timezone.utc):
                return False
        except Exception:
            pass
    return True


def get_oauth_config() -> dict[str, str]:
    client_id = _clean_env("DISCORD_CLIENT_ID", "CLIENT_ID", "APPLICATION_ID") or BOT_CLIENT_ID
    client_secret = _clean_env("DISCORD_CLIENT_SECRET", "CLIENT_SECRET")
    redirect_uri = _clean_env("DISCORD_REDIRECT_URI", "REDIRECT_URI") or DEFAULT_REDIRECT_URI
    if not client_id or not client_secret:
        raise HTTPException(status_code=500, detail="إعدادات Discord OAuth2 غير مكتملة")
    return {"client_id": client_id, "client_secret": client_secret, "redirect_uri": redirect_uri}


def _get_session(request: Request, store: dict[str, Any]) -> dict[str, Any] | None:
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    if not sid:
        return None
    sess = store.get("sessions", {}).get(sid)
    if not sess:
        return None
    if time.time() - sess.get("created_at", time.time()) > SESSION_MAX_AGE:
        store["sessions"].pop(sid, None)
        _save_store(store)
        return None
    return sess


def _build_discord_message(command: str, guild_id: str, data: dict[str, Any]) -> dict[str, Any]:
    labels = {
        "identity": ("🪪 الهوية", 0x3B82F6, "إصدار هوية"),
        "welcome": ("🛬 الترحيب", 0x22C55E, "تأكيد الدخول"),
        "ticket_panel": ("🎫 التذاكر", 0xF5C451, "فتح تذكرة"),
        "autoreply": ("🤖 الرد التلقائي", 0x8B5CF6, "تفعيل"),
        "bank_panel": ("🏦 البنك", 0xEAB308, "دخول البنك"),
        "bank_admin_panel": ("🏦 إدارة البنك", 0xD97706, "إدارة الحسابات"),
        "interior_panel": ("👮 شؤون الداخلية", 0x1D4ED8, "تحرير مخالفة"),
        "phone_panel": ("📱 الجوال", 0x06B6D4, "فتح الجوال"),
        "announce_panel": ("📣 الإعلانات", 0xF97316, "إرسال إعلان"),
    }
    title, color, btn_text = labels.get(command, (f"ORINA — {command}", 0xF5C451, "تنفيذ"))
    fields: list[dict[str, Any]] = []

    if command == "identity":
        roles = data.get("roles") or []
        fields = [
            {"name": "البداية", "value": str(data.get("start") or "—"), "inline": True},
            {"name": "الرتبة الإلزامية", "value": f"<@&{roles[0]}>" if roles and roles[0] else "—", "inline": True},
            {"name": "الرتب الإضافية", "value": " ".join(f"<@&{r}>" for r in roles[1:] if r) or "—", "inline": False},
        ]
    elif command == "welcome":
        roles = data.get("roles") or []
        fields = [
            {"name": "الرسالة", "value": str(data.get("message") or "—")[:900], "inline": False},
            {"name": "الرتب", "value": " ".join(f"<@&{r}>" for r in roles if r) or "—", "inline": False},
        ]
    elif command == "autoreply":
        fields = [
            {"name": "الكلمة", "value": str(data.get("trigger") or "—"), "inline": True},
            {"name": "الرتبة المستهدفة", "value": f"<@&{data.get('reply_role')}>" if data.get("reply_role") else "الكل", "inline": True},
            {"name": "الرد", "value": str(data.get("response") or "—")[:900], "inline": False},
        ]
    elif command == "ticket_panel":
        depts = data.get("departments") or []
        fields = [
            {"name": "الكتاقوري", "value": f"<#{data.get('category')}>" if data.get("category") else "—", "inline": True},
            {"name": "اللوق", "value": f"<#{data.get('log_channel')}>" if data.get("log_channel") else "—", "inline": True},
            {"name": "الأقسام", "value": " • ".join(depts) or "—", "inline": False},
        ]
    elif command == "bank_admin_panel":
        roles = data.get("admin_roles") or []
        fields = [{"name": "رتب الإدارة", "value": " ".join(f"<@&{r}>" for r in roles if r) or "—", "inline": False}]
    elif command == "interior_panel":
        roles = data.get("officer_roles") or []
        fields = [{"name": "رتب العسكري", "value": " ".join(f"<@&{r}>" for r in roles if r) or "—", "inline": False}]
    elif command == "announce_panel":
        fields = [
            {"name": "روم البانل", "value": f"<#{data.get('panel_channel')}>" if data.get("panel_channel") else "—", "inline": True},
            {"name": "روم الإعلان", "value": f"<#{data.get('post_channel')}>" if data.get("post_channel") else "—", "inline": True},
        ]

    components: list[dict[str, Any]] = []
    if command == "ticket_panel" and (data.get("departments") or []):
        components.append({
            "type": 1,
            "components": [{
                "type": 3,
                "custom_id": f"orina_sel_{command}_{guild_id}",
                "placeholder": "اختر قسم التذكرة...",
                "options": [{"label": str(d)[:100], "value": f"dept_{i}"} for i, d in enumerate((data.get("departments") or [])[:7])],
            }],
        })
    components.append({
        "type": 1,
        "components": [{
            "type": 2,
            "style": 1,
            "label": btn_text,
            "custom_id": f"orina_btn_{command}_{guild_id}",
        }],
    })

    return {
        "embeds": [{
            "title": title,
            "description": f"سيرفر `{guild_id}`",
            "color": color,
            "fields": fields,
        }],
        "components": components,
    }


async def _discord_post_message(channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    headers = _bot_headers()
    cid = _snowflake(channel_id)
    if not headers:
        return {"ok": False, "error": "DISCORD_BOT_TOKEN غير مضبوط"}
    if not cid:
        return {"ok": False, "error": "معرف الروم غير صالح"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.post(
            f"{DISCORD_API_BASE}/channels/{cid}/messages",
            headers={**headers, "Content-Type": "application/json"},
            json=payload,
        )
        return {"ok": res.status_code in (200, 201), "status": res.status_code, "detail": res.text[:250]}


async def _discord_patch_avatar(avatar_data_url: str) -> dict[str, Any]:
    headers = _bot_headers()
    if not headers or not avatar_data_url:
        return {"ok": False, "error": "missing_bot_token_or_image"}
    m = re.match(r"^data:(image/[a-zA-Z0-9+.-]+);base64,(.+)$", avatar_data_url)
    if not m:
        return {"ok": False, "error": "invalid_image"}
    mime, b64 = m.group(1), m.group(2)
    try:
        raw = base64.b64decode(b64, validate=True)
        if len(raw) > 8 * 1024 * 1024:
            return {"ok": False, "error": "image_too_large"}
    except Exception:
        return {"ok": False, "error": "decode_error"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.patch(
            f"{DISCORD_API_BASE}/users/@me",
            headers={**headers, "Content-Type": "application/json"},
            json={"avatar": f"data:{mime};base64,{b64}"},
        )
        return {"ok": res.status_code == 200, "status": res.status_code}


class CommandPayload(BaseModel):
    guild_id: str = "default"
    command: str
    channel_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class PrimeAvatarPayload(BaseModel):
    avatar_data_url: str


class InboxPayload(BaseModel):
    kind: str
    guild_id: str = "default"
    title: str = ""
    message: str = ""
    stars: int | None = None


class SubscriptionPayload(BaseModel):
    guild_id: str
    guild_name: str = ""
    member_id: str = ""
    member_label: str = ""
    plan: str = "pro"
    duration_type: str = "month"
    custom_expires_at: str = ""
    status: str = "active"
    note: str = ""


class AckPayload(BaseModel):
    ids: list[str] = Field(default_factory=list)


class BotRespondPayload(BaseModel):
    command_id: str = ""
    guild_id: str = ""
    command: str = ""
    ok: bool = True
    message: str = ""


app = FastAPI(title=APP_TITLE)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "bot": "ORINA BOT", "bot_token_configured": bool(_bot_headers())}


@app.get("/auth/discord/login")
def discord_login():
    cfg = get_oauth_config()
    state = secrets.token_urlsafe(24)
    OAUTH_STATES[state] = time.time()
    params = urlencode({
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": cfg["redirect_uri"],
        "scope": "identify guilds",
        "state": state,
    })
    return RedirectResponse(f"https://discord.com/api/oauth2/authorize?{params}")


@app.get("/auth/discord/callback")
async def discord_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    if error:
        raise HTTPException(status_code=400, detail=f"رفض Discord: {error}")
    cfg = get_oauth_config()
    ts = OAUTH_STATES.pop(state or "", None)
    if not code or not ts or time.time() - ts > 900:
        raise HTTPException(status_code=400, detail="رمز التحقق غير صالح أو منتهي")

    async with httpx.AsyncClient(timeout=15.0) as client:
        tok = await client.post(
            f"{DISCORD_API_BASE}/oauth2/token",
            data={
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": cfg["redirect_uri"],
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if tok.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبديل الكود مع Discord")
        access = tok.json().get("access_token")
        headers = {"Authorization": f"Bearer {access}"}
        user_res = await client.get(f"{DISCORD_API_BASE}/users/@me", headers=headers)
        guilds_res = await client.get(f"{DISCORD_API_BASE}/users/@me/guilds", headers=headers)

    store = _load_store()
    sid = secrets.token_urlsafe(32)
    store["sessions"][sid] = {
        "user": user_res.json() if user_res.status_code == 200 else {},
        "guilds": guilds_res.json() if guilds_res.status_code == 200 else [],
        "created_at": time.time(),
    }
    _save_store(store)

    res = RedirectResponse(url="/dashboard")
    res.set_cookie(SESSION_COOKIE_NAME, sid, httponly=True, secure=True, samesite="lax", max_age=SESSION_MAX_AGE)
    return res


@app.get("/auth/discord/logout")
def logout(request: Request):
    store = _load_store()
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    if sid and sid in store.get("sessions", {}):
        store["sessions"].pop(sid, None)
        _save_store(store)
    res = RedirectResponse(url="/")
    res.delete_cookie(SESSION_COOKIE_NAME)
    return res


@app.get("/api/me")
def api_me(request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    user = sess.get("user", {})
    return {"user": user, "is_owner": _is_owner(user)}


@app.get("/api/overview")
async def api_overview(request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")

    headers = _bot_headers()
    bot_guild_ids: set[str] = set()
    eligible_guilds = [g for g in sess.get("guilds", []) if g.get("id") and _has_high_guild_access(g)]
    eligible_ids = {str(g["id"]) for g in eligible_guilds}
    guilds_out: list[dict[str, Any]] = []
    subs = store.get("subscriptions", {})

    if headers:
        async with httpx.AsyncClient(timeout=10.0) as client:
            g_res = await client.get(f"{DISCORD_API_BASE}/users/@me/guilds", headers=headers)
            if g_res.status_code == 200:
                bot_guild_ids = {str(g.get("id")) for g in g_res.json()}

            for g in eligible_guilds:
                gid = str(g["id"])
                icon = f"https://cdn.discordapp.com/icons/{gid}/{g['icon']}.png?size=128" if g.get("icon") else ""
                bot_in = gid in bot_guild_ids
                chans: list[dict[str, str]] = []
                roles: list[dict[str, str]] = []

                if bot_in:
                    c_res = await client.get(f"{DISCORD_API_BASE}/guilds/{gid}/channels", headers=headers)
                    if c_res.status_code == 200:
                        for c in c_res.json():
                            if c.get("type") in (0, 4, 5):
                                prefix = "📁 " if c.get("type") == 4 else "# "
                                chans.append({"id": str(c["id"]), "name": f"{prefix}{c.get('name', '')}"})

                    r_res = await client.get(f"{DISCORD_API_BASE}/guilds/{gid}/roles", headers=headers)
                    if r_res.status_code == 200:
                        for r in r_res.json():
                            if r.get("name") == "@everyone" or r.get("managed"):
                                continue
                            roles.append({"id": str(r["id"]), "name": f"@ {r.get('name', '')}"})

                sub = subs.get(gid)
                guilds_out.append({
                    "id": gid,
                    "name": g.get("name", gid),
                    "icon": icon,
                    "can_manage": True,
                    "bot_in": bot_in,
                    "channels": chans,
                    "roles": roles,
                    "subscription": sub,
                    "subscription_active": _is_subscription_active(sub),
                })
    else:
        for g in eligible_guilds:
            gid = str(g["id"])
            sub = subs.get(gid)
            guilds_out.append({
                "id": gid,
                "name": g.get("name", gid),
                "icon": f"https://cdn.discordapp.com/icons/{gid}/{g['icon']}.png?size=128" if g.get("icon") else "",
                "can_manage": True,
                "bot_in": False,
                "channels": [],
                "roles": [],
                "subscription": sub,
                "subscription_active": _is_subscription_active(sub),
            })

    scoped_configs = {
        gid: cfg for gid, cfg in store.get("guild_configs", {}).items() if gid in eligible_ids
    }
    return {
        "guilds": guilds_out,
        "configs": scoped_configs,
        "bot_responses": list(store.get("bot_responses", []))[:50],
    }


@app.post("/api/command")
async def api_command(payload: CommandPayload, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")

    user = sess.get("user", {})
    is_owner = _is_owner(user)
    eligible_ids = {str(g["id"]) for g in sess.get("guilds", []) if g.get("id") and _has_high_guild_access(g)}
    gid = str(payload.guild_id or "")
    if not gid or gid not in eligible_ids:
        raise HTTPException(status_code=403, detail="يجب أن تكون مالك السيرفر أو تملك رتبة عالية فيه")

    sub = store.get("subscriptions", {}).get(gid)
    if not is_owner and not _is_subscription_active(sub):
        raise HTTPException(status_code=402, detail="اشتراك هذا السيرفر منتهٍ أو غير مفعل")

    cmd = payload.command
    data = dict(payload.data or {})

    if cmd == "identity":
        roles = [str(x).strip() for x in (data.get("roles") or [])][:6]
        while len(roles) < 6:
            roles.append("")
        if not roles[0]:
            raise HTTPException(status_code=400, detail="الرتبة الأولى في الهوية إلزامية")
        data["roles"] = roles

    if cmd == "welcome":
        roles = [str(x).strip() for x in (data.get("roles") or [])][:6]
        while len(roles) < 6:
            roles.append("")
        data["roles"] = roles

    if cmd == "autoreply":
        data["trigger"] = str(data.get("trigger") or "").strip()
        data["response"] = str(data.get("response") or "").strip()
        data["reply_role"] = str(data.get("reply_role") or "").strip()

    if cmd == "ticket_panel":
        depts = [str(x).strip() for x in (data.get("departments") or []) if str(x).strip()][:7]
        extras = [str(x) for x in (data.get("extra_fields") or [])][:15]
        while len(extras) < 15:
            extras.append("")
        data["departments"] = depts
        data["extra_fields"] = extras

    if cmd == "bank_admin_panel":
        roles = [str(x).strip() for x in (data.get("admin_roles") or []) if str(x).strip()][:5]
        if not roles:
            raise HTTPException(status_code=400, detail="الرتبة الأولى في إدارة البنك إلزامية")
        data["admin_roles"] = roles

    if cmd == "interior_panel":
        roles = [str(x).strip() for x in (data.get("officer_roles") or []) if str(x).strip()][:5]
        if not roles:
            raise HTTPException(status_code=400, detail="رتبة العسكري الأولى إلزامية")
        data["officer_roles"] = roles

    gcfg = store.setdefault("guild_configs", {}).setdefault(gid, {})
    gcfg[cmd] = {**data, "updated_at": _now_iso(), "updated_by": str(user.get("id", ""))}

    queue_id = secrets.token_hex(8)
    queue_item = {
        "id": queue_id,
        "guild_id": gid,
        "command": cmd,
        "channel_id": payload.channel_id,
        "data": data,
        "requested_by": str(user.get("id", "")),
        "at": _now_iso(),
    }
    store["bot_commands_queue"].append(queue_item)

    target_ch = payload.channel_id or data.get("panel_channel") or data.get("channel") or data.get("log_channel") or ""
    discord_res: dict[str, Any] = {"ok": False, "error": "لا يوجد روم محدد"}
    if _snowflake(target_ch):
        discord_res = await _discord_post_message(
            str(target_ch),
            _build_discord_message(cmd, gid, data),
        )
        if discord_res.get("ok"):
            store["bot_commands_queue"] = [x for x in store["bot_commands_queue"] if x.get("id") != queue_id]
            store["bot_responses"].insert(0, {
                "command_id": queue_id,
                "guild_id": gid,
                "command": cmd,
                "ok": True,
                "message": "تم التنفيذ عبر Discord API",
                "at": _now_iso(),
            })
            store["bot_responses"] = store["bot_responses"][:200]

    _save_store(store)
    return {"ok": True, "queued": queue_item, "discord": discord_res}


@app.post("/api/prime/avatar")
async def api_prime_avatar(payload: PrimeAvatarPayload, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    store["bot_profile"]["avatar_data_url"] = payload.avatar_data_url
    _save_store(store)
    discord_res = await _discord_patch_avatar(payload.avatar_data_url)
    return {"ok": True, "discord": discord_res}


@app.post("/api/inbox")
async def api_inbox(payload: InboxPayload, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    user = sess.get("user", {})
    entry = {
        "id": int(time.time() * 1000),
        "kind": payload.kind,
        "guild_id": payload.guild_id,
        "sender": f"@{user.get('username', 'user')} ({user.get('id', '')})",
        "title": payload.title,
        "stars": payload.stars,
        "message": payload.message,
        "at": _now_iso(),
    }
    store["owner_inbox"].insert(0, entry)
    store["owner_inbox"] = store["owner_inbox"][:500]
    _save_store(store)
    return {"ok": True}


@app.get("/api/owner/inbox")
def api_owner_inbox(request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    if not _is_owner(sess.get("user", {})):
        raise HTTPException(status_code=403, detail="للمالك فقط")
    return {"inbox": store.get("owner_inbox", [])}


@app.get("/api/owner/subscriptions")
def api_owner_subscriptions(request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    if not _is_owner(sess.get("user", {})):
        raise HTTPException(status_code=403, detail="للمالك فقط")
    return {"subscriptions": store.get("subscriptions", {})}


@app.post("/api/owner/subscriptions")
async def api_owner_subscriptions_save(payload: SubscriptionPayload, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    if not _is_owner(sess.get("user", {})):
        raise HTTPException(status_code=403, detail="للمالك فقط")

    gid = re.sub(r"\D", "", payload.guild_id or "")
    if not gid:
        raise HTTPException(status_code=400, detail="أدخل معرف السيرفر (Guild ID)")

    dur = payload.duration_type if payload.duration_type in ("permanent", "month", "week", "day", "custom") else "month"
    expires_at = _compute_expiry(dur, payload.custom_expires_at)

    subs = store.setdefault("subscriptions", {})
    subs[gid] = {
        "guild_id": gid,
        "guild_name": payload.guild_name.strip() or gid,
        "member_id": re.sub(r"\D", "", payload.member_id or ""),
        "member_label": payload.member_label.strip(),
        "plan": payload.plan.strip() or "pro",
        "duration_type": dur,
        "expires_at": expires_at,
        "status": payload.status if payload.status in ("active", "paused", "expired") else "active",
        "note": payload.note.strip(),
        "updated_at": _now_iso(),
    }
    _save_store(store)

    notify_ch = _clean_env("SUB_LOG_CHANNEL_ID", "SUPPORT_LOG_CHANNEL_ID")
    if _snowflake(notify_ch) and subs[gid]["member_id"]:
        dur_ar = {"permanent": "دائم", "month": "شهر", "week": "أسبوع", "day": "يوم", "custom": "محدد"}.get(dur, dur)
        await _discord_post_message(notify_ch, {
            "content": f"<@{subs[gid]['member_id']}>",
            "embeds": [{
                "title": "💎 تفعيل اشتراك جديد",
                "color": 0xF5C451,
                "fields": [
                    {"name": "السيرفر", "value": f"{subs[gid]['guild_name']} (`{gid}`)", "inline": False},
                    {"name": "المدة", "value": dur_ar, "inline": True},
                    {"name": "الانتهاء", "value": expires_at or "دائم", "inline": True},
                ],
            }],
        })
    return {"ok": True, "subscription": subs[gid]}


@app.delete("/api/owner/subscriptions/{guild_id}")
def api_owner_subscriptions_delete(guild_id: str, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    if not _is_owner(sess.get("user", {})):
        raise HTTPException(status_code=403, detail="للمالك فقط")
    gid = re.sub(r"\D", "", guild_id or "")
    store.get("subscriptions", {}).pop(gid, None)
    _save_store(store)
    return {"ok": True}


@app.get("/api/owner/support-members")
async def api_owner_support_members(request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    if not _is_owner(sess.get("user", {})):
        raise HTTPException(status_code=403, detail="للمالك فقط")

    headers = _bot_headers()
    sgid = _support_guild_id()
    if not headers or not sgid:
        return {"support_guild_id": sgid, "members": []}

    members: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.get(
            f"{DISCORD_API_BASE}/guilds/{sgid}/members",
            headers=headers,
            params={"limit": 1000},
        )
        if res.status_code == 200:
            for m in res.json():
                u = m.get("user") or {}
                if u.get("bot"):
                    continue
                uid = str(u.get("id", ""))
                members.append({
                    "id": uid,
                    "username": u.get("username", ""),
                    "global_name": u.get("global_name") or u.get("username") or uid,
                })
    return {"support_guild_id": sgid, "members": members}


@app.get("/api/bot/commands")
def api_bot_commands(x_bot_secret: str | None = Header(default=None)):
    secret = _clean_env("BOT_SYNC_SECRET")
    if secret and x_bot_secret != secret:
        raise HTTPException(status_code=403, detail="غير مصرح")
    store = _load_store()
    return {
        "commands": list(store.get("bot_commands_queue", [])),
        "configs": store.get("guild_configs", {}),
        "subscriptions": store.get("subscriptions", {}),
    }


@app.post("/api/bot/ack")
def api_bot_ack(payload: AckPayload, x_bot_secret: str | None = Header(default=None)):
    secret = _clean_env("BOT_SYNC_SECRET")
    if secret and x_bot_secret != secret:
        raise HTTPException(status_code=403, detail="غير مصرح")
    store = _load_store()
    done = set(payload.ids or [])
    store["bot_commands_queue"] = [
        item for item in store.get("bot_commands_queue", []) if item.get("id") not in done
    ]
    _save_store(store)
    return {"ok": True}


@app.post("/api/bot/respond")
def api_bot_respond(payload: BotRespondPayload, x_bot_secret: str | None = Header(default=None)):
    secret = _clean_env("BOT_SYNC_SECRET")
    if secret and x_bot_secret != secret:
        raise HTTPException(status_code=403, detail="غير مصرح")
    store = _load_store()
    store["bot_responses"].insert(0, {
        "command_id": payload.command_id,
        "guild_id": payload.guild_id,
        "command": payload.command,
        "ok": payload.ok,
        "message": payload.message,
        "at": _now_iso(),
    })
    store["bot_responses"] = store["bot_responses"][:200]
    _save_store(store)
    return {"ok": True}


@app.get("/dashboard", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
def dashboard():
    idx = Path("index.html")
    if idx.exists():
        return HTMLResponse(idx.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>index.html غير موجود</h1>", status_code=404)
