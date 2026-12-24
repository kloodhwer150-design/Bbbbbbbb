import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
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
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-me-in-render-env").strip()
FRONTEND_URL = os.getenv("FRONTEND_URL", "").strip()

ADMIN_IDS = {x.strip() for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "").split(",") if x.strip()]

ADMINISTRATOR = 0x8
MANAGE_GUILD = 0x20

COMMANDS_CATALOG = [
    {"id": "verify", "num": 1, "title": "التفعيل", "icon": "✅", "premium": False},
    {"id": "auto_id", "num": 2, "title": "الهوية التلقائية", "icon": "🪪", "premium": False},
    {"id": "welcome", "num": 3, "title": "الترحيب", "icon": "🎉", "premium": False},
    {"id": "tickets", "num": 4, "title": "التذاكر", "icon": "🎟️", "premium": False},
    {"id": "bank", "num": 5, "title": "البنك", "icon": "🏦", "premium": False},
    {"id": "interior", "num": 6, "title": "شؤون الداخلية", "icon": "🚨", "premium": False},
    {"id": "phone", "num": 7, "title": "الجوال", "icon": "📱", "premium": False},
    {"id": "broadcast", "num": 8, "title": "أرسل إعلانك", "icon": "📢", "premium": True},
    {"id": "avatar", "num": 9, "title": "صورة البوت", "icon": "💎", "premium": True},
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
                prime_active INTEGER NOT NULL DEFAULT 0,
                prime_expires_at TEXT,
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
                edition TEXT NOT NULL DEFAULT 'free',
                config_json TEXT NOT NULL DEFAULT '{}',
                updated_by TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, command_id, edition)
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


def is_prime_valid(row: sqlite3.Row) -> bool:
    if not row["prime_active"]:
        return False
    exp = row["prime_expires_at"]
    if not exp:
        return True
    try:
        return datetime.fromisoformat(exp) > datetime.now(timezone.utc)
    except ValueError:
        return False


def get_current_user(request: Request) -> dict[str, Any] | None:
    user_id = verify_session(request.cookies.get(SESSION_COOKIE))
    if not user_id:
        return None
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            return None
        prime_active = is_prime_valid(row)
        if row["prime_active"] and not prime_active:
            conn.execute(
                "UPDATE users SET prime_active = 0, prime_expires_at = NULL, updated_at = ? WHERE user_id = ?",
                (utc_now_iso(), user_id),
            )
            conn.commit()
        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "avatar": row["avatar"],
            "prime_active": prime_active,
            "prime_expires_at": row["prime_expires_at"] if prime_active else None,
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
def health() -> dict[str, bool]:
    return {"ok": True}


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
                """
                INSERT INTO users (user_id, username, avatar, prime_active, prime_expires_at, guilds_cache_json, updated_at)
                VALUES (?, ?, ?, 0, NULL, ?, ?)
                """,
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
        return {"authenticated": False, "is_admin": False, "prime_active": False, "client_id": DISCORD_CLIENT_ID}
    return {"authenticated": True, "client_id": DISCORD_CLIENT_ID, **user}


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
            "channels": [],
            "roles": [],
            "channels_error": "DISCORD_BOT_TOKEN غير مضبوط في Render",
            "roles_error": "DISCORD_BOT_TOKEN غير مضبوط في Render",
            "from_cache": False,
        }

    if not refresh:
        with get_db() as conn:
            cached = conn.execute(
                "SELECT channels_json, roles_json, updated_at FROM guild_resources_cache WHERE guild_id = ?",
                (gid,),
            ).fetchone()
        if cached:
            ch_list = json.loads(cached["channels_json"] or "[]")
            rl_list = json.loads(cached["roles_json"] or "[]")
            if ch_list or rl_list:
                return {
                    "bot_configured": True,
                    "channels": ch_list,
                    "roles": rl_list,
                    "channels_error": None,
                    "roles_error": None,
                    "from_cache": True,
                }

    headers = {"Authorization": f"Bot {DISCORD_BOT_TOKEN}"}
    channels: list[dict[str, Any]] = []
    roles: list[dict[str, Any]] = []
    channels_error: str | None = None
    roles_error: str | None = None

    async with httpx.AsyncClient(timeout=15.0) as client:
        ch_resp = await client.get(f"https://discord.com/api/guilds/{gid}/channels", headers=headers)
        if ch_resp.status_code == 200:
            for ch in ch_resp.json():
                ctype = ch.get("type")
                if ctype in (0, 5, 15, 2):
                    prefix = "#" if ctype != 2 else "🔊 "
                    channels.append(
                        {
                            "id": str(ch["id"]),
                            "name": f"{prefix}{ch.get('name') or ch['id']}".strip(),
                            "type": ctype,
                            "position": ch.get("position", 0),
                        }
                    )
            channels.sort(key=lambda x: (x["type"] == 2, x["position"], x["name"]))
        else:
            channels_error = f"Discord channels HTTP {ch_resp.status_code}"

        role_resp = await client.get(f"https://discord.com/api/guilds/{gid}/roles", headers=headers)
        if role_resp.status_code == 200:
            for rl in role_resp.json():
                if str(rl.get("name")) == "@everyone":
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
            roles_error = f"Discord roles HTTP {role_resp.status_code}"

    if channels or roles:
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
                (gid, json.dumps(channels, ensure_ascii=False), json.dumps(roles, ensure_ascii=False), utc_now_iso()),
            )
            conn.commit()

    return {
        "bot_configured": True,
        "channels": channels,
        "roles": roles,
        "channels_error": channels_error,
        "roles_error": roles_error,
        "from_cache": False,
    }


