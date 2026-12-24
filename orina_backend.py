import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field

router = APIRouter()

GUILD_META_STORE: Dict[str, Dict[str, Any]] = {}
REGISTERED_USERS: Dict[str, Dict[str, Any]] = {}
USER_GUILD_ACCESS: Dict[str, Dict[str, Dict[str, Any]]] = {}
COMMAND_QUEUE: List[Dict[str, Any]] = []
COMMAND_RESPONSES: Dict[str, Dict[str, Any]] = {}
FEEDBACK_STORE: List[Dict[str, Any]] = []
PRIME_USERS: Dict[str, Dict[str, Any]] = {}
OAUTH_STATES: Dict[str, float] = {}
BOT_STATS_STORE: Dict[str, Any] = {
    "bot_name": "ORINA BOT",
    "guilds_count": 0,
    "members_count": 0,
    "updated_at": 0.0,
}
_CMD_SEQ = 0
_LAST_DISCORD_SYNC = 0.0

HIGH_PERM_MASK = (1 << 3) | (1 << 5) | (1 << 4) | (1 << 28) | (1 << 2) | (1 << 1)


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
SESSION_SECRET = _clean_env("SESSION_SECRET") or BOT_SYNC_SECRET or "change-me-in-prod"
DISCORD_CLIENT_ID = _clean_env("DISCORD_CLIENT_ID") or _clean_env("CLIENT_ID")
DISCORD_CLIENT_SECRET = _clean_env("DISCORD_CLIENT_SECRET") or _clean_env("CLIENT_SECRET")
BOT_CLIENT_ID = _clean_env("BOT_CLIENT_ID") or DISCORD_CLIENT_ID or "1583202191920074794"
PREMIUM_BOT_CLIENT_ID = _clean_env("PREMIUM_BOT_CLIENT_ID") or BOT_CLIENT_ID
DISCORD_REDIRECT_URI = _normalize_redirect_uri(
    _clean_env("DISCORD_REDIRECT_URI")
    or "https://aurina-dashboardd.onrender.com/auth/discord/callback"
)
FRONTEND_REDIRECT_URL = _clean_env("FRONTEND_REDIRECT_URL") or "https://aurina-dashboardd.onrender.com/"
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


def _has_high_guild_perm(guild_obj: Dict[str, Any]) -> bool:
    if bool(guild_obj.get("owner")):
        return True
    try:
        perms = int(guild_obj.get("permissions") or 0)
    except Exception:
        perms = 0
    return bool(perms & HIGH_PERM_MASK)


async def _sync_guilds_from_discord_bot(force: bool = False) -> None:
    global _LAST_DISCORD_SYNC
    if not DISCORD_BOT_TOKEN:
        return
    now = time.time()
    if not force and (now - _LAST_DISCORD_SYNC) < 120:
        return
    _LAST_DISCORD_SYNC = now
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            res = await client.get(
                "https://discord.com/api/v10/users/@me/guilds?with_counts=true",
                headers={"Authorization": f"Bot {DISCORD_BOT_TOKEN}"},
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
                existing = GUILD_META_STORE.get(gid, {})
                GUILD_META_STORE[gid] = {
                    "guild_id": gid,
                    "name": name,
                    "member_count": member_count or int(existing.get("member_count") or 0),
                    "channels": existing.get("channels") or [],
                    "roles": existing.get("roles") or [],
                    "categories": existing.get("categories") or [],
                    "updated_at": now,
                }
            BOT_STATS_STORE.update({
                "guilds_count": len(guilds),
                "members_count": total_members or int(BOT_STATS_STORE.get("members_count") or 0),
                "updated_at": now,
            })
    except Exception:
        return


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
    expected = PREMIUM_BOT_SYNC_SECRET if edition == "premium" else BOT_SYNC_SECRET
    if not expected:
        return
    hdr = (request.headers.get("X-Bot-Secret") or "").strip()
    auth = (request.headers.get("Authorization") or "").replace("Bearer", "").strip()
    if hdr != expected and auth != expected:
        raise HTTPException(status_code=401, detail="Invalid bot sync secret")


class GuildMetaPayload(BaseModel):
    guild_id: str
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


class BotRespondPayload(BaseModel):
    command_id: str
    guild_id: Optional[str] = ""
    command: Optional[str] = ""
    ok: bool = True
    message: str = ""


class BotStatsPayload(BaseModel):
    bot_name: Optional[str] = ""
    guilds_count: int = 0
    members_count: int = 0


class FeedbackPayload(BaseModel):
    kind: str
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


def _is_prime_user(user_id: str) -> bool:
    if user_id in ADMIN_USER_IDS or user_id in PRIME_USER_IDS:
        return True
    entry = PRIME_USERS.get(user_id)
    if not entry or not entry.get("active"):
        return False
    return float(entry.get("expires_at", 0)) > time.time()


def _check_guild_access(session: Dict[str, Any], guild_id: str) -> None:
    uid = str(session.get("user_id") or "")
    if uid in ADMIN_USER_IDS:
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
        "redirect_uri": DISCORD_REDIRECT_URI,
        "authorize_url": f"https://discord.com/oauth2/authorize?{params}",
    }


