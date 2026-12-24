import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field

router = APIRouter()

DATA_DIR = Path(os.getenv("ORINA_DATA_DIR") or "orina_data")
STATE_FILE = DATA_DIR / "state.json"
_STATE_LOCK = threading.Lock()

GUILD_META_STORE: Dict[str, Dict[str, Any]] = {}
PREMIUM_GUILD_META_STORE: Dict[str, Dict[str, Any]] = {}
REGISTERED_USERS: Dict[str, Dict[str, Any]] = {}
USER_GUILD_ACCESS: Dict[str, Dict[str, Dict[str, Any]]] = {}

COMMAND_QUEUES: Dict[str, List[Dict[str, Any]]] = {"standard": [], "premium": []}
COMMAND_RESPONSES: Dict[str, Dict[str, Dict[str, Any]]] = {"standard": {}, "premium": {}}

FEEDBACK_STORE: List[Dict[str, Any]] = []
PRIME_USERS: Dict[str, Dict[str, Any]] = {}
OAUTH_STATES: Dict[str, float] = {}

BOT_STATS_STORES: Dict[str, Dict[str, Any]] = {
    "standard": {"edition": "standard", "bot_name": "ORINA BOT", "guilds_count": 0, "members_count": 0, "updated_at": 0.0, "last_poll_at": 0.0},
    "premium": {"edition": "premium", "bot_name": "ORINA PRIME", "guilds_count": 0, "members_count": 0, "updated_at": 0.0, "last_poll_at": 0.0},
}

_CMD_SEQ = 0
_LAST_DISCORD_SYNC: Dict[str, float] = {"standard": 0.0, "premium": 0.0}

HIGH_PERM_MASK = (1 << 3) | (1 << 5) | (1 << 4) | (1 << 28) | (1 << 2) | (1 << 1)

COMMAND_ALIASES: Dict[str, str] = {
    "verify": "verify_panel",
    "verify_panel": "verify_panel",
    "verify_setup": "verify_panel",
    "01_set_verify": "verify_panel",
    "id_panel": "id_panel",
    "identity": "id_panel",
    "02_identity": "id_panel",
    "welcome_panel": "welcome_panel",
    "welcome": "welcome_panel",
    "03_set_welcome": "welcome_panel",
    "16_ticket_panel": "16_ticket_panel",
    "ticket_panel": "16_ticket_panel",
    "ticket_panel_16": "16_ticket_panel",
    "05_ticket_panel": "16_ticket_panel",
    "05_bank_panel": "05_bank_panel",
    "bank_panel": "05_bank_panel",
    "06_bank_panel": "05_bank_panel",
    "07_payment_panel": "07_payment_panel",
    "payment_panel": "07_payment_panel",
    "payment_panel_07": "07_payment_panel",
    "09_payment_panel": "07_payment_panel",
    "interior_fines_panel": "interior_fines_panel",
    "interior_panel": "interior_fines_panel",
    "08_violation": "interior_fines_panel",
    "08_phone_panel": "08_phone_panel",
    "phone_panel": "08_phone_panel",
    "10_phone_panel": "08_phone_panel",
    "17_announce_panel": "17_announce_panel",
    "announce_panel": "17_announce_panel",
    "15_announce_panel": "17_announce_panel",
    "bot_avatar": "bot_avatar",
    "prime_bot_avatar": "bot_avatar",
    "00_set_avatar": "bot_avatar",
}


def _clean_env(name: str, default: str = "") -> str:
    return "".join((os.getenv(name) or default).strip().strip('"').strip("'").split())


def _normalize_redirect_uri(raw_uri: str, fallback_origin: str = "") -> str:
    uri = "".join((raw_uri or "").strip().strip('"').strip("'").split())
    if not uri:
        base = fallback_origin.rstrip("/") or "http://localhost:8000"
        return f"{base}/auth/discord/callback"
    parts = urlsplit(uri)
    scheme = (parts.scheme or "https").lower()
    netloc = (parts.netloc or "").lower()
    path = parts.path if parts.path == "/" else parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path or "/auth/discord/callback", "", ""))