@app.get("/api/prime/status")
def prime_status(user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    return {"prime": user["prime_active"], "prime_expires_at": user["prime_expires_at"]}


@app.get("/api/commands")
def list_commands(user: dict[str, Any] | None = Depends(get_current_user)) -> dict[str, Any]:
    return {"commands": COMMANDS_CATALOG, "prime_active": bool(user and user["prime_active"])}


@app.get("/api/commands/{command_id}/config")
def get_command_config(
    command_id: str,
    guild_id: str = Query(default="default"),
    edition: str = Query(default="free"),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    if command_id not in {c["id"] for c in COMMANDS_CATALOG}:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    ed = "premium" if edition == "premium" else "free"
    gid = guild_id.strip() or "default"
    with get_db() as conn:
        row = conn.execute(
            "SELECT config_json, updated_at FROM guild_command_configs WHERE guild_id = ? AND command_id = ? AND edition = ?",
            (gid, command_id, ed),
        ).fetchone()
    return {
        "command_id": command_id,
        "guild_id": gid,
        "edition": ed,
        "config": json.loads(row["config_json"]) if row else {"enabled": True, "channel_id": "", "role_id": "", "message": ""},
        "updated_at": row["updated_at"] if row else None,
    }


@app.post("/api/commands/{command_id}/config")
def save_command_config(
    command_id: str,
    payload: dict[str, Any] = Body(...),
    user: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    cmd = next((c for c in COMMANDS_CATALOG if c["id"] == command_id), None)
    if not cmd:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    edition = "premium" if payload.get("edition") == "premium" else "free"
    guild_id = str(payload.get("guild_id") or "default").strip() or "default"
    config_obj = {
        "enabled": bool(payload.get("enabled", True)),
        "channel_id": str(payload.get("channel_id") or "").strip(),
        "role_id": str(payload.get("role_id") or "").strip(),
        "message": str(payload.get("message") or "").strip(),
    }
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO guild_command_configs (guild_id, command_id, edition, config_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, command_id, edition) DO UPDATE SET
                config_json = excluded.config_json,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (guild_id, command_id, edition, json.dumps(config_obj, ensure_ascii=False), user["user_id"], now),
        )
        log_action(conn, user["user_id"], user["username"], "save_command", f"{command_id} ({edition}) @ {guild_id}")
        conn.commit()
    return {"ok": True, "updated_at": now}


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
        prime_count = conn.execute("SELECT COUNT(*) AS c FROM users WHERE prime_active = 1").fetchone()["c"]
        feedback_count = conn.execute("SELECT COUNT(*) AS c FROM feedback").fetchone()["c"]
        configured_count = conn.execute("SELECT COUNT(*) AS c FROM guild_command_configs").fetchone()["c"]
    return {
        "users": users_count,
        "prime_users": prime_count,
        "feedback": feedback_count,
        "configured_commands": configured_count,
    }


@app.get("/api/admin/users")
def admin_users(user: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT user_id, username, prime_active, prime_expires_at, updated_at FROM users ORDER BY updated_at DESC LIMIT 200"
        ).fetchall()
    return {"users": [dict(r) for r in rows]}


@app.post("/api/admin/prime")
def admin_prime(payload: dict[str, Any] = Body(...), admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    user_id = str(payload.get("user_id") or "").strip()
    if not user_id:
        raise HTTPException(status_code=400, detail="أدخل User ID")
    prime = bool(payload.get("prime", True))
    days = int(payload.get("days") or 0)
    expires_at = None
    if prime and days > 0:
        expires_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    now = utc_now_iso()

    with get_db() as conn:
        existing = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET prime_active = ?, prime_expires_at = ?, updated_at = ? WHERE user_id = ?",
                (1 if prime else 0, expires_at, now, user_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO users (user_id, username, avatar, prime_active, prime_expires_at, guilds_cache_json, updated_at)
                VALUES (?, ?, '', ?, ?, '[]', ?)
                """,
                (user_id, f"User {user_id}", 1 if prime else 0, expires_at, now),
            )
        log_action(conn, admin["user_id"], admin["username"], "prime_toggle", f"{user_id} -> {prime} ({days}d)")
        conn.commit()
    return {"ok": True, "user_id": user_id, "prime_active": prime, "prime_expires_at": expires_at}


@app.get("/api/admin/logs")
def admin_logs(user: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT actor_name, actor_id, action, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT 100"
        ).fetchall()
    return {"logs": [dict(r) for r in rows]}
