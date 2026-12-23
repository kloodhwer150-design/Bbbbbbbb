import os
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

router = APIRouter()

GUILD_META_STORE: Dict[str, Dict[str, Any]] = {}
COMMAND_QUEUE: List[Dict[str, Any]] = []
COMMAND_RESPONSES: Dict[str, Dict[str, Any]] = {}
_CMD_SEQ = 0

BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()


def _verify_bot_secret(request: Request) -> None:
    if not BOT_SYNC_SECRET:
        return
    hdr = (request.headers.get("X-Bot-Secret") or "").strip()
    auth = (request.headers.get("Authorization") or "").replace("Bearer", "").strip()
    if hdr != BOT_SYNC_SECRET and auth != BOT_SYNC_SECRET:
        raise HTTPException(status_code=401, detail="Invalid bot sync secret")


class GuildMetaPayload(BaseModel):
    guild_id: str
    name: Optional[str] = ""
    channels: List[Dict[str, Any]] = Field(default_factory=list)
    roles: List[Dict[str, Any]] = Field(default_factory=list)


class DashboardCommandPayload(BaseModel):
    guild_id: str
    command: str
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


def _get_session_dep(request: Request) -> Dict[str, Any]:
    verify_fn = getattr(request.app.state, "verify_session", None)
    if callable(verify_fn):
        sess = verify_fn(request.cookies.get("orina_session"))
        if sess:
            return sess
    raise HTTPException(status_code=401, detail="سجّل دخولك بحساب Discord أولاً")


@router.post("/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie("orina_session", path="/")
    return {"ok": True}


@router.post("/api/bot/guild-data")
def bot_guild_data(payload: GuildMetaPayload, request: Request):
    _verify_bot_secret(request)
    gid = str(payload.guild_id).strip()
    GUILD_META_STORE[gid] = {
        "guild_id": gid,
        "name": payload.name or GUILD_META_STORE.get(gid, {}).get("name") or f"Server {gid}",
        "channels": payload.channels[:300],
        "roles": payload.roles[:250],
        "updated_at": time.time(),
    }
    return {"ok": True, "guild_id": gid}


@router.get("/api/bot/poll")
def bot_poll(request: Request):
    _verify_bot_secret(request)
    pending = [c for c in COMMAND_QUEUE if not c.get("acked")]
    return {"commands": pending[:25]}


@router.post("/api/bot/ack")
def bot_ack(payload: BotAckPayload, request: Request):
    _verify_bot_secret(request)
    ids = set(str(x) for x in payload.ids)
    for c in COMMAND_QUEUE:
        if c["id"] in ids:
            c["acked"] = True
    return {"ok": True, "acked": len(ids)}


@router.post("/api/bot/respond")
def bot_respond(payload: BotRespondPayload, request: Request):
    _verify_bot_secret(request)
    COMMAND_RESPONSES[str(payload.command_id)] = {
        "ok": payload.ok,
        "message": payload.message,
        "ts": time.time(),
    }
    return {"ok": True}


@router.get("/api/guilds")
def list_guilds(session: Dict[str, Any] = Depends(_get_session_dep)):
    guilds = [
        {"id": gid, "name": meta.get("name") or f"Server {gid}"}
        for gid, meta in GUILD_META_STORE.items()
    ]
    return {"guilds": guilds}


@router.get("/api/guild/{guild_id}/meta")
def get_guild_meta(guild_id: str, session: Dict[str, Any] = Depends(_get_session_dep)):
    meta = GUILD_META_STORE.get(str(guild_id).strip())
    if not meta:
        return {"guild_id": guild_id, "channels": [], "roles": []}
    return meta


def _validate_command_requirements(cmd: str, data: Dict[str, Any]) -> None:
    roles = [r for r in (data.get("roles") or data.get("admin_roles") or data.get("officer_roles") or []) if r]
    if cmd in ("id_panel", "identity"):
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="روم الهوية مطلوب")
        if not roles:
            raise HTTPException(status_code=400, detail="الرتبه التلقائيه 1 [ الزامي ] مطلوبة")
    elif cmd in ("welcome_panel", "welcome"):
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختار روم ارسال البانل مطلوب")
        if not (data.get("role_id") or roles):
            raise HTTPException(status_code=400, detail="الرتبه التلقائيه 1 الزامي مطلوبة")
    elif cmd in (
        "16_ticket_panel", "ticket_panel",
        "05_bank_panel", "bank_panel",
        "06_bank_admin_panel", "bank_admin_panel",
        "interior_fines_panel", "interior_panel",
        "08_phone_panel", "phone_panel",
        "17_announce_panel", "announce_panel",
    ):
        if not data.get("channel_id"):
            raise HTTPException(status_code=400, detail="اختار روم ارسال البانل مطلوب")
        if not roles:
            raise HTTPException(status_code=400, detail="رتبه المسؤول الزامي مطلوبة")


@router.post("/api/dashboard/command")
def enqueue_dashboard_command(payload: DashboardCommandPayload, session: Dict[str, Any] = Depends(_get_session_dep)):
    global _CMD_SEQ
    cmd = payload.command.strip()
    data = dict(payload.data or {})
    if payload.channel_id and not data.get("channel_id"):
        data["channel_id"] = payload.channel_id
    _validate_command_requirements(cmd, data)

    _CMD_SEQ += 1
    cmd_id = f"cmd_{int(time.time())}_{_CMD_SEQ}"
    item = {
        "id": cmd_id,
        "guild_id": str(payload.guild_id).strip(),
        "command": cmd,
        "channel_id": str(data.get("channel_id") or ""),
        "data": data,
        "requested_by": str(session.get("user_id") or ""),
        "acked": False,
        "created_at": time.time(),
    }
    COMMAND_QUEUE.append(item)
    if len(COMMAND_QUEUE) > 500:
        del COMMAND_QUEUE[:-500]
    return {"ok": True, "command_id": cmd_id, "message": f"تم إرسال {cmd} إلى البوت"}


app = FastAPI(title="ORINA Dashboard Backend")

raw_origins = (os.getenv("ALLOWED_ORIGINS") or "").strip()
origins = [o.strip() for o in raw_origins.split(",") if o.strip()] or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True}


app.include_router(router)
