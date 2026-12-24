import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

APP_NAME = "ORINA BOT"
DB_PATH = Path(os.getenv("ORINA_DB_PATH", "orina_dashboard.db"))
SESSION_COOKIE = "orina_session"
TOKEN_COOKIE = "orina_discord_token"

DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
DISCORD_REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", "").strip()
DISCORD_BOT_TOKEN = (
    os.getenv("DISCORD_BOT_TOKEN")
    or os.getenv("BOT_TOKEN")
    or os.getenv("DISCORD_TOKEN")
    or ""
).strip()
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-me-in-render-env").strip()
FRONTEND_URL = os.getenv("FRONTEND_URL", "").strip()

ADMIN_IDS = {x.strip() for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "").split(",") if x.strip()]

ADMINISTRATOR = 0x8
MANAGE_GUILD = 0x20

COMMANDS_CATALOG = [
    {"id": "verify", "num": 1, "title": "التفعيل", "icon": "✅"},
    {"id": "auto_id", "num": 2, "title": "الهوية التلقائية", "icon": "🪪"},
    {"id": "welcome", "num": 3, "title": "الترحيب", "icon": "🛬"},
    {"id": "optional_roles", "num": 4, "title": "الرتب الاختيارية", "icon": "🗂️"},
    {"id": "tickets", "num": 5, "title": "التكت", "icon": "🎫"},
    {"id": "bank", "num": 6, "title": "البنك", "icon": "🏦"},
    {"id": "interior", "num": 7, "title": "شؤون الداخلية", "icon": "👮"},
    {"id": "phone", "num": 8, "title": "الجوال", "icon": "📱"},
    {"id": "auto_reply", "num": 9, "title": "الرد التلقائي", "icon": "💬"},
    {"id": "broadcast", "num": 10, "title": "انشر إعلانك", "icon": "📣"},
]

app = FastAPI(title=APP_NAME)

