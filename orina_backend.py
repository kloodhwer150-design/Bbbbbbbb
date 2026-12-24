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
    "standard": {
        "edition": "standard",
        "bot_name": "ORINA BOT",
        "guilds_count": 0,
        "members_count": 0,
        "updated_at": 0.0,
        "last_poll_at": 0.0,
    },
    "premium": {
        "edition": "premium",
        "bot_name": "ORINA PRIME",
        "guilds_count": 0,
        "members_count": 0,
        "updated_at": 0.0,
        "last_poll_at": 0.0,
    },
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
    val = (os.getenv(name) or default).strip().strip('"').strip("'")
    return "".join(val.split())


def _normalize_redirect_uri(raw_uri: str) -> str:
    uri = "".join((raw_uri or "").strip().strip('"').strip("'").split())
    if not uri:
        return "https://aurina-dashboardd.onrender.com/auth/discord/callback"
    parts = urlsplit(uri)
    scheme = (parts.scheme or "https").lower()
    netloc = (parts.netloc or "").lower()
    path = parts.path or "/auth/discord/callback"
    if path != "/":
        path = path.rstrip("/")
    return urlunsplit((scheme, netloc, path, "", ""))


BOT_SYNC_SECRET = _clean_env("BOT_SYNC_SECRET")
PREMIUM_BOT_SYNC_SECRET = _clean_env("PREMIUM_BOT_SYNC_SECRET") or BOT_SYNC_SECRET
DISCORD_BOT_TOKEN = _clean_env("DISCORD_BOT_TOKEN") or _clean_env("BOT_TOKEN")
PREMIUM_BOT_TOKEN = _clean_env("PREMIUM_BOT_TOKEN") or _clean_env("DISCORD_PREMIUM_BOT_TOKEN")
SESSION_SECRET = _clean_env("SESSION_SECRET") or BOT_SYNC_SECRET or secrets.token_hex(32)
DISCORD_CLIENT_ID = _clean_env("DISCORD_CLIENT_ID") or _clean_env("CLIENT_ID")
DISCORD_CLIENT_SECRET = _clean_env("DISCORD_CLIENT_SECRET") or _clean_env("CLIENT_SECRET")
BOT_CLIENT_ID = _clean_env("BOT_CLIENT_ID") or DISCORD_CLIENT_ID or "1583202191920074794"
PREMIUM_BOT_CLIENT_ID = _clean_env("PREMIUM_BOT_CLIENT_ID") or BOT_CLIENT_ID
DISCORD_REDIRECT_URI = _normalize_redirect_uri(
    _clean_env("DISCORD_REDIRECT_URI")
    or "https://aurina-dashboardd.onrender.com/auth/discord/callback"
)
FRONTEND_REDIRECT_URL = _clean_env("FRONTEND_REDIRECT_URL") or "https://aurina-dashboardd.onrender.com/"
OWNER_NAME = (os.getenv("OWNER_NAME") or "أبو سعد").strip()
OWNER_MENU_TITLE = (os.getenv("OWNER_MENU_TITLE") or f"قائمة {OWNER_NAME} 🤖").strip()
ADMIN_USER_IDS = {
    x.strip()
    for x in (os.getenv("ADMIN_USER_IDS") or os.getenv("ADMIN_IDS") or "").split(",")
    if x.strip()
}
PRIME_USER_IDS = {
    x.strip()
    for x in (os.getenv("PRIME_USER_IDS") or "").split(",")
    if x.strip()
}


def _normalize_edition(edition: Optional[str]) -> str:
    val = (edition or "").strip().lower()
    if val in ("premium", "prime", "pro", "vip", "بريميوم", "برايم"):
        return "premium"
    return "standard"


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
        if "guilds_count" in stats and "standard" not in stats:
            BOT_STATS_STORES["standard"].update(stats)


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