BOT_SYNC_SECRET = _clean_env("BOT_SYNC_SECRET")
PREMIUM_BOT_SYNC_SECRET = _clean_env("PREMIUM_BOT_SYNC_SECRET") or BOT_SYNC_SECRET
DISCORD_BOT_TOKEN = _clean_env("DISCORD_BOT_TOKEN") or _clean_env("BOT_TOKEN")
PREMIUM_BOT_TOKEN = _clean_env("PREMIUM_BOT_TOKEN") or _clean_env("DISCORD_PREMIUM_BOT_TOKEN")
SESSION_SECRET = _clean_env("SESSION_SECRET") or BOT_SYNC_SECRET or secrets.token_hex(32)
DISCORD_CLIENT_ID = _clean_env("DISCORD_CLIENT_ID") or _clean_env("CLIENT_ID")
DISCORD_CLIENT_SECRET = _clean_env("DISCORD_CLIENT_SECRET") or _clean_env("CLIENT_SECRET")
BOT_CLIENT_ID = _clean_env("BOT_CLIENT_ID") or DISCORD_CLIENT_ID or "1583202191920074794"
PREMIUM_BOT_CLIENT_ID = _clean_env("PREMIUM_BOT_CLIENT_ID") or BOT_CLIENT_ID
OWNER_NAME = (os.getenv("OWNER_NAME") or "أبو سعد").strip()
OWNER_MENU_TITLE = (os.getenv("OWNER_MENU_TITLE") or f"قائمة {OWNER_NAME} 🤖").strip()
ADMIN_USER_IDS = {x.strip() for x in (os.getenv("ADMIN_USER_IDS") or os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
PRIME_USER_IDS = {x.strip() for x in (os.getenv("PRIME_USER_IDS") or "").split(",") if x.strip()}


def _normalize_edition(edition: Optional[str]) -> str:
    return "premium" if (edition or "").strip().lower() in ("premium", "prime", "pro", "vip", "بريميوم", "برايم") else "standard"


def _guild_store_for(edition: str) -> Dict[str, Dict[str, Any]]:
    return PREMIUM_GUILD_META_STORE if _normalize_edition(edition) == "premium" else GUILD_META_STORE


def _save_state_locked() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "cmd_seq": _CMD_SEQ,
        "guild_meta_standard": GUILD_META_STORE,
        "guild_meta_premium": PREMIUM_GUILD_META_STORE,
        "registered_users": REGISTERED_USERS,
        "user_guild_access": USER_GUILD_ACCESS,
        "command_queues": COMMAND_QUEUES,
        "command_responses": COMMAND_RESPONSES,
        "feedback_store": FEEDBACK_STORE,
        "prime_users": PRIME_USERS,
        "bot_stats": BOT_STATS_STORES,
    }
    tmp_file = STATE_FILE.with_suffix(".tmp")
    tmp_file.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_file.replace(STATE_FILE)


def save_state() -> None:
    with _STATE_LOCK:
        _save_state_locked()


def load_state() -> None:
    global _CMD_SEQ
    with _STATE_LOCK:
        if not STATE_FILE.exists():
            return
        try:
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        _CMD_SEQ = int(raw.get("cmd_seq") or 0)
        GUILD_META_STORE.clear()
        GUILD_META_STORE.update(raw.get("guild_meta_standard") or raw.get("guild_meta") or {})
        PREMIUM_GUILD_META_STORE.clear()
        PREMIUM_GUILD_META_STORE.update(raw.get("guild_meta_premium") or {})
        REGISTERED_USERS.clear()
        REGISTERED_USERS.update(raw.get("registered_users") or {})
        USER_GUILD_ACCESS.clear()
        USER_GUILD_ACCESS.update(raw.get("user_guild_access") or {})
        queues = raw.get("command_queues") or {}
        COMMAND_QUEUES["standard"] = list(queues.get("standard") or [])
        COMMAND_QUEUES["premium"] = list(queues.get("premium") or [])
        resps = raw.get("command_responses") or {}
        COMMAND_RESPONSES["standard"] = dict(resps.get("standard") or {})
        COMMAND_RESPONSES["premium"] = dict(resps.get("premium") or {})
        FEEDBACK_STORE.clear()
        FEEDBACK_STORE.extend(raw.get("feedback_store") or [])
        PRIME_USERS.clear()
        PRIME_USERS.update(raw.get("prime_users") or {})
        stats = raw.get("bot_stats") or {}
        if "standard" in stats:
            BOT_STATS_STORES["standard"].update(stats["standard"])
        if "premium" in stats:
            BOT_STATS_STORES["premium"].update(stats["premium"])


load_state()


def _has_high_guild_perm(guild_obj: Dict[str, Any]) -> bool:
    if bool(guild_obj.get("owner")):
        return True
    try:
        perms = int(guild_obj.get("permissions") or 0)
    except Exception:
        perms = 0
    return bool(perms & HIGH_PERM_MASK)


def _is_admin_user(user_id: str) -> bool:
    return bool(user_id) and user_id in ADMIN_USER_IDS


def _sign_session(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    b64, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode((b64 + "=" * (-len(b64) % 4)).encode("ascii")).decode("utf-8"))
        return data if float(data.get("exp", 0)) >= time.time() else None
    except Exception:
        return None


def _verify_bot_secret(request: Request, edition: str = "standard") -> None:
    ed = _normalize_edition(edition)
    candidates = [s for s in ((PREMIUM_BOT_SYNC_SECRET, BOT_SYNC_SECRET) if ed == "premium" else (BOT_SYNC_SECRET, PREMIUM_BOT_SYNC_SECRET)) if s]
    if not candidates:
        return
    token = (request.headers.get("X-Bot-Secret") or request.headers.get("Authorization") or "").replace("Bearer", "").strip()
    if token not in candidates:
        raise HTTPException(status_code=401, detail="Invalid bot sync secret")


class GuildMetaPayload(BaseModel):
    guild_id: str
    edition: Optional[str] = "standard"
    name: Optional[str] = ""
    member_count: Optional[int] = 0
    channels: List[Dict[str, Any]] = Field(default_factory=list)
    roles: List[Dict[str, Any]] = Field(default_factory=list)
    categories: List[Dict[str, Any]] = Field(default_factory=list)


class DashboardCommandPayload(BaseModel):
    guild_id: str
    command: str
    edition: Optional[str] = "standard"
    channel_id: Optional[str] = ""
    data: Dict[str, Any] = Field(default_factory=dict)


class BotAckPayload(BaseModel):
    ids: List[str] = Field(default_factory=list)
    edition: Optional[str] = None


class BotRespondPayload(BaseModel):
    command_id: str
    guild_id: Optional[str] = ""
    command: Optional[str] = ""
    edition: Optional[str] = None
    ok: bool = True
    message: str = ""


class BotStatsPayload(BaseModel):
    edition: Optional[str] = "standard"
    bot_name: Optional[str] = ""
    guilds_count: int = 0
    members_count: int = 0


class FeedbackPayload(BaseModel):
    kind: str
    edition: Optional[str] = "standard"
    rating: Optional[int] = None
    message: str


class AdminPrimePayload(BaseModel):
    user_id: str
    prime: bool
    plan: Optional[str] = "month"
    days: int = 30


def _get_session_dep(request: Request) -> Dict[str, Any]:
    sess = verify_session(request.cookies.get("orina_session"))
    if not sess:
        raise HTTPException(status_code=401, detail="سجّل دخولك بحساب Discord أولاً")
    return sess


def _prime_entry(user_id: str) -> Optional[Dict[str, Any]]:
    entry = PRIME_USERS.get(user_id)
    if not entry or not entry.get("active") or float(entry.get("expires_at", 0)) <= time.time():
        return None
    return entry


def _is_prime_user(user_id: str) -> bool:
    return _is_admin_user(user_id) or user_id in PRIME_USER_IDS or _prime_entry(user_id) is not None


def _check_guild_access(session: Dict[str, Any], guild_id: str) -> None:
    uid = str(session.get("user_id") or "")
    if _is_admin_user(uid):
        return
    allowed = USER_GUILD_ACCESS.get(uid) or {}
    if allowed and str(guild_id) not in allowed:
        raise HTTPException(status_code=403, detail="مسموح فقط لمالك السيرفر أو أصحاب الرتب العالية")


@router.get("/auth/discord/login")
def auth_discord_login(request: Request):
    if not DISCORD_CLIENT_ID:
        raise HTTPException(status_code=500, detail="DISCORD_CLIENT_ID غير مضبوط")
    origin = f"{request.url.scheme}://{request.url.netloc}"
    redirect_uri = _normalize_redirect_uri(_clean_env("DISCORD_REDIRECT_URI"), origin)
    state = secrets.token_urlsafe(24)
    OAUTH_STATES[state] = time.time() + 600
    params = urlencode({"client_id": DISCORD_CLIENT_ID, "redirect_uri": redirect_uri, "response_type": "code", "scope": "identify guilds", "state": state})
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@router.get("/auth/discord/callback")
async def auth_discord_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None):
    if not code or not state or (OAUTH_STATES.pop(state, 0) < time.time()):
        raise HTTPException(status_code=400, detail="State غير صالح أو منتهي")
    origin = f"{request.url.scheme}://{request.url.netloc}"
    redirect_uri = _normalize_redirect_uri(_clean_env("DISCORD_REDIRECT_URI"), origin)
    async with httpx.AsyncClient(timeout=15) as client:
        tr = await client.post("https://discord.com/api/oauth2/token", data={
            "client_id": DISCORD_CLIENT_ID, "client_secret": DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        })
        if tr.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبادل رمز Discord")
        at = tr.json().get("access_token")
        ur = await client.get("https://discord.com/api/v10/users/@me", headers={"Authorization": f"Bearer {at}"})
        gr = await client.get("https://discord.com/api/v10/users/@me/guilds", headers={"Authorization": f"Bearer {at}"})
    user = ur.json()
    uid = str(user.get("id") or "")
    username = str(user.get("global_name") or user.get("username") or "User")
    access_map = {
        str(g["id"]): {"id": str(g["id"]), "name": str(g.get("name") or g["id"]), "owner": bool(g.get("owner"))}
        for g in (gr.json() if gr.status_code == 200 else [])
        if g.get("id") and _has_high_guild_perm(g)
    }
    USER_GUILD_ACCESS[uid] = access_map
    REGISTERED_USERS[uid] = {"user_id": uid, "username": username, "guild_name": next((v["name"] for v in access_map.values()), "-"), "last_login": time.time()}
    save_state()
    front = _clean_env("FRONTEND_REDIRECT_URL") or f"{origin}/"
    resp = RedirectResponse(front)
    resp.set_cookie("orina_session", _sign_session({"user_id": uid, "username": username, "is_admin": _is_admin_user(uid), "exp": time.time() + 604800}),
                    httponly=True, secure=True, samesite="none", path="/", max_age=604800)
    return resp