if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL DEFAULT '',
                avatar TEXT NOT NULL DEFAULT '',
                guilds_cache_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL
            )
            """
        )
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "guilds_cache_json" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN guilds_cache_json TEXT NOT NULL DEFAULT '[]'")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_resources_cache (
                guild_id TEXT PRIMARY KEY,
                channels_json TEXT NOT NULL DEFAULT '[]',
                roles_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                username TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL,
                rating INTEGER,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_command_configs (
                guild_id TEXT NOT NULL,
                command_id TEXT NOT NULL,
                config_json TEXT NOT NULL DEFAULT '{}',
                updated_by TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, command_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auto_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                trigger_text TEXT NOT NULL,
                reply_text TEXT NOT NULL,
                role_id TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dispatch_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                command_id TEXT NOT NULL,
                action TEXT NOT NULL,
                target_channel_id TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                requested_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def log_action(conn: sqlite3.Connection, actor_id: str, actor_name: str, action: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO audit_logs (actor_id, actor_name, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (actor_id, actor_name, action, detail, utc_now_iso()),
    )


def _sign_value(kind: str, raw: str, ttl_seconds: int) -> str:
    exp = int(time.time()) + ttl_seconds
    payload = f"{kind}.{raw}.{exp}"
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _verify_value(kind: str, token: str | None) -> str | None:
    if not token:
        return None
    parts = token.split(".")
    if len(parts) != 4:
        return None
    t_kind, raw, exp_str, sig = parts
    if t_kind != kind:
        return None
    payload = f"{t_kind}.{raw}.{exp_str}"
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        if int(exp_str) < int(time.time()):
            return None
    except ValueError:
        return None
    return raw


def sign_session(user_id: str) -> str:
    return _sign_value("uid", user_id, 60 * 60 * 24 * 7)


def verify_session(token: str | None) -> str | None:
    return _verify_value("uid", token)


def sign_oauth_token(access_token: str) -> str:
    return _sign_value("tok", access_token, 60 * 60 * 24 * 7)


def verify_oauth_token(token: str | None) -> str | None:
    return _verify_value("tok", token)


def get_current_user(request: Request) -> dict[str, Any] | None:
    user_id = verify_session(request.cookies.get(SESSION_COOKIE))
    if not user_id:
        return None
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return None
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "avatar": row["avatar"],
            "is_admin": row["user_id"] in ADMIN_IDS,
        }


def require_auth(user: dict[str, Any] | None = Depends(get_current_user)) -> dict[str, Any]:
    if not user:
        raise HTTPException(status_code=401, detail="سجّل دخولك عبر Discord أولاً")
    return user


def require_admin(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    if not user["is_admin"]:
        raise HTTPException(status_code=403, detail="هذا القسم مخصص للمالك / الأدمن")
    return user


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "bot_token_set": bool(DISCORD_BOT_TOKEN), "bot_token_len": len(DISCORD_BOT_TOKEN)}


@app.get("/")
def serve_index() -> Response:
    index_path = Path("index.html")
    if index_path.exists():
        return FileResponse(index_path)
    return JSONResponse({"ok": True, "service": APP_NAME})


@app.get("/auth/discord/login")
def discord_login(request: Request) -> RedirectResponse:
    if not DISCORD_CLIENT_ID:
        raise HTTPException(status_code=500, detail="DISCORD_CLIENT_ID غير مضبوط")
    redirect_uri = DISCORD_REDIRECT_URI or str(request.url_for("discord_callback"))
    params = urlencode(
        {
            "client_id": DISCORD_CLIENT_ID,
            "response_type": "code",
            "scope": "identify guilds",
            "redirect_uri": redirect_uri,
            "prompt": "consent",
        }
    )
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@app.get("/auth/discord/callback")
async def discord_callback(request: Request, code: str = "") -> RedirectResponse:
    if not code or not DISCORD_CLIENT_ID or not DISCORD_CLIENT_SECRET:
        raise HTTPException(status_code=400, detail="بيانات Discord OAuth غير مكتملة")
    redirect_uri = DISCORD_REDIRECT_URI or str(request.url_for("discord_callback"))
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://discord.com/api/oauth2/token",
            data={
                "client_id": DISCORD_CLIENT_ID,
                "client_secret": DISCORD_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبادل رمز Discord")
        access_token = token_resp.json().get("access_token", "")
        me_resp = await client.get(
            "https://discord.com/api/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if me_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل جلب بيانات المستخدم من Discord")
        discord_user = me_resp.json()

        guilds_cache: list[dict[str, Any]] = []
        g_resp = await client.get(
            "https://discord.com/api/users/@me/guilds",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if g_resp.status_code == 200:
            bot_guild_ids: set[str] = set()
            if DISCORD_BOT_TOKEN:
                br = await client.get(
                    "https://discord.com/api/users/@me/guilds",
                    headers={"Authorization": f"Bot {DISCORD_BOT_TOKEN}"},
                )
                if br.status_code == 200:
                    bot_guild_ids = {str(g.get("id")) for g in br.json()}
            for g in g_resp.json():
                try:
                    perms = int(g.get("permissions", 0))
                except (TypeError, ValueError):
                    perms = 0
                is_owner = bool(g.get("owner"))
                if not (is_owner or bool(perms & ADMINISTRATOR) or bool(perms & MANAGE_GUILD)):
                    continue
                gid = str(g["id"])
                role_label = "مالك السيرفر 👑" if is_owner else ("إدارة عليا 🛡️" if (perms & ADMINISTRATOR) else "إدارة ⚙️")
                guilds_cache.append(
                    {
                        "id": gid,
                        "name": str(g.get("name") or gid),
                        "icon": g.get("icon"),
                        "owner": is_owner,
                        "role_label": role_label,
                        "bot_present": (gid in bot_guild_ids) if DISCORD_BOT_TOKEN else None,
                    }
                )
            guilds_cache.sort(key=lambda x: (not x["owner"], x["name"]))

    user_id = str(discord_user["id"])
    username = str(discord_user.get("global_name") or discord_user.get("username") or "Discord User")
    avatar = str(discord_user.get("avatar") or "")
    now = utc_now_iso()

    with get_db() as conn:
        existing = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET username = ?, avatar = ?, guilds_cache_json = ?, updated_at = ? WHERE user_id = ?",
                (username, avatar, json.dumps(guilds_cache, ensure_ascii=False), now, user_id),
            )
        else:
            conn.execute(
                "INSERT INTO users (user_id, username, avatar, guilds_cache_json, updated_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, username, avatar, json.dumps(guilds_cache, ensure_ascii=False), now),
            )
        log_action(conn, user_id, username, "login", "Discord OAuth")
        conn.commit()

    target = FRONTEND_URL or "/"
    resp = RedirectResponse(target)
    secure_cookie = request.url.scheme == "https"
    resp.set_cookie(
        key=SESSION_COOKIE,
        value=sign_session(user_id),
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        max_age=60 * 60 * 24 * 7,
        path="/",
    )
    if access_token:
        resp.set_cookie(
            key=TOKEN_COOKIE,
            value=sign_oauth_token(access_token),
            httponly=True,
            samesite="lax",
            secure=secure_cookie,
            max_age=60 * 60 * 24 * 7,
            path="/",
        )
    return resp


@app.post("/auth/logout")
def logout(response: Response, user: dict[str, Any] | None = Depends(get_current_user)) -> dict[str, bool]:
    if user:
        with get_db() as conn:
            log_action(conn, user["user_id"], user["username"], "logout", "Session closed")
            conn.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(TOKEN_COOKIE, path="/")
    return {"ok": True}


@app.get("/auth/me")
def auth_me(user: dict[str, Any] | None = Depends(get_current_user)) -> dict[str, Any]:
    if not user:
        return {"authenticated": False, "is_admin": False, "client_id": DISCORD_CLIENT_ID}
    return {"authenticated": True, "client_id": DISCORD_CLIENT_ID, "bot_token_set": bool(DISCORD_BOT_TOKEN), **user}


@app.get("/api/discord/guilds")
async def discord_guilds(request: Request, user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    oauth_token = verify_oauth_token(request.cookies.get(TOKEN_COOKIE))
    if oauth_token:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(
                "https://discord.com/api/users/@me/guilds",
                headers={"Authorization": f"Bearer {oauth_token}"},
            )
            if r.status_code == 200:
                raw_guilds = r.json()
                bot_guild_ids: set[str] = set()
                if DISCORD_BOT_TOKEN:
                    br = await client.get(
                        "https://discord.com/api/users/@me/guilds",
                        headers={"Authorization": f"Bot {DISCORD_BOT_TOKEN}"},
                    )
                    if br.status_code == 200:
                        bot_guild_ids = {str(g.get("id")) for g in br.json()}
                guilds = []
                for g in raw_guilds:
                    try:
                        perms = int(g.get("permissions", 0))
                    except (TypeError, ValueError):
                        perms = 0
                    is_owner = bool(g.get("owner"))
                    if not (is_owner or bool(perms & ADMINISTRATOR) or bool(perms & MANAGE_GUILD)):
                        continue
                    gid = str(g["id"])
                    role_label = "مالك السيرفر 👑" if is_owner else ("إدارة عليا 🛡️" if (perms & ADMINISTRATOR) else "إدارة ⚙️")
                    guilds.append(
                        {
                            "id": gid,
                            "name": str(g.get("name") or gid),
                            "icon": g.get("icon"),
                            "owner": is_owner,
                            "role_label": role_label,
                            "bot_present": (gid in bot_guild_ids) if DISCORD_BOT_TOKEN else None,
                        }
                    )
                guilds.sort(key=lambda x: (not x["owner"], x["name"]))
                with get_db() as conn:
                    conn.execute(
                        "UPDATE users SET guilds_cache_json = ?, updated_at = ? WHERE user_id = ?",
                        (json.dumps(guilds, ensure_ascii=False), utc_now_iso(), user["user_id"]),
                    )
                    conn.commit()
                return {"guilds": guilds, "from_cache": False, "needs_relogin": False}

    with get_db() as conn:
        row = conn.execute("SELECT guilds_cache_json FROM users WHERE user_id = ?", (user["user_id"],)).fetchone()
    cached = json.loads(row["guilds_cache_json"]) if row and row["guilds_cache_json"] else []
    return {"guilds": cached, "from_cache": True, "needs_relogin": len(cached) == 0}


@app.get("/api/discord/guilds/{guild_id}/resources")
async def discord_guild_resources(
    guild_id: str,
    refresh: int = Query(default=0),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    gid = guild_id.strip()
    if not gid:
        raise HTTPException(status_code=400, detail="معرف السيرفر مطلوب")

    if not DISCORD_BOT_TOKEN:
        return {
            "bot_configured": False,
            "categories": [],
            "channels": [],
            "roles": [],
            "error": "DISCORD_BOT_TOKEN غير مضبوط في Render",
            "from_cache": False,
        }

    if not refresh:
        with get_db() as conn:
            cached = conn.execute(
                "SELECT channels_json, roles_json FROM guild_resources_cache WHERE guild_id = ?",
                (gid,),
            ).fetchone()
        if cached:
            ch_list = json.loads(cached["channels_json"] or "[]")
            rl_list = json.loads(cached["roles_json"] or "[]")
            categories = [c for c in ch_list if c.get("type") == 4]
            channels = [c for c in ch_list if c.get("type") != 4]
            if categories or channels or rl_list:
                return {
                    "bot_configured": True,
                    "categories": categories,
                    "channels": channels,
                    "roles": rl_list,
                    "error": None,
                    "from_cache": True,
                }

    headers = {"Authorization": f"Bot {DISCORD_BOT_TOKEN}"}
    categories: list[dict[str, Any]] = []
    channels: list[dict[str, Any]] = []
    roles: list[dict[str, Any]] = []
    error: str | None = None

    async with httpx.AsyncClient(timeout=15.0) as client:
        ch_resp = await client.get(f"https://discord.com/api/guilds/{gid}/channels", headers=headers)
        if ch_resp.status_code == 200:
            for ch in ch_resp.json():
                ctype = ch.get("type")
                if ctype == 4:
                    categories.append(
                        {
                            "id": str(ch["id"]),
                            "name": f"📁 {ch.get('name') or ch['id']}".strip(),
                            "type": ctype,
                            "position": ch.get("position", 0),
                        }
                    )
                else:
                    prefix = "#" if ctype in (0, 5, 15) else ("🔊 " if ctype in (2, 13) else "💬 ")
                    channels.append(
                        {
                            "id": str(ch["id"]),
                            "name": f"{prefix}{ch.get('name') or ch['id']}".strip(),
                            "type": ctype,
                            "position": ch.get("position", 0),
                        }
                    )
            categories.sort(key=lambda x: (x["position"], x["name"]))
            channels.sort(key=lambda x: (x["position"], x["name"]))
        else:
            detail_ch = (ch_resp.json() or {}).get("message", "") if ch_resp.content else ch_resp.text[:120]
            error = f"Discord channels HTTP {ch_resp.status_code}: {detail_ch}"

        role_resp = await client.get(f"https://discord.com/api/guilds/{gid}/roles", headers=headers)
        if role_resp.status_code == 200:
            for rl in role_resp.json():
                if str(rl.get("id")) == gid:
                    continue
                roles.append(
                    {
                        "id": str(rl["id"]),
                        "name": str(rl.get("name") or rl["id"]),
                        "position": rl.get("position", 0),
                    }
                )
            roles.sort(key=lambda x: (-x["position"], x["name"]))
        else:
            detail_rl = (role_resp.json() or {}).get("message", "") if role_resp.content else role_resp.text[:120]
            err_r = f"Discord roles HTTP {role_resp.status_code}: {detail_rl}"
            error = f"{error} | {err_r}" if error else err_r

    all_ch = categories + channels
    if all_ch or roles:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO guild_resources_cache (guild_id, channels_json, roles_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    channels_json = excluded.channels_json,
                    roles_json = excluded.roles_json,
                    updated_at = excluded.updated_at
                """,
                (gid, json.dumps(all_ch, ensure_ascii=False), json.dumps(roles, ensure_ascii=False), utc_now_iso()),
            )
            conn.commit()

    return {
        "bot_configured": True,
        "categories": categories,
        "channels": channels,
        "roles": roles,
        "error": error,
        "from_cache": False,
    }