async def _sync_guilds_from_discord_bot(edition: str = "standard", force: bool = False) -> None:
    ed = _normalize_edition(edition)
    token = PREMIUM_BOT_TOKEN if ed == "premium" else DISCORD_BOT_TOKEN
    if not token:
        return
    now = time.time()
    if not force and (now - _LAST_DISCORD_SYNC.get(ed, 0.0)) < 60:
        return
    _LAST_DISCORD_SYNC[ed] = now
    store = _guild_store_for(ed)
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            res = await client.get(
                "https://discord.com/api/v10/users/@me/guilds?with_counts=true",
                headers={"Authorization": f"Bot {token}"},
            )
            if res.status_code != 200:
                return
            guilds = res.json() or []
            total_members = 0
            for g in guilds:
                gid = str(g.get("id") or "").strip()
                if not gid:
                    continue
                name = str(g.get("name") or "").strip() or f"Server {gid}"
                member_count = int(g.get("approximate_member_count") or 0)
                total_members += member_count
                existing = store.get(gid, {})
                store[gid] = {
                    "guild_id": gid,
                    "edition": ed,
                    "name": name,
                    "member_count": member_count or int(existing.get("member_count") or 0),
                    "channels": existing.get("channels") or [],
                    "roles": existing.get("roles") or [],
                    "categories": existing.get("categories") or [],
                    "updated_at": now,
                }
            BOT_STATS_STORES[ed].update({
                "edition": ed,
                "bot_name": "ORINA PRIME" if ed == "premium" else "ORINA BOT",
                "guilds_count": len(guilds),
                "members_count": total_members or int(BOT_STATS_STORES[ed].get("members_count") or 0),
                "updated_at": now,
            })
            save_state()
    except Exception:
        return


async def _fetch_guild_channels_roles_from_discord(guild_id: str, edition: str = "standard") -> Dict[str, Any]:
    ed = _normalize_edition(edition)
    tokens = [
        t
        for t in (
            (PREMIUM_BOT_TOKEN, DISCORD_BOT_TOKEN)
            if ed == "premium"
            else (DISCORD_BOT_TOKEN, PREMIUM_BOT_TOKEN)
        )
        if t
    ]
    if not tokens:
        return {"channels": [], "roles": [], "categories": []}

    channels: List[Dict[str, Any]] = []
    categories: List[Dict[str, Any]] = []
    roles: List[Dict[str, Any]] = []

    try:
        async with httpx.AsyncClient(timeout=12) as client:
            for token in tokens:
                headers = {"Authorization": f"Bot {token}"}
                ch_res = await client.get(
                    f"https://discord.com/api/v10/guilds/{guild_id}/channels",
                    headers=headers,
                )
                if ch_res.status_code == 200:
                    for c in (ch_res.json() or []):
                        ctype = int(c.get("type") or 0)
                        cid = str(c.get("id") or "")
                        cname = str(c.get("name") or cid)
                        if ctype == 4:
                            categories.append({"id": cid, "name": cname})
                        elif ctype in (0, 5, 15):
                            channels.append({"id": cid, "name": cname, "type": ctype})
                    r_res = await client.get(
                        f"https://discord.com/api/v10/guilds/{guild_id}/roles",
                        headers=headers,
                    )
                    if r_res.status_code == 200:
                        for r in (r_res.json() or []):
                            if r.get("name") == "@everyone":
                                continue
                            roles.append({"id": str(r.get("id") or ""), "name": str(r.get("name") or "")})
                    break
    except Exception:
        pass

    return {"channels": channels, "roles": roles, "categories": categories}


def _sign_session(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode((b64 + pad).encode("ascii")).decode("utf-8"))
        if float(data.get("exp", 0)) < time.time():
            return None
        return data
    except Exception:
        return None


def _verify_bot_secret(request: Request, edition: str = "standard") -> None:
    ed = _normalize_edition(edition)
    candidates = (
        [s for s in (PREMIUM_BOT_SYNC_SECRET, BOT_SYNC_SECRET) if s]
        if ed == "premium"
        else [s for s in (BOT_SYNC_SECRET, PREMIUM_BOT_SYNC_SECRET) if s]
    )
    if not candidates:
        return
    hdr = (request.headers.get("X-Bot-Secret") or "").strip()
    auth = (request.headers.get("Authorization") or "").replace("Bearer", "").strip()
    token = hdr or auth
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
    if not entry or not entry.get("active"):
        return None
    if float(entry.get("expires_at", 0)) <= time.time():
        return None
    return entry


def _is_prime_user(user_id: str) -> bool:
    if _is_admin_user(user_id) or user_id in PRIME_USER_IDS:
        return True
    return _prime_entry(user_id) is not None