@router.get("/auth/me")
def auth_me(request: Request):
    sess = verify_session(request.cookies.get("orina_session"))
    if not sess:
        return {"authenticated": False}
    uid = str(sess["user_id"])
    entry = _prime_entry(uid)
    return {
        "authenticated": True, "user_id": uid, "username": sess["username"],
        "is_admin": _is_admin_user(uid) or bool(sess.get("is_admin")),
        "owner_name": OWNER_NAME, "owner_menu_title": OWNER_MENU_TITLE,
        "prime": _is_prime_user(uid), "prime_plan": entry.get("plan_label") if entry else ("دائم 💎" if uid in PRIME_USER_IDS else ""),
    }


@router.post("/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie("orina_session", path="/", samesite="none", secure=True)
    return {"ok": True}


@router.get("/api/prime/status")
def prime_status(session: Dict[str, Any] = Depends(_get_session_dep)):
    uid = str(session["user_id"])
    return {"prime": _is_prime_user(uid), "is_admin": _is_admin_user(uid)}


@router.post("/api/feedback")
def submit_feedback(payload: FeedbackPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    kind = payload.kind.strip().lower()
    if kind not in ("rating", "issue", "suggestion"):
        raise HTTPException(status_code=400, detail="نوع غير صالح")
    FEEDBACK_STORE.append({"id": f"fb_{int(time.time()*1000)}", "edition": _normalize_edition(payload.edition), "user_id": session["user_id"], "username": session["username"], "kind": kind, "rating": payload.rating, "message": payload.message.strip(), "created_at": time.time()})
    save_state()
    return {"ok": True}


@router.get("/api/admin/feedback")
def admin_feedback(edition: Optional[str] = None, session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    items = [x for x in FEEDBACK_STORE if not edition or _normalize_edition(x.get("edition")) == _normalize_edition(edition)]
    return {"ratings": [x for x in items if x["kind"] == "rating"][::-1], "suggestions": [x for x in items if x["kind"] == "suggestion"][::-1], "issues": [x for x in items if x["kind"] == "issue"][::-1]}


@router.get("/api/admin/users")
def admin_users(session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    users = [{"user_id": uid, "username": u.get("username") or uid, "guild_name": u.get("guild_name") or "-", "prime_active": _is_prime_user(uid), "plan_label": (_prime_entry(uid) or {}).get("plan_label", "")} for uid, u in REGISTERED_USERS.items()]
    return {"users": users}


@router.get("/api/admin/prime")
def admin_prime_list(session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    subs = [{"user_id": uid, "username": REGISTERED_USERS.get(uid, {}).get("username") or uid, "plan_label": e.get("plan_label", ""), "expires_iso": e.get("expires_iso", "")} for uid, e in PRIME_USERS.items() if e.get("active")]
    return {"subscriptions": subs}


@router.post("/api/admin/prime")
def admin_prime(payload: AdminPrimePayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    uid = payload.user_id.strip()
    if payload.prime:
        exp_ts = time.time() + max(1, payload.days) * 86400
        PRIME_USERS[uid] = {"active": True, "plan_label": payload.plan or "month", "expires_at": exp_ts, "expires_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp_ts))}
    else:
        PRIME_USERS[uid] = {"active": False, "plan_label": "", "expires_at": 0, "expires_iso": ""}
    save_state()
    return {"ok": True}


@router.post("/api/bot/stats")
def bot_stats(payload: BotStatsPayload, request: Request):
    ed = _normalize_edition(payload.edition or request.query_params.get("edition"))
    _verify_bot_secret(request, ed)
    BOT_STATS_STORES[ed].update({"guilds_count": int(payload.guilds_count), "members_count": int(payload.members_count), "updated_at": time.time()})
    save_state()
    return {"ok": True}


@router.get("/api/bot/stats")
def get_bot_stats(edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    return BOT_STATS_STORES[_normalize_edition(edition)]


@router.post("/api/bot/guild-data")
def bot_guild_data(payload: GuildMetaPayload, request: Request):
    ed = _normalize_edition(payload.edition or request.query_params.get("edition"))
    _verify_bot_secret(request, ed)
    store = _guild_store_for(ed)
    gid = str(payload.guild_id).strip()
    store[gid] = {"guild_id": gid, "edition": ed, "name": payload.name or gid, "member_count": int(payload.member_count or 0), "channels": payload.channels[:300], "roles": payload.roles[:250], "categories": payload.categories[:100], "updated_at": time.time()}
    save_state()
    return {"ok": True}


@router.get("/api/bot/poll")
def bot_poll(request: Request, edition: str = "standard"):
    ed = _normalize_edition(edition)
    _verify_bot_secret(request, ed)
    BOT_STATS_STORES[ed]["last_poll_at"] = time.time()
    return {"edition": ed, "commands": [c for c in COMMAND_QUEUES[ed] if not c.get("acked")][:25]}


@router.post("/api/bot/ack")
def bot_ack(payload: BotAckPayload, request: Request, edition: str = "standard"):
    ed = _normalize_edition(payload.edition or edition)
    _verify_bot_secret(request, ed)
    ids = set(str(x) for x in payload.ids)
    for q_ed in (ed, "premium", "standard"):
        for c in COMMAND_QUEUES[q_ed]:
            if c["id"] in ids:
                c["acked"] = True
    save_state()
    return {"ok": True}


@router.post("/api/bot/respond")
def bot_respond(payload: BotRespondPayload, request: Request, edition: str = "standard"):
    ed = _normalize_edition(payload.edition or edition)
    _verify_bot_secret(request, ed)
    resp_obj = {"ok": payload.ok, "message": payload.message, "edition": ed, "ts": time.time()}
    COMMAND_RESPONSES[ed][payload.command_id] = resp_obj
    for c in COMMAND_QUEUES[ed]:
        if c["id"] == payload.command_id:
            c["acked"] = True
    save_state()
    return {"ok": True}


@router.get("/api/dashboard/command/{command_id}/status")
def get_command_status(command_id: str, edition: str = "standard", _: Dict[str, Any] = Depends(_get_session_dep)):
    ed = _normalize_edition(edition)
    last_poll = float(BOT_STATS_STORES[ed].get("last_poll_at") or 0.0)
    return {"command_id": command_id, "edition": ed, "bot_polling": (time.time() - last_poll) < 15 if last_poll else False, "response": COMMAND_RESPONSES[ed].get(command_id)}


@router.get("/api/guilds")
def list_guilds(edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    ed = _normalize_edition(edition)
    store = _guild_store_for(ed)
    uid = str(session["user_id"])
    if _is_admin_user(uid):
        return {"edition": ed, "guilds": [{"id": gid, "name": m.get("name") or gid} for gid, m in store.items()]}
    allowed = USER_GUILD_ACCESS.get(uid) or {}
    return {"edition": ed, "guilds": [{"id": gid, "name": (store.get(gid) or info).get("name") or gid} for gid, info in allowed.items() if gid in store]}


@router.get("/api/guild/{guild_id}/meta")
def get_guild_meta(guild_id: str, edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    gid = str(guild_id).strip()
    _check_guild_access(session, gid)
    return (_guild_store_for(edition).get(gid) or {"channels": [], "roles": [], "categories": []})


@router.post("/api/dashboard/command")
def enqueue_dashboard_command(payload: DashboardCommandPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    global _CMD_SEQ
    uid = str(session["user_id"])
    ed = _normalize_edition(payload.edition)
    if ed == "premium" and not _is_prime_user(uid):
        raise HTTPException(status_code=403, detail="انت لا تملك نسخه البريميوم للشراء توجه سيرفر الدعم الفني 🤖")
    cmd = COMMAND_ALIASES.get((payload.command or "").strip().lower().lstrip("/"), payload.command)
    gid = str(payload.guild_id).strip()
    if cmd != "bot_avatar" or gid != "global":
        _check_guild_access(session, gid)
    _CMD_SEQ += 1
    cmd_id = f"cmd_{int(time.time())}_{_CMD_SEQ}"
    COMMAND_QUEUES[ed].append({"id": cmd_id, "edition": ed, "guild_id": gid, "command": cmd, "channel_id": str(payload.channel_id or ""), "data": payload.data or {}, "acked": False})
    save_state()
    return {"ok": True, "command_id": cmd_id, "edition": ed, "message": f"تم إرسال {cmd}"}


app = FastAPI(title="ORINA Dashboard Backend")
raw_origins = [o.strip() for o in (os.getenv("ALLOWED_ORIGINS") or "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=raw_origins or ["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/health")
def health():
    now = time.time()
    return {"ok": True, "standard_polling": (now - float(BOT_STATS_STORES["standard"]["last_poll_at"] or 0.0)) < 15, "premium_polling": (now - float(BOT_STATS_STORES["premium"]["last_poll_at"] or 0.0)) < 15}


@app.get("/", response_class=HTMLResponse)
def root_dashboard():
    p = Path("index.html")
    return HTMLResponse(p.read_text(encoding="utf-8") if p.exists() else "<h1>ORINA BOT Dashboard</h1>")