@app.get("/api/commands")
def list_commands() -> dict[str, Any]:
    return {"commands": COMMANDS_CATALOG}


@app.get("/api/commands/{command_id}/config")
def get_command_config(
    command_id: str,
    guild_id: str = Query(default="default"),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    if command_id not in {c["id"] for c in COMMANDS_CATALOG}:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    gid = guild_id.strip() or "default"
    with get_db() as conn:
        row = conn.execute(
            "SELECT config_json, updated_at FROM guild_command_configs WHERE guild_id = ? AND command_id = ?",
            (gid, command_id),
        ).fetchone()
    return {
        "command_id": command_id,
        "guild_id": gid,
        "config": json.loads(row["config_json"]) if row else {},
        "updated_at": row["updated_at"] if row else None,
    }


@app.post("/api/commands/{command_id}/config")
def save_command_config(
    command_id: str,
    payload: dict[str, Any] = Body(...),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    if command_id not in {c["id"] for c in COMMANDS_CATALOG}:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    guild_id = str(payload.get("guild_id") or "").strip()
    if not guild_id:
        raise HTTPException(status_code=400, detail="اختر السيرفر أولاً")
    config_data = payload.get("config") if isinstance(payload.get("config"), dict) else {}
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO guild_command_configs (guild_id, command_id, config_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, command_id) DO UPDATE SET
                config_json = excluded.config_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (guild_id, command_id, json.dumps(config_data, ensure_ascii=False), user["user_id"], now),
        )
        log_action(conn, user["user_id"], user["username"], "save_config", f"{command_id} @ {guild_id}")
        conn.commit()
    return {"ok": True, "updated_at": now}


def _build_discord_panel_payload(command_id: str, action: str, title: str, guild_id: str, config_data: dict[str, Any]) -> dict[str, Any]:
    cmd_meta = next((c for c in COMMANDS_CATALOG if c["id"] == command_id), None)
    cmd_label = f"{cmd_meta['icon']} {cmd_meta['title']}" if cmd_meta else title

    desc_map = {
        "verify": "اضغط على زر التفعيل لاستلام رتبة التفعيل تلقائياً.",
        "auto_id": "نظام الهوية التلقائية جاهز للتحقق وإصدار الهويات.",
        "welcome": str(config_data.get("welcome_text") or "مرحباً بك في السيرفر!").strip(),
        "optional_roles": "اختر الرتب الاختيارية المناسبة لك من الأزرار بالأسفل.",
        "tickets": str(config_data.get("welcome_msg") or "اختر القسم المناسب لفتح تذكرة دعم.").strip(),
        "bank": "خدمات البنك الراجحي — اختر الخدمة المطلوبة.",
        "interior": "نظام شؤون الداخلية — رصد وسداد المخالفات.",
        "phone": "خدمات الجوال — إدارة الأرقام والرسائل.",
        "auto_reply": "تم تحديث نظام الرد التلقائي.",
        "broadcast": "نظام نشر الإعلانات جاهز.",
    }
    fields: list[dict[str, Any]] = []
    for k, v in config_data.items():
        if not v or k == "extra_roles_count":
            continue
        val_s = str(v).strip()
        if val_s.startswith("data:"):
            continue
        if k.endswith("_channel") or k in (
            "verify_channel", "welcome_channel", "loan_channel", "log_channel",
            "admin_panel_channel", "fine_channel", "pay_channel", "phone_channel", "ads_channel",
        ):
            fields.append({"name": k, "value": f"<#{val_s}>", "inline": True})
        elif k == "ticket_category":
            fields.append({"name": "الكتاقوري", "value": f"<#{val_s}>", "inline": True})
        elif k.endswith("_role") or k.startswith(("role_", "opt_role_", "fine_role_")) or k in (
            "auto_role", "staff_role", "welcome_role", "ar_role",
        ):
            fields.append({"name": k, "value": f"<@&{val_s}>", "inline": True})
        else:
            fields.append({"name": k, "value": val_s[:200], "inline": False})

    embed_obj: dict[str, Any] = {
        "title": cmd_label,
        "description": desc_map.get(command_id, "تم تجهيز الأمر من لوحة أورينا."),
        "color": 0x2563EB,
        "fields": fields[:12],
        "footer": {"text": "ORINA BOT • لوحة التحكم"},
    }
    img_url = str(config_data.get("welcome_image") or "").strip()
    if img_url.startswith(("http://", "https://")):
        embed_obj["image"] = {"url": img_url}

    msg_payload: dict[str, Any] = {"embeds": [embed_obj]}
    btn_label = "تفعيل ✅" if command_id == "verify" else ("فتح تذكرة 🎫" if command_id == "tickets" else "تنفيذ الأمر ⚡")
    msg_payload["components"] = [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 1,
                    "label": btn_label,
                    "custom_id": f"orina:{command_id}:{action}:{guild_id}",
                }
            ],
        }
    ]
    return msg_payload


