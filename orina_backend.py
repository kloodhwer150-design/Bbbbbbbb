import base64
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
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
    "bot_commands_queue": [],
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


def _is_owner(user: dict[str, Any]) -> bool:
    return str(user.get("id")) == OWNER_ID or str(user.get("username", "")).lower() == OWNER_HANDLE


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


async def _discord_patch_avatar(avatar_data_url: str) -> dict[str, Any]:
    headers = _bot_headers()
    if not headers or not avatar_data_url:
        return {"ok": False, "reason": "missing_bot_token_or_image"}
    m = re.match(r"^data:(image/[a-zA-Z0-9+.-]+);base64,(.+)$", avatar_data_url)
    if not m:
        return {"ok": False, "reason": "invalid_image"}
    mime, b64 = m.group(1), m.group(2)
    try:
        raw = base64.b64decode(b64, validate=True)
        if len(raw) > 8 * 1024 * 1024:
            return {"ok": False, "reason": "image_too_large"}
    except Exception:
        return {"ok": False, "reason": "decode_error"}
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
    user_guilds = sess.get("guilds", [])
    user_guild_ids = {str(g.get("id")) for g in user_guilds if g.get("id")}
    guilds_out: list[dict[str, Any]] = []

    if headers:
        async with httpx.AsyncClient(timeout=12.0) as client:
            g_res = await client.get(f"{DISCORD_API_BASE}/users/@me/guilds", headers=headers)
            if g_res.status_code == 200:
                bot_guild_ids = {str(g.get("id")) for g in g_res.json()}

            for g in user_guilds:
                gid = str(g["id"])
                perms = int(g.get("permissions", "0") or 0)
                can_manage = bool(g.get("owner") or (perms & 0x8) or (perms & 0x20))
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

                guilds_out.append({
                    "id": gid,
                    "name": g.get("name", gid),
                    "icon": icon,
                    "can_manage": can_manage,
                    "bot_in": bot_in,
                    "channels": chans,
                    "roles": roles,
                })
    else:
        guilds_out = [
            {
                "id": str(g["id"]),
                "name": g.get("name", str(g["id"])),
                "icon": f"https://cdn.discordapp.com/icons/{g['id']}/{g['icon']}.png?size=128" if g.get("icon") else "",
                "can_manage": True,
                "bot_in": False,
                "channels": [],
                "roles": [],
            }
            for g in user_guilds
        ]

    scoped_configs = {
        gid: cfg for gid, cfg in store.get("guild_configs", {}).items() if gid in user_guild_ids
    }
    return {"guilds": guilds_out, "configs": scoped_configs}


@app.post("/api/command")
async def api_command(payload: CommandPayload, request: Request):
    store = _load_store()
    sess = _get_session(request, store)
    if not sess:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")

    user_guild_ids = {str(g.get("id")) for g in sess.get("guilds", []) if g.get("id")}
    gid = str(payload.guild_id or "")
    if not gid or (user_guild_ids and gid not in user_guild_ids):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية على هذا السيرفر")

    cmd = payload.command
    data = payload.data or {}

    if cmd == "ticket_panel":
        depts = [str(x).strip() for x in (data.get("departments") or []) if str(x).strip()][:7]
        extras = [str(x) for x in (data.get("extra_fields") or [])][:15]
        while len(extras) < 15:
            extras.append("")
        data["departments"] = depts
        data["extra_fields"] = extras

    if cmd == "bank_admin_panel":
        data["admin_roles"] = [str(x).strip() for x in (data.get("admin_roles") or []) if str(x).strip()][:5]

    if cmd == "interior_panel":
        data["officer_roles"] = [str(x).strip() for x in (data.get("officer_roles") or []) if str(x).strip()][:5]

    gcfg = store.setdefault("guild_configs", {}).setdefault(gid, {})
    gcfg[cmd] = {**data, "updated_at": _now_iso(), "updated_by": str(sess.get("user", {}).get("id", ""))}

    queue_item = {
        "id": secrets.token_hex(8),
        "guild_id": gid,
        "command": cmd,
        "channel_id": payload.channel_id,
        "data": data,
        "at": _now_iso(),
    }
    store["bot_commands_queue"].append(queue_item)
    _save_store(store)
    return {"ok": True, "queued": queue_item}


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
    items = list(store.get("bot_commands_queue", []))
    store["bot_commands_queue"] = []
    _save_store(store)
    return {"commands": items, "configs": store.get("guild_configs", {})}