def _check_guild_access(session: Dict[str, Any], guild_id: str) -> None:
    uid = str(session.get("user_id") or "")
    if _is_admin_user(uid):
        return
    allowed = USER_GUILD_ACCESS.get(uid) or {}
    if allowed and str(guild_id) not in allowed:
        raise HTTPException(status_code=403, detail="مسموح فقط لمالك السيرفر أو أصحاب الرتب العالية")


@router.get("/auth/discord/check")
def auth_discord_check():
    params = urlencode({
        "client_id": DISCORD_CLIENT_ID,
        "redirect_uri": DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds",
    })
    return {
        "client_id": DISCORD_CLIENT_ID,
        "premium_bot_client_id": PREMIUM_BOT_CLIENT_ID,
        "has_client_secret": bool(DISCORD_CLIENT_SECRET),
        "has_bot_token": bool(DISCORD_BOT_TOKEN),
        "has_premium_bot_token": bool(PREMIUM_BOT_TOKEN),
        "redirect_uri": DISCORD_REDIRECT_URI,
        "authorize_url": f"https://discord.com/oauth2/authorize?{params}",
    }


@router.get("/auth/discord/invite")
def auth_discord_invite(edition: str = "standard"):
    ed = _normalize_edition(edition)
    cid = PREMIUM_BOT_CLIENT_ID if ed == "premium" else BOT_CLIENT_ID
    params = urlencode({
        "client_id": cid,
        "permissions": "8",
        "scope": "bot applications.commands",
    })
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@router.get("/auth/discord/login")
def auth_discord_login():
    if not DISCORD_CLIENT_ID:
        raise HTTPException(status_code=500, detail="DISCORD_CLIENT_ID غير مضبوط")
    state = secrets.token_urlsafe(24)
    OAUTH_STATES[state] = time.time() + 600
    params = urlencode({
        "client_id": DISCORD_CLIENT_ID,
        "redirect_uri": DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds",
        "state": state,
    })
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@router.get("/auth/discord/callback")
async def auth_discord_callback(code: Optional[str] = None, state: Optional[str] = None):
    if not code or not state:
        raise HTTPException(status_code=400, detail="بيانات OAuth ناقصة")
    exp = OAUTH_STATES.pop(state, None)
    if not exp or exp < time.time():
        raise HTTPException(status_code=400, detail="State غير صالح أو منتهي")
    if not DISCORD_CLIENT_ID or not DISCORD_CLIENT_SECRET:
        raise HTTPException(status_code=500, detail="إعدادات Discord OAuth غير مكتملة")

    async with httpx.AsyncClient(timeout=15) as client:
        token_res = await client.post(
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
        if token_res.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبادل رمز Discord")
        access_token = token_res.json().get("access_token")
        user_res = await client.get(
            "https://discord.com/api/v10/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if user_res.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل جلب بيانات المستخدم")
        user = user_res.json()

        guilds_res = await client.get(
            "https://discord.com/api/v10/users/@me/guilds",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        user_guilds = guilds_res.json() if guilds_res.status_code == 200 else []

    user_id = str(user.get("id") or "")
    username = str(user.get("global_name") or user.get("username") or "User")

    access_map: Dict[str, Dict[str, Any]] = {}
    first_guild_name = "-"
    first_member_count = 0
    for g in user_guilds or []:
        gid = str(g.get("id") or "").strip()
        if not gid or not _has_high_guild_perm(g):
            continue
        gname = str(g.get("name") or "").strip() or f"Server {gid}"
        access_map[gid] = {"id": gid, "name": gname, "owner": bool(g.get("owner"))}
        if first_guild_name == "-":
            first_guild_name = gname
            first_member_count = int(
                (PREMIUM_GUILD_META_STORE.get(gid) or GUILD_META_STORE.get(gid) or {}).get("member_count") or 0
            )
        for store in (GUILD_META_STORE, PREMIUM_GUILD_META_STORE):
            if gid in store and not store[gid].get("name"):
                store[gid]["name"] = gname

    USER_GUILD_ACCESS[user_id] = access_map
    prev = REGISTERED_USERS.get(user_id) or {}
    REGISTERED_USERS[user_id] = {
        "user_id": user_id,
        "username": username,
        "guild_name": first_guild_name if first_guild_name != "-" else (prev.get("guild_name") or "-"),
        "member_count": first_member_count or int(prev.get("member_count") or 0),
        "first_login": prev.get("first_login") or time.time(),
        "last_login": time.time(),
    }
    save_state()

    is_admin = _is_admin_user(user_id)
    cookie_val = _sign_session({
        "user_id": user_id,
        "username": username,
        "is_admin": is_admin,
        "exp": time.time() + 60 * 60 * 24 * 7,
    })
    resp = RedirectResponse(FRONTEND_REDIRECT_URL)
    resp.set_cookie(
        key="orina_session",
        value=cookie_val,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
        max_age=60 * 60 * 24 * 7,
    )
    return resp


@router.get("/auth/me")
def auth_me(request: Request):
    sess = verify_session(request.cookies.get("orina_session"))
    if not sess:
        return {"authenticated": False}
    uid = str(sess["user_id"])
    entry = _prime_entry(uid)
    is_admin = _is_admin_user(uid) or bool(sess.get("is_admin"))
    return {
        "authenticated": True,
        "user_id": uid,
        "username": sess["username"],
        "is_admin": is_admin,
        "owner_name": OWNER_NAME,
        "owner_menu_title": OWNER_MENU_TITLE,
        "prime": _is_prime_user(uid),
        "prime_plan": entry.get("plan_label") if entry else ("دائم 💎" if uid in PRIME_USER_IDS else ""),
        "prime_expires_at": entry.get("expires_iso") if entry else "",
    }


@router.post("/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie("orina_session", path="/", samesite="none", secure=True)
    return {"ok": True}


@router.get("/api/prime/status")
def prime_status(session: Dict[str, Any] = Depends(_get_session_dep)):
    uid = str(session["user_id"])
    entry = _prime_entry(uid)
    return {
        "prime": _is_prime_user(uid),
        "is_admin": _is_admin_user(uid),
        "plan_label": entry.get("plan_label") if entry else ("دائم 💎" if uid in PRIME_USER_IDS else ""),
        "expires_at": entry.get("expires_iso") if entry else "",
    }


@router.post("/api/feedback")
def submit_feedback(payload: FeedbackPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    kind = payload.kind.strip().lower()
    if kind not in ("rating", "issue", "suggestion"):
        raise HTTPException(status_code=400, detail="نوع غير صالح")
    ed = _normalize_edition(payload.edition)
    FEEDBACK_STORE.append({
        "id": f"fb_{int(time.time() * 1000)}_{secrets.token_hex(3)}",
        "edition": ed,
        "user_id": session["user_id"],
        "username": session["username"],
        "kind": kind,
        "rating": payload.rating,
        "message": payload.message.strip(),
        "created_at": time.time(),
    })
    save_state()
    return {"ok": True}


@router.get("/api/admin/feedback")
def admin_feedback(edition: Optional[str] = None, session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    items = FEEDBACK_STORE
    if edition:
        ed = _normalize_edition(edition)
        items = [x for x in items if _normalize_edition(x.get("edition")) == ed]
    return {
        "ratings": [x for x in items if x["kind"] == "rating"][::-1],
        "suggestions": [x for x in items if x["kind"] == "suggestion"][::-1],
        "issues": [x for x in items if x["kind"] == "issue"][::-1],
    }


@router.get("/api/admin/users")
def admin_users(session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")

    all_ids = set(REGISTERED_USERS.keys()) | set(PRIME_USERS.keys()) | set(PRIME_USER_IDS)
    users = []
    for uid in all_ids:
        u = REGISTERED_USERS.get(uid, {})
        p = PRIME_USERS.get(uid, {})
        active_entry = _prime_entry(uid)
        users.append({
            "user_id": uid,
            "username": u.get("username") or p.get("username") or uid,
            "guild_name": u.get("guild_name") or "-",
            "member_count": int(u.get("member_count") or 0),
            "last_login": u.get("last_login") or 0,
            "prime_active": _is_prime_user(uid),
            "plan_label": (active_entry or {}).get("plan_label") or ("دائم 💎" if uid in PRIME_USER_IDS else ""),
            "prime_expires_at": (active_entry or {}).get("expires_iso", ""),
        })
    users.sort(key=lambda x: float(x.get("last_login") or 0), reverse=True)
    return {"users": users}


@router.get("/api/admin/prime")
def admin_prime_list(session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    subscriptions = []
    for uid, entry in PRIME_USERS.items():
        if not entry.get("active"):
            continue
        u = REGISTERED_USERS.get(uid, {})
        subscriptions.append({
            "user_id": uid,
            "username": u.get("username") or uid,
            "plan_label": entry.get("plan_label") or "بريميوم",
            "expires_at": entry.get("expires_at") or 0,
            "expires_iso": entry.get("expires_iso") or "",
            "expired": float(entry.get("expires_at", 0)) <= time.time(),
        })
    for uid in PRIME_USER_IDS:
        if not any(s["user_id"] == uid for s in subscriptions):
            u = REGISTERED_USERS.get(uid, {})
            subscriptions.append({
                "user_id": uid,
                "username": u.get("username") or uid,
                "plan_label": "دائم (ENV) 💎",
                "expires_at": 0,
                "expires_iso": "دائم",
                "expired": False,
            })
    return {"subscriptions": subscriptions}


@router.post("/api/admin/prime")
def admin_prime(payload: AdminPrimePayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    uid = payload.user_id.strip()
    plan_labels = {
        "permanent": "دائم 💎",
        "month": "شهر",
        "week": "اسبوع",
        "custom": f"مخصص ({max(1, payload.days)} يوم)",
    }
    if payload.prime:
        exp_ts = time.time() + max(1, payload.days) * 86400
        PRIME_USERS[uid] = {
            "active": True,
            "plan_label": plan_labels.get(payload.plan or "month", "مخصص"),
            "expires_at": exp_ts,
            "expires_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp_ts)),
        }
    else:
        PRIME_USERS[uid] = {"active": False, "plan_label": "", "expires_at": 0, "expires_iso": ""}
    save_state()
    return {"ok": True}


@router.post("/api/bot/stats")
def bot_stats(payload: BotStatsPayload, request: Request):
    ed = _normalize_edition(payload.edition or request.query_params.get("edition"))
    _verify_bot_secret(request, edition=ed)
    BOT_STATS_STORES[ed].update({
        "edition": ed,
        "bot_name": payload.bot_name or ("ORINA PRIME" if ed == "premium" else "ORINA BOT"),
        "guilds_count": int(payload.guilds_count),
        "members_count": int(payload.members_count),
        "updated_at": time.time(),
    })
    save_state()
    return {"ok": True, "edition": ed}


@router.get("/api/bot/stats")
async def get_bot_stats(edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    if not _is_admin_user(str(session["user_id"])):
        raise HTTPException(status_code=403, detail="Admins only")
    ed = _normalize_edition(edition)
    await _sync_guilds_from_discord_bot(edition=ed)
    store = _guild_store_for(ed)
    stats = dict(BOT_STATS_STORES[ed])
    if stats.get("guilds_count", 0) == 0 and store:
        total_members = sum(int(g.get("member_count") or 0) for g in store.values())
        stats["guilds_count"] = len(store)
        stats["members_count"] = total_members
    return stats


@router.post("/api/bot/guild-data")
def bot_guild_data(payload: GuildMetaPayload, request: Request):
    ed = _normalize_edition(payload.edition or request.query_params.get("edition"))
    _verify_bot_secret(request, edition=ed)
    store = _guild_store_for(ed)
    gid = str(payload.guild_id).strip()
    existing = store.get(gid) or {}
    store[gid] = {
        "guild_id": gid,
        "edition": ed,
        "name": (payload.name or "").strip() or existing.get("name") or f"Server {gid}",
        "member_count": int(payload.member_count or existing.get("member_count") or 0),
        "channels": payload.channels[:300] or existing.get("channels") or [],
        "roles": payload.roles[:250] or existing.get("roles") or [],
        "categories": payload.categories[:100] or existing.get("categories") or [],
        "updated_at": time.time(),
    }
    save_state()
    return {"ok": True, "guild_id": gid, "edition": ed}


@router.get("/api/bot/poll")
def bot_poll(request: Request, edition: str = "standard"):
    ed = _normalize_edition(edition)
    _verify_bot_secret(request, edition=ed)
    BOT_STATS_STORES[ed]["last_poll_at"] = time.time()
    pending = [c for c in COMMAND_QUEUES[ed] if not c.get("acked")]
    return {"edition": ed, "commands": pending[:25]}


@router.post("/api/bot/ack")
def bot_ack(payload: BotAckPayload, request: Request, edition: str = "standard"):
    ed = _normalize_edition(payload.edition or edition)
    _verify_bot_secret(request, edition=ed)
    ids = set(str(x) for x in payload.ids)
    acked_count = 0
    for queue_ed in (ed, "premium", "standard"):
        for c in COMMAND_QUEUES[queue_ed]:
            if c["id"] in ids and not c.get("acked"):
                c["acked"] = True
                acked_count += 1
    save_state()
    return {"ok": True, "edition": ed, "acked": acked_count}


@router.post("/api/bot/respond")
def bot_respond(payload: BotRespondPayload, request: Request, edition: str = "standard"):
    ed = _normalize_edition(payload.edition or edition)
    _verify_bot_secret(request, edition=ed)
    cmd_id = str(payload.command_id).strip()
    resp_obj = {
        "ok": payload.ok,
        "message": payload.message,
        "edition": ed,
        "ts": time.time(),
    }
    COMMAND_RESPONSES[ed][cmd_id] = resp_obj
    other = "standard" if ed == "premium" else "premium"
    COMMAND_RESPONSES[other][cmd_id] = resp_obj
    for queue_ed in (ed, other):
        for c in COMMAND_QUEUES[queue_ed]:
            if c["id"] == cmd_id:
                c["acked"] = True
                c["last_response"] = resp_obj
    save_state()
    return {"ok": True, "edition": ed}


@router.get("/api/dashboard/command/{command_id}/status")
def get_command_status(command_id: str, edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    ed = _normalize_edition(edition)
    other = "standard" if ed == "premium" else "premium"
    resp = COMMAND_RESPONSES[ed].get(command_id) or COMMAND_RESPONSES[other].get(command_id)
    queued = next((c for c in COMMAND_QUEUES[ed] if c["id"] == command_id), None) or next(
        (c for c in COMMAND_QUEUES[other] if c["id"] == command_id), None
    )
    last_poll = float(BOT_STATS_STORES[ed].get("last_poll_at") or 0.0)
    bot_polling = (time.time() - last_poll) < 15 if last_poll else False
    return {
        "command_id": command_id,
        "edition": ed,
        "acked": bool(queued.get("acked")) if queued else bool(resp),
        "bot_polling": bot_polling,
        "last_poll_age_sec": int(time.time() - last_poll) if last_poll else -1,
        "response": resp,
    }


@router.post("/api/bot/queue/reset")
def bot_queue_reset(request: Request, edition: str = "standard"):
    ed = _normalize_edition(edition)
    _verify_bot_secret(request, edition=ed)
    for c in COMMAND_QUEUES[ed]:
        c["acked"] = False
    save_state()
    return {"ok": True, "edition": ed, "count": len(COMMAND_QUEUES[ed])}


@router.get("/api/guilds")
async def list_guilds(edition: str = "standard", session: Dict[str, Any] = Depends(_get_session_dep)):
    ed = _normalize_edition(edition)
    await _sync_guilds_from_discord_bot(edition=ed, force=True)
    store = _guild_store_for(ed)
    other_store = GUILD_META_STORE if ed == "premium" else PREMIUM_GUILD_META_STORE
    uid = str(session.get("user_id") or "")

    merged_store: Dict[str, Dict[str, Any]] = {}
    for gid, meta in other_store.items():
        merged_store[gid] = dict(meta)
    for gid, meta in store.items():
        merged_store[gid] = dict(meta)

    if _is_admin_user(uid):
        source = store if store else merged_store
        guilds = [
            {
                "id": gid,
                "name": (meta.get("name") or "").strip() or f"Server {gid}",
                "member_count": int(meta.get("member_count") or 0),
            }
            for gid, meta in source.items()
        ]
        return {
            "edition": ed,
            "guilds": guilds,
            "reason": "" if guilds else "لا توجد سيرفرات متزامنة من البوت بعد.",
        }

    allowed = USER_GUILD_ACCESS.get(uid) or {}
    guilds: List[Dict[str, Any]] = []
    for gid, info in allowed.items():
        meta = store.get(gid) or other_store.get(gid) or {}
        guilds.append({
            "id": gid,
            "name": (meta.get("name") or info.get("name") or "").strip() or f"Server {gid}",
            "member_count": int(meta.get("member_count") or 0),
        })

    if not guilds and merged_store:
        guilds = [
            {
                "id": gid,
                "name": (meta.get("name") or "").strip() or f"Server {gid}",
                "member_count": int(meta.get("member_count") or 0),
            }
            for gid, meta in merged_store.items()
        ]
        return {
            "edition": ed,
            "guilds": guilds,
            "reason": "تم عرض السيرفرات المتزامنة من البوت مباشرة.",
        }

    return {
        "edition": ed,
        "guilds": guilds,
        "reason": "" if guilds else "لا توجد سيرفرات متاحة لهذا الحساب.",
    }


@router.get("/api/guild/{guild_id}/meta")
async def get_guild_meta(
    guild_id: str,
    edition: str = "standard",
    refresh: bool = False,
    session: Dict[str, Any] = Depends(_get_session_dep),
):
    ed = _normalize_edition(edition)
    gid = str(guild_id).strip()
    _check_guild_access(session, gid)
    store = _guild_store_for(ed)
    other_store = GUILD_META_STORE if ed == "premium" else PREMIUM_GUILD_META_STORE
    meta = dict(store.get(gid) or other_store.get(gid) or {})

    has_data = bool(meta.get("channels") or meta.get("roles") or meta.get("categories"))
    if refresh or not has_data:
        fetched = await _fetch_guild_channels_roles_from_discord(gid, edition=ed)
        if fetched["channels"] or fetched["roles"] or fetched["categories"]:
            meta = {
                "guild_id": gid,
                "edition": ed,
                "name": meta.get("name") or f"Server {gid}",
                "member_count": int(meta.get("member_count") or 0),
                "channels": fetched["channels"],
                "roles": fetched["roles"],
                "categories": fetched["categories"],
                "updated_at": time.time(),
            }
            store[gid] = meta
            save_state()

    if not meta:
        return {"guild_id": gid, "edition": ed, "name": "", "member_count": 0, "channels": [], "roles": [], "categories": []}
    return meta


def _normalize_command_name(cmd: str, data: Dict[str, Any]) -> str:
    c = (cmd or "").strip().lower().lstrip("/")
    if c in ("interior_fines_panel", "interior_panel"):
        mode = (data.get("panel_mode") or "").strip()
        if mode in ("citizen_pay_objection", "payment_panel", "07_payment_panel"):
            return "07_payment_panel"
    return COMMAND_ALIASES.get(c, c)


def _validate_command_requirements(cmd: str, data: Dict[str, Any]) -> None:
    if cmd == "bot_avatar":
        if not data.get("avatar_base64"):
            raise HTTPException(status_code=400, detail="اختر صورة من الألبوم أولاً")
        return
    if cmd == "verify_panel":
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="تحديد الروم مطلوب")
        if not data.get("role_id"):
            raise HTTPException(status_code=400, detail="تحديد الرتبه مطلوب")
    elif cmd == "id_panel":
        roles = [r for r in (data.get("roles") or []) if r]
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختيار روم الهويه مطلوب")
        if not roles:
            raise HTTPException(status_code=400, detail="اختيار الرتبه التلقائيه 1 الزامي مطلوب")
    elif cmd == "welcome_panel":
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختر الروم داخل السيرفر مطلوب")
        if not data.get("role_id"):
            raise HTTPException(status_code=400, detail="الرتبه التلقائيه 1 الزام مطلوبة")
    elif cmd == "16_ticket_panel":
        menus = [str(m).strip() for m in (data.get("menus") or data.get("options") or []) if str(m).strip()]
        roles = [r for r in (data.get("admin_roles") or data.get("roles") or []) if r]
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم ارسال البانل مطلوب")
        if not menus:
            raise HTTPException(status_code=400, detail="اسم القائمه الاولى الزامي مطلوب")
        if not roles:
            raise HTTPException(status_code=400, detail="رتبه المسؤول الزامي مطلوب")
    elif cmd == "05_bank_panel":
        if not data.get("service_channel_id") and not data.get("admin_channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم البنك مطلوب")
    elif cmd == "07_payment_panel":
        if not (data.get("citizen_channel_id") or data.get("channel_id")):
            raise HTTPException(status_code=400, detail="اختر روم بانل تسديد واعتراض المخالفات")
    elif cmd == "interior_fines_panel":
        if not (data.get("fines_channel_id") or data.get("channel_id")):
            raise HTTPException(status_code=400, detail="اختر روم بانل رصد المخالفات")
    elif cmd == "08_phone_panel":
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم ارسال البانل مطلوب")
    elif cmd == "17_announce_panel":
        if not data.get("panel_channel_id") and not data.get("announce_channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم الإعلان مطلوب")


@router.post("/api/dashboard/command")
def enqueue_dashboard_command(payload: DashboardCommandPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    global _CMD_SEQ
    uid = str(session.get("user_id") or "")
    edition = _normalize_edition(payload.edition)

    if edition == "premium" and not _is_prime_user(uid):
        raise HTTPException(
            status_code=403,
            detail="انت لا تملك نسخه البريميوم للشراء توجه سيرفر الدعم الفني 🤖",
        )

    data = dict(payload.data or {})
    cmd = _normalize_command_name(payload.command, data)

    gid = str(payload.guild_id).strip()
    if cmd != "bot_avatar" or gid != "global":
        _check_guild_access(session, gid)

    if "message" in data and isinstance(data["message"], str):
        data["message"] = data["message"].replace("{serve}", "{server}")
    if payload.channel_id and not data.get("channel_id"):
        data["channel_id"] = payload.channel_id

    if cmd == "verify_panel":
        role_id = str(data.get("role_id") or (data.get("roles") or [""])[0] or "").strip()
        data["role_id"] = role_id
        data["roles"] = [role_id] if role_id else []
        data["enabled"] = bool(data.get("enabled", True))
    elif cmd == "id_panel":
        roles = [str(r).strip() for r in (data.get("roles") or []) if str(r).strip()]
        data["roles"] = roles
        data["start_number"] = int(data.get("start_number") or 1000)
    elif cmd == "16_ticket_panel":
        menus = [str(m).strip() for m in (data.get("menus") or data.get("options") or []) if str(m).strip()][:6]
        data["menus"] = menus
        data["options"] = menus
        roles = [str(r).strip() for r in (data.get("admin_roles") or data.get("roles") or []) if str(r).strip()]
        data["admin_roles"] = roles
        data["roles"] = roles
    elif cmd == "07_payment_panel":
        ch = str(data.get("citizen_channel_id") or data.get("channel_id") or "").strip()
        data["channel_id"] = ch
        data["citizen_channel_id"] = ch
        data["panel_mode"] = "payment_panel"

    _validate_command_requirements(cmd, data)

    _CMD_SEQ += 1
    cmd_id = f"cmd_{int(time.time())}_{_CMD_SEQ}"
    item = {
        "id": cmd_id,
        "edition": edition,
        "guild_id": gid,
        "command": cmd,
        "channel_id": str(data.get("channel_id") or ""),
        "data": data,
        "requested_by": uid,
        "acked": False,
        "created_at": time.time(),
    }
    queue = COMMAND_QUEUES[edition]
    queue.append(item)
    if len(queue) > 500:
        del queue[:-500]
    save_state()

    bot_label = "بوت البريميوم 💎" if edition == "premium" else "البوت العادي 🤖"
    return {"ok": True, "command_id": cmd_id, "edition": edition, "message": f"تم إرسال {cmd} إلى {bot_label}"}


app = FastAPI(title="ORINA Dashboard Backend")
app.state.verify_session = verify_session

raw_origins = (os.getenv("ALLOWED_ORIGINS") or "").strip()
origins = [o.strip() for o in raw_origins.split(",") if o.strip()] or [
    "https://kloodhwer150-design.github.io",
    "https://aurina-dashboardd.onrender.com",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    now = time.time()
    return {
        "ok": True,
        "owner_name": OWNER_NAME,
        "persistence_file": str(STATE_FILE),
        "has_premium_bot_token": bool(PREMIUM_BOT_TOKEN),
        "has_premium_sync_secret": bool(PREMIUM_BOT_SYNC_SECRET),
        "standard_bot_polling": (now - float(BOT_STATS_STORES["standard"].get("last_poll_at") or 0.0)) < 15,
        "premium_bot_polling": (now - float(BOT_STATS_STORES["premium"].get("last_poll_at") or 0.0)) < 15,
        "queued_standard": sum(1 for c in COMMAND_QUEUES["standard"] if not c.get("acked")),
        "queued_premium": sum(1 for c in COMMAND_QUEUES["premium"] if not c.get("acked")),
    }


@app.get("/", response_class=HTMLResponse)
@app.head("/")
def root_dashboard():
    html_path = Path("index.html")
    headers = {"Cache-Control": "no-cache, no-store, must-revalidate"}
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"), headers=headers)
    return HTMLResponse(content="<h1>ORINA BOT Dashboard</h1>", status_code=200, headers=headers)


app.include_router(router)