@app.post("/api/commands/{command_id}/dispatch")
async def dispatch_command(
    command_id: str,
    payload: dict[str, Any] = Body(...),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    if command_id not in {c["id"] for c in COMMANDS_CATALOG}:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    guild_id = str(payload.get("guild_id") or "").strip()
    if not guild_id:
        raise HTTPException(status_code=400, detail="اختر السيرفر أولاً")
    action = str(payload.get("action") or "send_panel").strip()
    target_channel_id = str(payload.get("target_channel_id") or "").strip()
    config_data = payload.get("config") if isinstance(payload.get("config"), dict) else {}

    now = utc_now_iso()
    sent_discord = False
    discord_error = None

    if target_channel_id and DISCORD_BOT_TOKEN:
        title = str(payload.get("title") or command_id)
        msg_payload = _build_discord_panel_payload(command_id, action, title, guild_id, config_data)
        async with httpx.AsyncClient(timeout=12.0) as client:
            r = await client.post(
                f"https://discord.com/api/channels/{target_channel_id}/messages",
                headers={"Authorization": f"Bot {DISCORD_BOT_TOKEN}", "Content-Type": "application/json"},
                json=msg_payload,
            )
            if r.status_code in (200, 201):
                sent_discord = True
            else:
                try:
                    err_body = (r.json() or {}).get("message", "")
                except Exception:
                    err_body = r.text[:120]
                discord_error = f"HTTP {r.status_code}: {err_body}"

    status = "sent" if sent_discord else "pending"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO guild_command_configs (guild_id, command_id, config_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, command_id) DO UPDATE SET
                config_json = excluded.config_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (guild_id, command_id, json.dumps(config_data, ensure_ascii=False), user["user_id"], now),
        )
        conn.execute(
            """
            INSERT INTO dispatch_queue (guild_id, command_id, action, target_channel_id, payload_json, status, requested_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (guild_id, command_id, action, target_channel_id, json.dumps(config_data, ensure_ascii=False), status, user["user_id"], now),
        )
        log_action(conn, user["user_id"], user["username"], f"dispatch:{action}", f"{command_id} -> {target_channel_id} ({status})")
        conn.commit()

    return {"ok": True, "status": status, "sent_discord": sent_discord, "discord_error": discord_error}


@app.get("/api/auto-replies")
def list_auto_replies(guild_id: str = Query(...), user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, guild_id, trigger_text, reply_text, role_id, created_at FROM auto_replies WHERE guild_id = ? ORDER BY id DESC",
            (guild_id.strip(),),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@app.post("/api/auto-replies")
def add_auto_reply(payload: dict[str, Any] = Body(...), user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    guild_id = str(payload.get("guild_id") or "").strip()
    trigger_text = str(payload.get("trigger_text") or "").strip()
    reply_text = str(payload.get("reply_text") or "").strip()
    role_id = str(payload.get("role_id") or "").strip()
    if not guild_id or not trigger_text or not reply_text or not role_id:
        raise HTTPException(status_code=400, detail="السيرفر والاختصار والرد والرتبة إلزامية")
    now = utc_now_iso()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO auto_replies (guild_id, trigger_text, reply_text, role_id, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (guild_id, trigger_text, reply_text, role_id, user["user_id"], now),
        )
        log_action(conn, user["user_id"], user["username"], "auto_reply_add", f"{trigger_text} @ {guild_id}")
        conn.commit()
    return {"ok": True, "id": cur.lastrowid}


@app.delete("/api/auto-replies/{reply_id}")
def delete_auto_reply(reply_id: int, user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT id, trigger_text, guild_id FROM auto_replies WHERE id = ?", (reply_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="الرد غير موجود")
        conn.execute("DELETE FROM auto_replies WHERE id = ?", (reply_id,))
        log_action(conn, user["user_id"], user["username"], "auto_reply_del", f"{row['trigger_text']} @ {row['guild_id']}")
        conn.commit()
    return {"ok": True}


@app.post("/api/feedback")
def submit_feedback(payload: dict[str, Any] = Body(...), user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    kind = str(payload.get("kind") or "rating").strip()
    if kind not in {"rating", "issue", "suggestion"}:
        raise HTTPException(status_code=400, detail="نوع غير صالح")
    message = str(payload.get("message") or "").strip()
    if len(message) < 2:
        raise HTTPException(status_code=400, detail="اكتب رسالة أطول قليلاً")
    rating = payload.get("rating")
    if kind == "rating":
        try:
            rating = int(rating)
            if rating < 1 or rating > 5:
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="التقييم يجب أن يكون بين 1 و 5")
    else:
        rating = None

    with get_db() as conn:
        conn.execute(
            "INSERT INTO feedback (user_id, username, kind, rating, message, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user["user_id"], user["username"], kind, rating, message, utc_now_iso()),
        )
        log_action(conn, user["user_id"], user["username"], "feedback", kind)
        conn.commit()
    return {"ok": True}


@app.get("/api/admin/stats")
def admin_stats(user: dict[str, Any] = Depends(require_admin)) -> dict[str, int]:
    with get_db() as conn:
        users_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        feedback_count = conn.execute("SELECT COUNT(*) AS c FROM feedback").fetchone()["c"]
        configured_count = conn.execute("SELECT COUNT(*) AS c FROM guild_command_configs").fetchone()["c"]
        dispatched_count = conn.execute("SELECT COUNT(*) AS c FROM dispatch_queue").fetchone()["c"]
    return {
        "users": users_count,
        "feedback": feedback_count,
        "configured_commands": configured_count,
        "dispatched": dispatched_count,
    }


@app.get("/api/admin/users")
def admin_users(user: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT user_id, username, updated_at FROM users ORDER BY updated_at DESC LIMIT 200"
        ).fetchall()
    return {"users": [dict(r) for r in rows]}


@app.get("/api/admin/feedback")
def admin_feedback(user: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with get_db() as conn:
        ratings = conn.execute(
            "SELECT id, user_id, username, rating, message, created_at FROM feedback WHERE kind = 'rating' ORDER BY id DESC LIMIT 200"
        ).fetchall()
        issues = conn.execute(
            "SELECT id, user_id, username, message, created_at FROM feedback WHERE kind = 'issue' ORDER BY id DESC LIMIT 200"
        ).fetchall()
        suggestions = conn.execute(
            "SELECT id, user_id, username, message, created_at FROM feedback WHERE kind = 'suggestion' ORDER BY id DESC LIMIT 200"
        ).fetchall()
    return {
        "ratings": [dict(r) for r in ratings],
        "issues": [dict(r) for r in issues],
        "suggestions": [dict(r) for r in suggestions],
    }


@app.get("/api/bot/queue")
def bot_get_queue(
    guild_id: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    request: Request = None,
) -> dict[str, Any]:
    secret = os.getenv("BOT_QUEUE_SECRET", "").strip()
    if secret and request is not None:
        if request.headers.get("Authorization", "") != f"Bearer {secret}":
            raise HTTPException(status_code=401, detail="Unauthorized bot")
    with get_db() as conn:
        if guild_id:
            rows = conn.execute(
                "SELECT * FROM dispatch_queue WHERE status = 'pending' AND guild_id = ? ORDER BY id ASC LIMIT ?",
                (guild_id.strip(), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM dispatch_queue WHERE status = 'pending' ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        try:
            d["config"] = json.loads(d.get("payload_json") or "{}")
        except Exception:
            d["config"] = {}
        items.append(d)
    return {"items": items}


@app.post("/api/bot/queue/{queue_id}/ack")
def bot_ack_queue(
    queue_id: int,
    payload: dict[str, Any] = Body(default={}),
    request: Request = None,
) -> dict[str, Any]:
    secret = os.getenv("BOT_QUEUE_SECRET", "").strip()
    if secret and request is not None:
        if request.headers.get("Authorization", "") != f"Bearer {secret}":
            raise HTTPException(status_code=401, detail="Unauthorized bot")
    status = str(payload.get("status") or "done").strip()
    if status not in {"done", "failed", "processing"}:
        status = "done"
    with get_db() as conn:
        row = conn.execute("SELECT id FROM dispatch_queue WHERE id = ?", (queue_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="غير موجود")
        conn.execute("UPDATE dispatch_queue SET status = ? WHERE id = ?", (status, queue_id))
        conn.commit()
    return {"ok": True, "id": queue_id, "status": status}


@app.get("/api/admin/logs")
def admin_logs(user: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT actor_name, actor_id, action, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT 100"
        ).fetchall()
    return {"logs": [dict(r) for r in rows]}