DASHBOARD_HTML = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ORINA BOT</title>
  <style>
    :root { --bg1:#06132b; --bg2:#030917; --card:#0b1c3d; --card2:#061024; --line:rgba(96,165,250,.24); --gold:#f5c451; --blue:#2563eb; --text:#f3f4f6; --muted:#93c5fd; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:radial-gradient(circle at 20% 5%,rgba(59,130,246,.22),transparent 45%),linear-gradient(180deg,var(--bg1),var(--bg2)); color:var(--text); min-height:100vh; }
    .hidden { display:none !important; }
    .wrap { max-width:820px; margin:0 auto; padding:18px 14px 64px; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:20px; padding:18px; margin-bottom:14px; }
    .hero { text-align:center; padding:34px 20px; }
    .badge { display:inline-block; padding:5px 14px; border-radius:999px; background:rgba(245,196,81,.15); border:1px solid rgba(245,196,81,.45); color:var(--gold); font-size:12px; font-weight:700; margin-bottom:12px; }
    .btn { display:block; width:100%; padding:13px 14px; border-radius:12px; border:1px solid rgba(147,197,253,.35); background:var(--blue); color:#fff; font-weight:700; text-decoration:none; cursor:pointer; margin-top:10px; text-align:center; }
    .btn.gold { background:linear-gradient(135deg,#f5c451,#d97706); color:#091124; border-color:transparent; }
    .btn.ghost { background:var(--card2); }
    .guilds-grid { display:grid; gap:12px; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); }
    .gcard { background:var(--card2); border:1px solid var(--line); border-radius:16px; padding:14px; display:flex; flex-direction:column; gap:10px; }
    .gtop { display:flex; gap:10px; align-items:center; }
    .gicon { width:48px; height:48px; border-radius:14px; background:var(--card); display:grid; place-items:center; font-weight:800; overflow:hidden; flex-shrink:0; }
    .gicon img { width:100%; height:100%; object-fit:cover; }
    label { display:block; font-size:13px; color:var(--muted); margin-top:12px; }
    input, select, textarea { width:100%; padding:11px 12px; border-radius:12px; border:1px solid var(--line); background:var(--card2); color:var(--text); margin-top:6px; font-size:14px; }
    .preview { margin-top:10px; max-width:220px; max-height:150px; border-radius:12px; border:1px solid var(--line); object-fit:cover; display:block; }
    .grid2 { display:grid; gap:10px; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); }
    .toast { position:fixed; bottom:18px; left:18px; right:18px; max-width:420px; margin:0 auto; background:#0f172a; border:1px solid var(--gold); padding:12px; border-radius:12px; text-align:center; z-index:200; }
    table { width:100%; border-collapse:collapse; margin-top:10px; }
    th, td { border-bottom:1px solid var(--line); padding:8px; text-align:right; font-size:13px; }
    .drawer-backdrop { position:fixed; inset:0; background:rgba(0,0,0,.6); z-index:120; }
    .drawer { position:fixed; top:0; right:0; width:min(330px,88vw); height:100vh; background:#07132b; border-left:1px solid var(--line); padding:16px; overflow-y:auto; z-index:130; display:flex; flex-direction:column; gap:6px; }
    .drawer-title { font-size:12px; color:var(--gold); font-weight:700; margin:10px 4px 4px; }
    .nav-item { width:100%; text-align:right; padding:11px 12px; border-radius:12px; border:1px solid transparent; background:transparent; color:var(--text); font-weight:700; cursor:pointer; font-size:14px; }
    .nav-item.active { background:rgba(245,196,81,.16); border-color:rgba(245,196,81,.45); color:var(--gold); }
    .topbar { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }
    .menu-btn { padding:9px 14px; border-radius:12px; border:1px solid var(--line); background:var(--card2); color:var(--text); font-weight:700; cursor:pointer; }
  </style>
</head>
<body>
  <div id="drawerBackdrop" class="drawer-backdrop hidden" onclick="toggleDrawer(false)"></div>
  <aside id="drawer" class="drawer hidden">
    <div class="topbar" style="margin-bottom:6px;">
      <strong>أوامر اللوحة</strong>
      <button class="menu-btn" onclick="toggleDrawer(false)">✕</button>
    </div>
    <div id="drawerItems"></div>
    <div id="ownerDrawerSection" class="hidden">
      <div class="drawer-title">ملك الداشبورد</div>
      <button class="nav-item" id="nav-owner_inbox" onclick="selectTab('owner_inbox')">الاقتراحات والشكاوى والتقييمات 📥</button>
      <button class="nav-item" id="nav-support_members" onclick="selectTab('support_members')">أعضاء سيرفر الدعم الفني 👥</button>
    </div>
  </aside>

  <div class="wrap">
    <section id="loginView" class="card hero">
      <div class="badge">ORINA BOT</div>
      <h1 style="margin:0 0 8px;">لوحة تحكم أورينا</h1>
      <p style="color:var(--muted);margin:0 0 18px;">سجّل دخولك لعرض سيرفراتك وإدارة إعداداتها.</p>
      <a class="btn gold" href="/auth/discord/login">تسجيل الدخول عبر Discord</a>
    </section>

    <section id="guildsView" class="card hidden">
      <div class="topbar" style="margin-bottom:14px;">
        <div>
          <strong id="userLabel">مستخدم</strong>
          <div style="font-size:12px;color:var(--muted);">سيرفراتك فقط</div>
        </div>
        <a class="btn ghost" style="width:auto;margin:0;padding:8px 14px;" href="/auth/discord/logout">خروج</a>
      </div>
      <div id="guildsGrid" class="guilds-grid"></div>
    </section>

    <section id="panelView" class="hidden">
      <div class="card topbar">
        <div style="display:flex;align-items:center;gap:10px;">
          <button class="menu-btn" onclick="toggleDrawer(true)">☰ القائمة</button>
          <div>
            <strong id="activeGuildName">السيرفر</strong>
            <div id="activeGuildId" style="font-size:12px;color:var(--muted);"></div>
          </div>
        </div>
        <button class="btn ghost" style="width:auto;margin:0;padding:8px 14px;" onclick="backToGuilds()">تغيير السيرفر</button>
      </div>
      <div id="panelHost"></div>
    </section>
  </div>
  <div id="toast" class="toast hidden"></div>

  <script>
    const ORDER = [
      ["identity", "الهوية 🪪"],
      ["welcome", "الترحيب 🛬"],
      ["ticket", "التكت 🎫"],
      ["autoreply", "الرد التلقائي 🤖"],
      ["bank", "البنك 🏦"],
      ["interior", "شؤون الداخليه 👮"],
      ["phone", "الجوال 📱"],
      ["announce", "ارسل إعلانك 📣"],
      ["rating", "تـقـيـيـم الـبوت 🤍"],
      ["issue", "رفع مشكله ⚠️"],
      ["suggestion", "اقتراحاتكم 🗳️"],
      ["prime", "البرايم ✨"]
    ];

    let state = { user: null, isOwner: false, guilds: [], guildId: "", tab: "identity", configs: {}, inbox: [], supportMembers: [] };

    function toast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg; el.classList.remove("hidden");
      clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.add("hidden"), 2500);
    }

    function toggleDrawer(open) {
      document.getElementById("drawer").classList.toggle("hidden", !open);
      document.getElementById("drawerBackdrop").classList.toggle("hidden", !open);
    }

    function fileToDataUrl(input, cb) {
      const f = input.files?.[0];
      if (!f) return;
      const r = new FileReader();
      r.onload = () => cb(String(r.result || ""));
      r.readAsDataURL(f);
    }

    function currentGuild() { return state.guilds.find(x => String(x.id) === String(state.guildId)) || {}; }
    function channelOpts(selected = "") {
      const chans = currentGuild().channels || [];
      return `<option value="">— اختر الروم —</option>` + chans.map(c => `<option value="${c.id}" ${String(c.id)===String(selected)?"selected":""}>${c.name}</option>`).join("");
    }
    function roleOpts(selected = "", required = false) {
      const roles = currentGuild().roles || [];
      const first = required ? `<option value="">— اختر الرتبة (إلزامي) —</option>` : `<option value="">— اختر الرتبة (اختياري) —</option>`;
      return first + roles.map(r => `<option value="${r.id}" ${String(r.id)===String(selected)?"selected":""}>${r.name}</option>`).join("");
    }
    function gcfg(key) { return (state.configs?.[state.guildId]?.[key]) || {}; }

    function renderDrawer() {
      document.getElementById("drawerItems").innerHTML = ORDER.map(([k, label]) =>
        `<button class="nav-item ${state.tab===k?"active":""}" id="nav-${k}" onclick="selectTab('${k}')">${label}</button>`
      ).join("");
      if (state.isOwner) {
        document.getElementById("ownerDrawerSection").classList.remove("hidden");
        document.getElementById("nav-owner_inbox")?.classList.toggle("active", state.tab === "owner_inbox");
        document.getElementById("nav-support_members")?.classList.toggle("active", state.tab === "support_members");
      }
    }

    async function selectTab(tab) {
      state.tab = tab;
      toggleDrawer(false);
      renderDrawer();
      if (tab === "owner_inbox" && state.isOwner) await loadOwnerInbox();
      if (tab === "support_members" && state.isOwner) await loadSupportMembers();
      renderPanel();
    }

    function renderGuilds() {
      const grid = document.getElementById("guildsGrid");
      if (!state.guilds.length) { grid.innerHTML = `<div style="color:var(--muted);">لا توجد سيرفرات مرتبطة بحسابك.</div>`; return; }
      grid.innerHTML = state.guilds.map(g => {
        const icon = g.icon ? `<img src="${g.icon}" alt="" />` : (g.name || "S").slice(0, 2);
        const inv = `https://discord.com/oauth2/authorize?client_id=1583202191920074794&permissions=8&scope=bot%20applications.commands&guild_id=${g.id}&disable_guild_select=true`;
        return `<div class="gcard"><div class="gtop"><div class="gicon">${icon}</div><div><div style="font-weight:700;">${g.name}</div><div style="font-size:11px;color:var(--muted);">${g.id}</div></div></div>${g.bot_in ? `<button class="btn gold" style="margin:0;" onclick="openGuild('${g.id}')">فتح لوحة التحكم</button>` : `<a class="btn" style="margin:0;" target="_blank" rel="noopener" href="${inv}">إضافة البوت للسيرفر</a>`}</div>`;
      }).join("");
    }

    function openGuild(gid) {
      state.guildId = String(gid);
      const g = currentGuild();
      document.getElementById("activeGuildName").textContent = g.name || state.guildId;
      document.getElementById("activeGuildId").textContent = `ID: ${state.guildId}`;
      document.getElementById("guildsView").classList.add("hidden");
      document.getElementById("panelView").classList.remove("hidden");
      renderDrawer(); renderPanel();
    }

    function backToGuilds() {
      toggleDrawer(false);
      document.getElementById("panelView").classList.add("hidden");
      document.getElementById("guildsView").classList.remove("hidden");
    }

    function renderPanel() {
      const host = document.getElementById("panelHost");
      const t = state.tab;
      if (t === "identity") {
        const c = gcfg("identity");
        host.innerHTML = `<div class="card"><h3>الهوية 🪪</h3><label>روم الهوية</label><select id="id_ch">${channelOpts(c.channel)}</select><label>بداية الهويات</label><input id="id_start" value="${c.start||""}" /><label>صورة الهوية من المعرض</label><input type="file" accept="image/*" onchange="fileToDataUrl(this,u=>{window._idImg=u;document.getElementById('id_prev').src=u;})" /><img id="id_prev" class="preview" src="${c.image||""}" /><button class="btn gold" onclick="sendCmd('identity',{channel:val('id_ch'),start:val('id_start'),image:window._idImg||gcfg('identity').image||''},val('id_ch'))">حفظ</button></div>`;
      } else if (t === "welcome") {
        const c = gcfg("welcome");
        host.innerHTML = `<div class="card"><h3>الترحيب 🛬</h3><label>روم الترحيب</label><select id="w_ch">${channelOpts(c.channel)}</select><label>رسالة الترحيب</label><textarea id="w_msg" rows="3">${c.message||""}</textarea><label>صورة الترحيب من المعرض</label><input type="file" accept="image/*" onchange="fileToDataUrl(this,u=>{window._wImg=u;document.getElementById('w_prev').src=u;})" /><img id="w_prev" class="preview" src="${c.image||""}" /><button class="btn gold" onclick="sendCmd('welcome',{channel:val('w_ch'),message:val('w_msg'),image:window._wImg||gcfg('welcome').image||''},val('w_ch'))">حفظ</button></div>`;
      } else if (t === "ticket") {
        const c = gcfg("ticket_panel");
        const depts = c.departments || [""];
        const extras = c.extra_fields || Array(15).fill("");
        host.innerHTML = `<div class="card"><h3>التكت 🎫 — /16_ticket_panel (20 فراغ)</h3><div class="grid2"><div><label>1. تحديد الكتاقوري</label><select id="tk_cat">${channelOpts(c.category)}</select></div><div><label>2. رتبة الإدارة</label><select id="tk_role">${roleOpts(c.admin_role,false)}</select></div><div><label>3. لوق التكت</label><select id="tk_log">${channelOpts(c.log_channel)}</select></div><div><label>4. رسالة ترحيب التكت</label><input id="tk_wel" value="${c.welcome_msg||""}" /></div></div><label>5. أسماء الأقسام (الحد الأقصى 7)</label><div id="tk_depts">${depts.slice(0,7).map((d,i)=>`<input class="tk_dept_in" value="${d||""}" placeholder="قسم ${i+1}" />`).join("")}</div><button class="btn ghost" onclick="addDept()">إضافة قسم</button><div class="grid2" style="margin-top:8px;">${extras.slice(0,15).map((x,i)=>`<div><label>فراغ ${i+6}</label><input class="tk_ex_in" value="${x||""}" /></div>`).join("")}</div><button class="btn gold" onclick="saveTicket()">حفظ</button></div>`;
      } else if (t === "autoreply") {
        const c = gcfg("autoreply");
        host.innerHTML = `<div class="card"><h3>الرد التلقائي 🤖</h3><label>الكلمة</label><input id="ar_k" value="${c.trigger||""}" /><label>الرد</label><textarea id="ar_v" rows="3">${c.response||""}</textarea><button class="btn gold" onclick="sendCmd('autoreply',{trigger:val('ar_k'),response:val('ar_v')})">حفظ</button></div>`;
      } else if (t === "bank") {
        const cCitizen = gcfg("bank_panel"), cAdmin = gcfg("bank_admin_panel"), roles = cAdmin.admin_roles || [""];
        host.innerHTML = `<div class="card"><h3>البنك 🏦</h3><label>خدمات المواطنين — /05_bank_panel</label><select id="bk_c_ch">${channelOpts(cCitizen.channel)}</select><button class="btn gold" onclick="sendCmd('bank_panel',{channel:val('bk_c_ch')},val('bk_c_ch'))">حفظ /05_bank_panel</button><hr style="border-color:var(--line);margin:18px 0;" /><label>إدارة البنك — /06_bank_admin_panel</label><select id="bk_a_ch">${channelOpts(cAdmin.channel)}</select><label>رتب الصلاحيات (حد أقصى 5 — الأول إلزامي)</label><div id="bk_roles">${roles.slice(0,5).map((r,i)=>`<select class="bk_role_sel">${roleOpts(r,i===0)}</select>`).join("")}</div><button class="btn ghost" onclick="addRoleSelect('bk_roles',5,'bk_role_sel')">إضافة رتبة</button><button class="btn gold" onclick="saveBankAdmin()">حفظ /06_bank_admin_panel</button></div>`;
      } else if (t === "interior") {
        const c = gcfg("interior_panel"), roles = c.officer_roles || [""];
        host.innerHTML = `<div class="card"><h3>شؤون الداخليه 👮</h3><label>رتبة العسكري (حد أقصى 5 — الأول إلزامي)</label><div id="in_roles">${roles.slice(0,5).map((r,i)=>`<select class="in_role_sel">${roleOpts(r,i===0)}</select>`).join("")}</div><button class="btn ghost" onclick="addRoleSelect('in_roles',5,'in_role_sel')">إضافة رتبة عسكري</button><label>روم إرسال بانل المخالفة</label><select id="in_ch">${channelOpts(c.channel)}</select><button class="btn gold" onclick="saveInterior()">حفظ</button></div>`;
      } else if (t === "phone") {
        const c = gcfg("phone_panel");
        host.innerHTML = `<div class="card"><h3>الجوال 📱 — /08_phone_panel</h3><label>تحديد الروم</label><select id="ph_ch">${channelOpts(c.channel)}</select><button class="btn gold" onclick="sendCmd('phone_panel',{channel:val('ph_ch')},val('ph_ch'))">حفظ</button></div>`;
      } else if (t === "announce") {
        const c = gcfg("announce_panel");
        host.innerHTML = `<div class="card"><h3>ارسل إعلانك 📣 — /17_announce_panel</h3><label>روم إرسال البانل</label><select id="an_p">${channelOpts(c.panel_channel)}</select><label>روم إرسال الإعلان</label><select id="an_s">${channelOpts(c.post_channel)}</select><button class="btn gold" onclick="sendCmd('announce_panel',{panel_channel:val('an_p'),post_channel:val('an_s')},val('an_p'))">حفظ</button></div>`;
      } else if (t === "prime") {
        host.innerHTML = `<div class="card"><h3>البرايم ✨</h3><label>صورة من المعرض فقط</label><input type="file" accept="image/*" onchange="fileToDataUrl(this,u=>{window._prImg=u;document.getElementById('pr_prev').src=u;})" /><img id="pr_prev" class="preview" /><button class="btn gold" onclick="savePrimeAvatar()">تطبيق الصورة</button></div>`;
      } else if (t === "owner_inbox") {
        const kindLabel = { rating: "تقييم 🤍", issue: "شكوى ⚠️", suggestion: "اقتراح 🗳️" };
        host.innerHTML = `<div class="card"><h3>الاقتراحات والشكاوى والتقييمات 📥</h3><table><thead><tr><th>النوع</th><th>المرسل</th><th>التقييم</th><th>النص</th></tr></thead><tbody>${(state.inbox||[]).map(x=>`<tr><td>${kindLabel[x.kind]||x.kind}</td><td>${x.sender}</td><td>${x.stars?x.stars+" ★":"-"}</td><td>${x.title} — ${x.message}</td></tr>`).join("")||`<tr><td colspan="4">لا توجد رسائل</td></tr>`}</tbody></table></div>`;
      } else if (t === "support_members") {
        const members = state.supportMembers || [];
        host.innerHTML = `<div class="card"><h3>أعضاء سيرفر الدعم الفني 👥</h3><select id="support_member_select"><option value="">— اختر عضوًا (${members.length}) —</option>${members.map(m=>`<option value="${m.id}">${m.global_name} (@${m.username})</option>`).join("")}</select></div>`;
      } else {
        const map = { rating: ["تـقـيـيـم الـبوت 🤍", "rating"], issue: ["رفع مشكله ⚠️", "issue"], suggestion: ["اقتراحاتكم 🗳️", "suggestion"] };
        const [title, kind] = map[t];
        host.innerHTML = `<div class="card"><h3>${title}</h3>${kind==="rating"?`<label>التقييم</label><select id="ib_stars"><option value="5">5 ★</option><option value="4">4 ★</option><option value="3">3 ★</option><option value="2">2 ★</option><option value="1">1 ★</option></select>`:""}<label>العنوان</label><input id="ib_t" /><label>التفاصيل</label><textarea id="ib_m" rows="3"></textarea><button class="btn gold" onclick="sendInbox('${kind}')">إرسال</button></div>`;
      }
    }

    function val(id) { return document.getElementById(id)?.value?.trim() || ""; }
    function addDept() { const box=document.getElementById("tk_depts"); const n=box.querySelectorAll("input").length; if(n>=7) return toast("الحد الأقصى 7"); const inp=document.createElement("input"); inp.className="tk_dept_in"; inp.placeholder=`قسم ${n+1}`; box.appendChild(inp); }
    function addRoleSelect(boxId,max,cls) { const box=document.getElementById(boxId); const n=box.querySelectorAll("select").length; if(n>=max) return toast(`الحد الأقصى ${max}`); const sel=document.createElement("select"); sel.className=cls; sel.innerHTML=roleOpts("",false); box.appendChild(sel); }
    function saveTicket() { sendCmd("ticket_panel",{category:val("tk_cat"),admin_role:val("tk_role"),log_channel:val("tk_log"),welcome_msg:val("tk_wel"),departments:[...document.querySelectorAll(".tk_dept_in")].map(i=>i.value.trim()).filter(Boolean).slice(0,7),extra_fields:[...document.querySelectorAll(".tk_ex_in")].map(i=>i.value.trim()).slice(0,15)},val("tk_log")||val("tk_cat")); }
    function saveBankAdmin() { const roles=[...document.querySelectorAll(".bk_role_sel")].map(s=>s.value.trim()).filter(Boolean).slice(0,5); if(!roles.length) return toast("الرتبة الأولى إلزامية"); sendCmd("bank_admin_panel",{channel:val("bk_a_ch"),admin_roles:roles},val("bk_a_ch")); }
    function saveInterior() { const roles=[...document.querySelectorAll(".in_role_sel")].map(s=>s.value.trim()).filter(Boolean).slice(0,5); if(!roles.length) return toast("رتبة العسكري الأولى إلزامية"); sendCmd("interior_panel",{channel:val("in_ch"),officer_roles:roles},val("in_ch")); }
    async function sendCmd(command,data,channel_id="") { const res=await fetch("/api/command",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"include",body:JSON.stringify({guild_id:state.guildId,command,channel_id,data})}); if(res.ok){state.configs[state.guildId]=state.configs[state.guildId]||{};state.configs[state.guildId][command]=data;toast("تم الحفظ");}else toast("تعذر الحفظ"); }
    async function savePrimeAvatar() { if(!window._prImg) return toast("اختر صورة من المعرض"); const res=await fetch("/api/prime/avatar",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"include",body:JSON.stringify({avatar_data_url:window._prImg})}); toast(res.ok?"تم التحديث":"تعذر التحديث"); }
    async function sendInbox(kind) { const res=await fetch("/api/inbox",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"include",body:JSON.stringify({kind,guild_id:state.guildId||"default",title:val("ib_t"),message:val("ib_m"),stars:Number(val("ib_stars")||0)||null})}); toast(res.ok?"تم الإرسال":"تعذر الإرسال"); }
    async function loadOwnerInbox() { const ir=await fetch("/api/owner/inbox",{credentials:"include"}); if(ir.ok) state.inbox=(await ir.json()).inbox||[]; }
    async function loadSupportMembers() { const sm=await fetch("/api/owner/support-members",{credentials:"include"}); if(sm.ok) state.supportMembers=(await sm.json()).members||[]; }

    async function init() {
      const me = await fetch("/api/me", { credentials: "include" });
      if (!me.ok) { document.getElementById("loginView").classList.remove("hidden"); return; }
      const m = await me.json();
      state.user = m.user; state.isOwner = Boolean(m.is_owner);
      document.getElementById("loginView").classList.add("hidden");
      document.getElementById("guildsView").classList.remove("hidden");
      document.getElementById("userLabel").textContent = `${m.user?.username||"مستخدم"} (${m.user?.id||""})`;
      const ov = await fetch("/api/overview", { credentials: "include" });
      if (ov.ok) { const d = await ov.json(); state.guilds = d.guilds || []; state.configs = d.configs || {}; }
      renderGuilds();
    }
    init();
  </script>
</body>
</html>
"""


@app.get("/dashboard", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(DASHBOARD_HTML)