@router.get("/auth/discord/invite")
def auth_discord_invite(edition: str = "standard"):
    cid = PREMIUM_BOT_CLIENT_ID if edition == "premium" else BOT_CLIENT_ID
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
            "https://discord.com/api/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if user_res.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل جلب بيانات المستخدم")
        user = user_res.json()

        guilds_res = await client.get(
            "https://discord.com/api/users/@me/guilds",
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
            first_member_count = int((GUILD_META_STORE.get(gid) or {}).get("member_count") or 0)
        if gid in GUILD_META_STORE and not GUILD_META_STORE[gid].get("name"):
            GUILD_META_STORE[gid]["name"] = gname

    USER_GUILD_ACCESS[user_id] = access_map
    REGISTERED_USERS[user_id] = {
        "user_id": user_id,
        "username": username,
        "guild_name": first_guild_name,
        "member_count": first_member_count,
        "last_login": time.time(),
    }
    cookie_val = _sign_session({
        "user_id": user_id,
        "username": username,
        "is_admin": user_id in ADMIN_USER_IDS,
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
    return {
        "authenticated": True,
        "user_id": uid,
        "username": sess["username"],
        "is_admin": bool(sess.get("is_admin")),
        "prime": _is_prime_user(uid),
    }


@router.post("/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie("orina_session", path="/", samesite="none", secure=True)
    return {"ok": True}


@router.get("/api/prime/status")
def prime_status(session: Dict[str, Any] = Depends(_get_session_dep)):
    uid = str(session["user_id"])
    return {"prime": _is_prime_user(uid), "is_admin": uid in ADMIN_USER_IDS}


@router.post("/api/feedback")
def submit_feedback(payload: FeedbackPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    kind = payload.kind.strip().lower()
    if kind not in ("rating", "issue", "suggestion"):
        raise HTTPException(status_code=400, detail="نوع غير صالح")
    FEEDBACK_STORE.append({
        "user_id": session["user_id"],
        "username": session["username"],
        "kind": kind,
        "rating": payload.rating,
        "message": payload.message.strip(),
        "created_at": time.time(),
    })
    return {"ok": True}


@router.get("/api/admin/feedback")
def admin_feedback(session: Dict[str, Any] = Depends(_get_session_dep)):
    if str(session["user_id"]) not in ADMIN_USER_IDS:
        raise HTTPException(status_code=403, detail="Admins only")
    return {
        "ratings": [x for x in FEEDBACK_STORE if x["kind"] == "rating"][::-1],
        "suggestions": [x for x in FEEDBACK_STORE if x["kind"] == "suggestion"][::-1],
        "issues": [x for x in FEEDBACK_STORE if x["kind"] == "issue"][::-1],
    }


@router.get("/api/admin/users")
def admin_users(session: Dict[str, Any] = Depends(_get_session_dep)):
    if str(session["user_id"]) not in ADMIN_USER_IDS:
        raise HTTPException(status_code=403, detail="Admins only")

    first_guild = next(iter(GUILD_META_STORE.values()), {})
    default_guild_name = first_guild.get("name") or "-"
    default_member_count = first_guild.get("member_count") or 0

    all_ids = set(REGISTERED_USERS.keys()) | set(PRIME_USERS.keys())
    users = []
    for uid in all_ids:
        u = REGISTERED_USERS.get(uid, {})
        p = PRIME_USERS.get(uid, {})
        users.append({
            "user_id": uid,
            "username": u.get("username") or p.get("username") or uid,
            "guild_name": u.get("guild_name") or default_guild_name,
            "member_count": u.get("member_count") or default_member_count,
            "prime_active": _is_prime_user(uid),
            "plan_label": p.get("plan_label") or ("دائم 💎" if uid in PRIME_USER_IDS else ""),
            "prime_expires_at": p.get("expires_iso", ""),
        })
    return {"users": users}


@router.post("/api/admin/prime")
def admin_prime(payload: AdminPrimePayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    if str(session["user_id"]) not in ADMIN_USER_IDS:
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
    return {"ok": True}


@router.post("/api/bot/stats")
def bot_stats(payload: BotStatsPayload, request: Request):
    _verify_bot_secret(request)
    BOT_STATS_STORE.update({
        "bot_name": payload.bot_name or "ORINA BOT",
        "guilds_count": int(payload.guilds_count),
        "members_count": int(payload.members_count),
        "updated_at": time.time(),
    })
    return {"ok": True}


@router.get("/api/bot/stats")
async def get_bot_stats():
    await _sync_guilds_from_discord_bot()
    if BOT_STATS_STORE.get("guilds_count", 0) == 0 and GUILD_META_STORE:
        total_members = sum(int(g.get("member_count") or 0) for g in GUILD_META_STORE.values())
        return {
            **BOT_STATS_STORE,
            "guilds_count": len(GUILD_META_STORE),
            "members_count": total_members,
        }
    return BOT_STATS_STORE


@router.post("/api/bot/guild-data")
def bot_guild_data(payload: GuildMetaPayload, request: Request):
    _verify_bot_secret(request)
    gid = str(payload.guild_id).strip()
    existing = GUILD_META_STORE.get(gid) or {}
    GUILD_META_STORE[gid] = {
        "guild_id": gid,
        "name": (payload.name or "").strip() or existing.get("name") or f"Server {gid}",
        "member_count": int(payload.member_count or existing.get("member_count") or 0),
        "channels": payload.channels[:300] or existing.get("channels") or [],
        "roles": payload.roles[:250] or existing.get("roles") or [],
        "categories": payload.categories[:100] or existing.get("categories") or [],
        "updated_at": time.time(),
    }
    return {"ok": True, "guild_id": gid}


@router.get("/api/bot/poll")
def bot_poll(request: Request, edition: str = "standard"):
    _verify_bot_secret(request, edition=edition)
    ed = "premium" if edition == "premium" else "standard"
    pending = [c for c in COMMAND_QUEUE if not c.get("acked") and c.get("edition", "standard") == ed]
    return {"commands": pending[:25]}


@router.post("/api/bot/ack")
def bot_ack(payload: BotAckPayload, request: Request, edition: str = "standard"):
    _verify_bot_secret(request, edition=edition)
    ids = set(str(x) for x in payload.ids)
    for c in COMMAND_QUEUE:
        if c["id"] in ids:
            c["acked"] = True
    return {"ok": True, "acked": len(ids)}


@router.post("/api/bot/respond")
def bot_respond(payload: BotRespondPayload, request: Request, edition: str = "standard"):
    _verify_bot_secret(request, edition=edition)
    COMMAND_RESPONSES[str(payload.command_id)] = {
        "ok": payload.ok,
        "message": payload.message,
        "ts": time.time(),
    }
    return {"ok": True}


@router.post("/api/bot/queue/reset")
def bot_queue_reset(request: Request, edition: str = "standard"):
    _verify_bot_secret(request, edition=edition)
    for c in COMMAND_QUEUE:
        c["acked"] = False
    return {"ok": True, "count": len(COMMAND_QUEUE)}


@router.get("/api/guilds")
async def list_guilds(session: Dict[str, Any] = Depends(_get_session_dep)):
    await _sync_guilds_from_discord_bot()
    uid = str(session.get("user_id") or "")
    if uid in ADMIN_USER_IDS:
        guilds = [
            {
                "id": gid,
                "name": (meta.get("name") or "").strip() or f"Server {gid}",
                "member_count": int(meta.get("member_count") or 0),
            }
            for gid, meta in GUILD_META_STORE.items()
        ]
        return {"guilds": guilds, "reason": ""}

    allowed = USER_GUILD_ACCESS.get(uid) or {}
    if not allowed and GUILD_META_STORE:
        return {
            "guilds": [],
            "reason": "لا تملك ملكية أو رتبة عالية في أي سيرفر مرتبط بالبوت.",
        }

    guilds = []
    for gid, info in allowed.items():
        meta = GUILD_META_STORE.get(gid) or {}
        guilds.append({
            "id": gid,
            "name": (meta.get("name") or info.get("name") or "").strip() or f"Server {gid}",
            "member_count": int(meta.get("member_count") or 0),
        })
    return {"guilds": guilds, "reason": ""}


@router.get("/api/guild/{guild_id}/meta")
def get_guild_meta(guild_id: str, session: Dict[str, Any] = Depends(_get_session_dep)):
    gid = str(guild_id).strip()
    _check_guild_access(session, gid)
    meta = GUILD_META_STORE.get(gid)
    if not meta:
        return {"guild_id": gid, "name": "", "member_count": 0, "channels": [], "roles": [], "categories": []}
    return meta


def _normalize_command_name(cmd: str, data: Dict[str, Any]) -> str:
    c = (cmd or "").strip().lstrip("/")
    if c in ("interior_fines_panel", "interior_panel"):
        mode = (data.get("panel_mode") or "").strip()
        if mode in ("citizen_pay_objection", "payment_panel", "07_payment_panel"):
            return "07_payment_panel"
    if c in ("payment_panel", "payment_panel_07"):
        return "07_payment_panel"
    if c in ("ticket_panel", "ticket_panel_16"):
        return "16_ticket_panel"
    if c == "verify":
        return "verify_panel"
    return c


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
    elif cmd in ("id_panel", "identity"):
        roles = [r for r in (data.get("roles") or []) if r]
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختيار روم الهويه مطلوب")
        if not roles:
            raise HTTPException(status_code=400, detail="اختيار الرتبه التلقائيه 1 الزامي مطلوب")
    elif cmd in ("welcome_panel", "welcome"):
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
    elif cmd in ("05_bank_panel", "bank_panel"):
        if not data.get("service_channel_id") and not data.get("admin_channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم البنك مطلوب")
    elif cmd == "07_payment_panel":
        if not (data.get("citizen_channel_id") or data.get("channel_id")):
            raise HTTPException(status_code=400, detail="اختر روم بانل تسديد واعتراض المخالفات")
    elif cmd in ("interior_fines_panel", "interior_panel"):
        if not (data.get("fines_channel_id") or data.get("channel_id")):
            raise HTTPException(status_code=400, detail="اختر روم بانل رصد المخالفات")
    elif cmd in ("08_phone_panel", "phone_panel"):
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم ارسال البانل مطلوب")
    elif cmd in ("17_announce_panel", "announce_panel"):
        if not data.get("panel_channel_id") and not data.get("announce_channel_id"):
            raise HTTPException(status_code=400, detail="اختر روم الإعلان مطلوب")


@router.post("/api/dashboard/command")
def enqueue_dashboard_command(payload: DashboardCommandPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    global _CMD_SEQ
    uid = str(session.get("user_id") or "")
    edition = "premium" if (payload.edition or "standard").strip().lower() == "premium" else "standard"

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

    if cmd == "16_ticket_panel":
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
    COMMAND_QUEUE.append(item)
    if len(COMMAND_QUEUE) > 500:
        del COMMAND_QUEUE[:-500]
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
    return {
        "ok": True,
        "queued_standard": sum(1 for c in COMMAND_QUEUE if not c.get("acked") and c.get("edition", "standard") == "standard"),
        "queued_premium": sum(1 for c in COMMAND_QUEUE if not c.get("acked") and c.get("edition") == "premium"),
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
