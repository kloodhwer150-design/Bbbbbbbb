import asyncio
import base64
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import html
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import threading
import time
from typing import Literal, Optional
from urllib.parse import urlencode

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
import httpx
from pydantic import BaseModel, Field
import uvicorn

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "MTU4MzIwMjE5MTkyMDA3NDc5NA.GH7RRX.qxb212sbne12T9OLC5fa8_RhJxhKcI03vArNBg").strip()
SYNC_GUILD_ID = int((os.getenv("SYNC_GUILD_ID") or "0").strip() or "0")
OWNER_ID = int((os.getenv("OWNER_ID") or "0").strip() or "0")
SUPPORT_SERVER_URL = "https://discord.gg/CGPdRsUh8"
DATA_FILE = (os.getenv("DATA_FILE_PATH") or "aurina_bot_data.json").strip()
BACKUP_DIR = (os.getenv("BACKUP_DIR") or os.path.join(os.path.dirname(os.path.abspath(DATA_FILE)), "backups")).strip()
SUBS_FILE = Path((os.getenv("SUBS_FILE_PATH") or os.path.join(os.path.dirname(os.path.abspath(DATA_FILE)), "orina_subscriptions.json")).strip())
BOT_BRAND = "𝐎𝐑𝐈𝐍𝐀 𝐁𝐎𝐓"
BOT_TIER = "standard"
VERIFY_EMOJI = "✅"
SMS_COST_SR = 5
MAX_SALARY_ROLES = 100
MAX_IDENTITY_ROLES = 5
MAX_OPTIONAL_ROLES = 8
MAX_VIOLATION_ROLES = 6
MAX_BANK_ADMIN_ROLES = 4
MAX_TICKET_OPTIONS = 6
MAX_ADMIN_SUMMONS = 3
BOT_START_TIME = time.monotonic()

DASHBOARD_BACKEND_URL = (os.getenv("DASHBOARD_BACKEND_URL") or "https://aurina-dashboardd.onrender.com").strip().rstrip("/")
BOT_SYNC_SECRET = (os.getenv("BOT_SYNC_SECRET") or "").strip()

GUILD_ID = int((os.getenv("GUILD_ID") or "1583842545463599176").strip() or "1583842545463599176")
CHANNEL_MAP = {
    "rating": 1585014992695074928,
    "suggestion": 1583896276536393890,
    "issue": 1583893605834031255,
}
TITLES_MAP = {
    "rating": f"⭐ تقييم جديد — {BOT_BRAND}",
    "suggestion": f"💡 اقتراح جديد — {BOT_BRAND}",
    "issue": f"🛠️ بلاغ مشكلة — {BOT_BRAND}",
}
COLORS_MAP = {
    "rating": 0xF59E0B,
    "suggestion": 0x1D4ED8,
    "issue": 0xDC2626,
}

DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
DISCORD_REDIRECT_URI = (os.getenv("DISCORD_REDIRECT_URI") or "").strip()
SESSION_SECRET = (os.getenv("SESSION_SECRET") or "change-me-in-production").encode("utf-8")
ADMIN_IDS = {x.strip() for x in (os.getenv("ADMIN_IDS") or "").split(",") if x.strip()}
if OWNER_ID:
    ADMIN_IDS.add(str(OWNER_ID))

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.moderation = True
intents.reactions = True

DEFAULT_SECURITY = {
    "spam": False,
    "strong_spam": False,
    "antibot": False,
    "antilink": False,
    "antihack": False,
    "no_channel_delete": False,
    "no_channel_rename": False,
    "no_role_delete": False,
    "anti_webhook": False,
    "profanity_filter": False,
}

AR_MONTHS = {
    1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
    7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر",
}


def safe_int(val, default: int = 0) -> int:
    try:
        if isinstance(val, (int, float)):
            return int(val)
        cleaned = re.sub(r"[^\d-]", "", str(val or ""))
        return int(cleaned) if cleaned and cleaned != "-" else default
    except Exception:
        return default


def arabic_datetime_now() -> str:
    now = datetime.now()
    hour_12 = now.strftime("%I:%M")
    period = "ص" if now.hour < 12 else "م"
    return f"{now.day} {AR_MONTHS[now.month]} {now.year} - {hour_12} {period}"


def parse_duration_seconds(text: str) -> Optional[int]:
    raw = (text or "").strip().lower()
    m = re.fullmatch(r"(\d+)\s*([smhd])", raw)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    secs = val * mult
    if secs < 10 or secs > 30 * 86400:
        return None
    return secs


def format_remaining(seconds: int) -> str:
    if seconds <= 0:
        return "منتهي"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}ي")
    if hours:
        parts.append(f"{hours}س")
    if mins:
        parts.append(f"{mins}د")
    if secs and not days:
        parts.append(f"{secs}ث")
    return " ".join(parts) if parts else "أقل من ثانية"


def parse_ticket_option(raw_label: str, explicit_emoji: Optional[str] = None) -> tuple[str, Optional[str]]:
    label = str(raw_label or "").strip()[:80]
    emoji = str(explicit_emoji or "").strip() or None
    if not emoji and ":" in label:
        parts = label.split(":", 1)
        if len(parts[0].strip()) <= 6 and parts[1].strip():
            emoji = parts[0].strip()
            label = parts[1].strip()[:80]
    return (label or "دعم فني"), emoji


def extract_ticket_options(gdb: dict) -> list[dict]:
    raw_opts = gdb.get("ticket_options") or ["دعم فني"]
    result = []
    for item in raw_opts[:MAX_TICKET_OPTIONS]:
        if isinstance(item, dict):
            lbl = str(item.get("label") or "").strip()[:80]
            emo = str(item.get("emoji") or "").strip() or None
            if lbl:
                result.append({"label": lbl, "emoji": emo})
        else:
            lbl, emo = parse_ticket_option(str(item))
            result.append({"label": lbl, "emoji": emo})
    return result or [{"label": "دعم فني", "emoji": None}]


PROFANITY_PATTERNS = [
    r"كلب", r"حمار", r"غبي", r"تافه", r"زق", r"خرا", r"قحبه", r"شرموط",
    r"منيوك", r"خول", r"عرص", r"متناك", r"يلعن", r"كس\s*ام", r"طيز",
    r"fuck", r"shit", r"bitch", r"asshole", r"bastard", r"dick", r"idiot",
]
PROFANITY_REGEX = re.compile("|".join(PROFANITY_PATTERNS), re.IGNORECASE)
AR_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
LEET_MAP = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
URL_PATTERN = re.compile(r"(https?://\S+|discord\.gg/\S+|discord\.com/invite/\S+)", re.IGNORECASE)
ROBLOX_USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_]{3,20}$")


def contains_profanity(text: str) -> bool:
    if not text:
        return False
    norm = re.sub(r"(.)\1{2,}", r"\1", AR_DIACRITICS.sub("", text.lower()).translate(LEET_MAP))
    return bool(PROFANITY_REGEX.search(text.lower()) or PROFANITY_REGEX.search(norm))


async def verify_roblox_username(username: str) -> Optional[dict]:
    cleaned = (username or "").strip()
    if not ROBLOX_USERNAME_REGEX.match(cleaned):
        return None
    if cleaned.startswith("_") or cleaned.endswith("_") or "__" in cleaned:
        return None
    url = "https://users.roblox.com/v1/usernames/users"
    payload = {"usernames": [cleaned], "excludeBannedUsers": False}
    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                users = data.get("data") or []
                return users[0] if users else None
    except Exception:
        return None


def _ensure_data_dir() -> None:
    parent = os.path.dirname(os.path.abspath(DATA_FILE))
    if parent:
        os.makedirs(parent, exist_ok=True)


def _backup_snapshot(src_path: str) -> None:
    if not os.path.exists(src_path):
        return
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(src_path, os.path.join(BACKUP_DIR, f"aurina_bot_{stamp}.json"))
        files = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".json"))
        for old in files[:-10]:
            try:
                os.remove(os.path.join(BACKUP_DIR, old))
            except Exception:
                pass
    except Exception:
        pass


_LAST_BACKUP_TS = 0.0
_DATA_LOCK = threading.Lock()


def load_data() -> dict:
    _ensure_data_dir()
    candidates = [DATA_FILE, f"{DATA_FILE}.bak", "debro_city_data.json", "debro_city_data.json.bak"]
    if os.path.isdir(BACKUP_DIR):
        snaps = sorted(
            (os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR) if f.endswith(".json")),
            reverse=True,
        )
        candidates.extend(snaps)

    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, dict) and raw:
                    print(f"[DB] Loaded from: {os.path.abspath(path)} (guilds={len(raw)})")
                    return raw
                if isinstance(raw, dict) and path == DATA_FILE:
                    print(f"[DB] Loaded empty file from: {os.path.abspath(path)}")
                    return raw
        except Exception:
            continue
    print(f"[DB] WARNING: Starting EMPTY DB. Expected path: {os.path.abspath(DATA_FILE)}")
    return {}


def save_data(data: dict) -> None:
    global _LAST_BACKUP_TS
    with _DATA_LOCK:
        _ensure_data_dir()
        tmp = f"{DATA_FILE}.tmp"
        bak = f"{DATA_FILE}.bak"
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, DATA_FILE)
        try:
            with open(bak, "w", encoding="utf-8") as f:
                f.write(payload)
        except Exception:
            pass
        now = time.monotonic()
        if data and (now - _LAST_BACKUP_TS) >= 300:
            _LAST_BACKUP_TS = now
            _backup_snapshot(DATA_FILE)


DB: dict = load_data()


def load_subs() -> dict:
    if not SUBS_FILE.exists():
        return {}
    try:
        return json.loads(SUBS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_subs(data: dict) -> None:
    with _DATA_LOCK:
        SUBS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SUBS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_prime_active(record: dict | None) -> bool:
    if not record or not record.get("prime"):
        return False
    exp = record.get("prime_expires_at")
    if not exp:
        return True
    try:
        return datetime.fromisoformat(exp) > datetime.now(timezone.utc)
    except Exception:
        return False


def upsert_registered_user(session_data: dict) -> dict:
    subs = load_subs()
    uid = str(session_data["user_id"])
    existing = subs.get(uid, {})
    subs[uid] = {
        "user_id": uid,
        "username": session_data.get("username") or existing.get("username") or "مستخدم",
        "avatar": session_data.get("avatar") or existing.get("avatar"),
        "in_guild": bool(session_data.get("in_guild", existing.get("in_guild", False))),
        "is_admin": uid in ADMIN_IDS,
        "prime": bool(existing.get("prime", False)),
        "prime_expires_at": existing.get("prime_expires_at"),
        "last_login": datetime.now(timezone.utc).isoformat(),
    }
    save_subs(subs)
    return subs[uid]


def user_has_prime(user_id: int | str) -> bool:
    uid = str(user_id)
    if uid in ADMIN_IDS:
        return True
    return is_prime_active(load_subs().get(uid))


def get_guild_db(guild_id: int) -> dict:
    key = str(guild_id)
    gdb = DB.setdefault(key, {})
    gdb.setdefault("log_channel_id", 0)
    gdb.setdefault("bank_log_channel_id", 0)
    gdb.setdefault("loan_review_channel_id", 0)
    gdb.setdefault("sms_log_channel_id", 0)
    gdb.setdefault("violation_log_channel_id", 0)
    gdb.setdefault("payment_log_channel_id", 0)
    gdb.setdefault("violation_objection_channel_id", 0)
    gdb.setdefault("stats_channel_id", 0)
    gdb.setdefault("stats_message_id", 0)
    gdb.setdefault("identity_channel_id", 0)
    gdb.setdefault("identity_role_ids", [])
    gdb.setdefault("optional_role_ids", [])
    gdb.setdefault("id_counter", 1000)
    gdb.setdefault("claimed_identities", {})
    gdb.setdefault("identity_logs", [])
    gdb.setdefault("ticket_log_channel_id", 0)
    gdb.setdefault("ticket_category_id", 0)
    gdb.setdefault("ticket_support_role_id", 0)
    gdb.setdefault("ticket_options", [{"label": "دعم فني", "emoji": None}])
    gdb.setdefault("ticket_message", "")
    gdb.setdefault("ticket_counter", 1)
    gdb.setdefault("ticket_panel_channel_id", 0)
    gdb.setdefault("ticket_panel_message_id", 0)
    gdb.setdefault("tickets", {})
    gdb.setdefault("announce_channel_id", 0)
    gdb.setdefault("announce_count", 0)
    gdb.setdefault("issue_channel_id", 0)
    gdb.setdefault("issue_count", 0)
    gdb.setdefault("suggestion_channel_id", 0)
    gdb.setdefault("suggestion_count", 0)
    gdb.setdefault("giveaways", {})
    gdb.setdefault("user_msg_counts", {})
    gdb.setdefault("broadcast_tokens", [])
    gdb.setdefault("broadcast_title", "إعلان هام")
    gdb.setdefault("broadcast_message", "")
    gdb.setdefault("broadcast_target_role_id", 0)
    gdb.setdefault("violation_recorder_role_ids", [])
    gdb.setdefault("bank_admin_role_ids", [])
    gdb.setdefault("salaries", {})
    sec = gdb.setdefault("security", dict(DEFAULT_SECURITY))
    for k, v in DEFAULT_SECURITY.items():
        sec.setdefault(k, v)
    gdb.setdefault("bank", {})
    gdb.setdefault("phones", {})
    gdb.setdefault("auto_replies", [])
    verify = gdb.setdefault("verify", {})
    verify.setdefault("enabled", False)
    verify.setdefault("channel_id", 0)
    verify.setdefault("message_id", 0)
    verify.setdefault("role_id", 0)
    welcome = gdb.setdefault("welcome", {})
    welcome.setdefault("enabled", False)
    welcome.setdefault("channel_id", 0)
    welcome.setdefault("role_id", 0)
    welcome.setdefault("title", "أهلاً بك في {server} 🎉")
    welcome.setdefault("message", "حياك الله {user}، نتمنى لك إقامة ممتعة.\nعدد الأعضاء الآن: **{member_count}**")
    welcome.setdefault("banner_url", "")
    welcome.setdefault("dm_enabled", True)
    return gdb


def release_claimed_identities_for_user(guild_id: int, user_id: int) -> list[str]:
    gdb = get_guild_db(guild_id)
    claimed = gdb.setdefault("claimed_identities", {})
    released = []
    for k, info in list(claimed.items()):
        if isinstance(info, dict) and safe_int(info.get("user_id", 0), 0) == user_id:
            released.append(str(info.get("username") or k))
            del claimed[k]
    if released:
        save_data(DB)
    return released


def is_hidden_owner(user: discord.abc.User, guild: Optional[discord.Guild] = None) -> bool:
    if OWNER_ID and user.id == OWNER_ID:
        return True
    if bot.owner_id and user.id == bot.owner_id:
        return True
    if guild and guild.owner_id == user.id:
        return True
    return False


def is_admin(interaction: discord.Interaction) -> bool:
    if is_hidden_owner(interaction.user, interaction.guild):
        return True
    return isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.administrator


def is_security_exempt_member(member: Optional[discord.Member], guild: discord.Guild) -> bool:
    if not member:
        return False
    if is_hidden_owner(member, guild):
        return True
    perms = member.guild_permissions
    return bool(perms.administrator or perms.manage_guild or perms.manage_messages)


async def is_bot_added_by_privileged_user(guild: discord.Guild, bot_member: discord.Member) -> bool:
    me = guild.me
    if not me or not guild.owner_id:
        return False
    if not me.guild_permissions.view_audit_log:
        return False
    try:
        async for entry in guild.audit_logs(limit=6, action=discord.AuditLogAction.bot_add):
            if entry.target and entry.target.id == bot_member.id:
                inviter = entry.user
                if not inviter:
                    continue
                if inviter.id == guild.owner_id or is_hidden_owner(inviter, guild):
                    return True
                inv_member = guild.get_member(inviter.id)
                if inv_member and is_security_exempt_member(inv_member, guild):
                    return True
    except (discord.Forbidden, discord.HTTPException):
        pass
    return False


def can_manage_bank(member: discord.abc.User, guild: discord.Guild) -> bool:
    if not isinstance(member, discord.Member):
        return False
    if member.guild_permissions.administrator or is_hidden_owner(member, guild):
        return True
    allowed = {int(x) for x in get_guild_db(guild.id).get("bank_admin_role_ids", [])[:MAX_BANK_ADMIN_ROLES] if x}
    return any(r.id in allowed for r in member.roles)


def get_bank_account(guild_id: int, user_id: int) -> dict:
    gdb = get_guild_db(guild_id)
    ukey = str(user_id)
    bank = gdb["bank"]
    if ukey not in bank:
        bank[ukey] = {
            "account_no": f"SA{random.randint(100000, 999999)}",
            "balance": 5000,
            "frozen": False,
            "violations": [],
            "history": ["فتح حساب برصيد 5,000 SR"],
        }
        save_data(DB)
    acc = bank[ukey]
    acc["balance"] = safe_int(acc.get("balance", 0), 0)
    acc.setdefault("violations", [])
    acc.setdefault("history", [])
    return acc


def short_account(acc: dict) -> str:
    return f"*{str(acc.get('account_no', 'SA000000'))[-4:]}"


def get_phone_line(guild_id: int, user_id: int) -> dict:
    gdb = get_guild_db(guild_id)
    ukey = str(user_id)
    phones = gdb["phones"]
    if ukey not in phones:
        phones[ukey] = {"number": f"05{random.randint(10000000, 99999999)}", "credit": 0}
        save_data(DB)
    line = phones[ukey]
    line["credit"] = safe_int(line.get("credit", 0), 0)
    return line


def add_tx(acc: dict, text: str) -> None:
    acc["history"].append(text)
    acc["history"] = acc["history"][-10:]


async def safe_dm(user: discord.abc.User, content: str = "", embed: Optional[discord.Embed] = None) -> bool:
    try:
        await user.send(content=content or None, embed=embed)
        return True
    except (discord.Forbidden, discord.HTTPException):
        return False


async def send_bank_log(guild: discord.Guild, text: str) -> None:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("bank_log_channel_id", 0) or gdb.get("log_channel_id", 0), 0)
    ch = guild.get_channel(ch_id) if ch_id else None
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            await ch.send(text)
        except discord.HTTPException:
            pass


async def send_violation_log(guild: discord.Guild, text: str) -> None:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("violation_log_channel_id", 0) or gdb.get("log_channel_id", 0), 0)
    ch = guild.get_channel(ch_id) if ch_id else None
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            await ch.send(text)
        except discord.HTTPException:
            pass


async def send_payment_log(guild: discord.Guild, text: str) -> None:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("payment_log_channel_id", 0) or gdb.get("log_channel_id", 0), 0)
    ch = guild.get_channel(ch_id) if ch_id else None
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            await ch.send(text)
        except discord.HTTPException:
            pass


async def send_sms_log(guild: discord.Guild, sender: discord.Member, sender_num: str, target: discord.Member, text: str) -> None:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("sms_log_channel_id", 0) or gdb.get("log_channel_id", 0), 0)
    ch = guild.get_channel(ch_id) if ch_id else None
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        emb = discord.Embed(title="📩 لوق الرسائل النصية (SMS)", color=discord.Color.blurple())
        emb.add_field(name="المرسل", value=f"{sender.mention} (`{sender_num}`)", inline=True)
        emb.add_field(name="المستلم", value=target.mention, inline=True)
        emb.add_field(name="الرسالة", value=text[:900], inline=False)
        try:
            await ch.send(embed=emb)
        except discord.HTTPException:
            pass


def format_welcome_text(template: str, member: discord.Member) -> str:
    return (
        template.replace("{user}", member.mention)
        .replace("{server}", member.guild.name)
        .replace("{member_count}", str(member.guild.member_count or 0))
        .replace("{id}", str(member.id))
    )


def build_optional_roles_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    role_ids = [safe_int(r, 0) for r in (gdb.get("optional_role_ids") or [])[:MAX_OPTIONAL_ROLES] if safe_int(r, 0)]
    lines = []
    for rid in role_ids:
        role = guild.get_role(rid)
        if role:
            lines.append(f"▫️ {role.mention}")
    desc = "اختر الرتب التي تريدها من القائمة المنسدلة بالأسفل."
    if lines:
        desc += "\n\n" + "\n".join(lines)
    return discord.Embed(title="الرتب الاختيارية", description=desc, color=discord.Color.from_str("#3b82f6"))


class OptionalRolesView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=None)
        gdb = get_guild_db(guild.id)
        role_ids = [safe_int(r, 0) for r in (gdb.get("optional_role_ids") or [])[:MAX_OPTIONAL_ROLES] if safe_int(r, 0)]
        options = []
        for rid in role_ids:
            role = guild.get_role(rid)
            if role:
                options.append(discord.SelectOption(label=role.name[:100], value=str(role.id), description="اختيار الرتب"))
        if not options:
            options = [discord.SelectOption(label="لا توجد رتب محددة حالياً", value="none", description="استخدم /04_optional_roles")]
        sel = discord.ui.Select(
            placeholder="اختر الرتب التي تريدها...",
            min_values=0 if options[0].value != "none" else 1,
            max_values=min(len(options), MAX_OPTIONAL_ROLES),
            custom_id="aurina_optional_roles_v1",
            options=options,
        )
        sel.callback = self._on_select
        self.add_item(sel)

    async def _on_select(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        vals = interaction.data.get("values", [])
        if vals == ["none"]:
            await interaction.response.send_message("ℹ️ لم يتم تحديد رتب اختيارية بعد.", ephemeral=True)
            return
        gdb = get_guild_db(interaction.guild.id)
        configured = [safe_int(r, 0) for r in (gdb.get("optional_role_ids") or [])[:MAX_OPTIONAL_ROLES] if safe_int(r, 0)]
        selected_ids = {safe_int(v, 0) for v in vals if safe_int(v, 0)}
        added, removed = [], []
        for rid in configured:
            role = interaction.guild.get_role(rid)
            if not role:
                continue
            has_role = role in interaction.user.roles
            if rid in selected_ids and not has_role:
                try:
                    await interaction.user.add_roles(role, reason="الرتب الاختيارية")
                    added.append(role.mention)
                except discord.HTTPException:
                    pass
            elif rid not in selected_ids and has_role:
                try:
                    await interaction.user.remove_roles(role, reason="إزالة رتبة اختيارية")
                    removed.append(role.mention)
                except discord.HTTPException:
                    pass
        parts = []
        if added:
            parts.append("✅ تمت إضافة: " + "، ".join(added))
        if removed:
            parts.append("🗑️ تمت إزالة: " + "، ".join(removed))
        await interaction.response.send_message("\n".join(parts) or "✅ تم تحديث رتبك.", ephemeral=True)


def build_real_stats_embed(guild: Optional[discord.Guild] = None) -> discord.Embed:
    guild_count = len(bot.guilds)
    total_members = sum(g.member_count or 0 for g in bot.guilds)
    bot_name = bot.user.name if bot.user else BOT_BRAND
    now_str = datetime.now().strftime("%m/%d/%Y %I:%M %p")

    emb = discord.Embed(
        title=f"إحصائيات البوت: {bot_name}",
        description=(
            f"**عدد السيرفرات:** `{guild_count:,}`\n"
            f"**إجمالي الأعضاء:** `{total_members:,}`\n\n"
            f"يتم تحديث هذه الإحصائيات تلقائيًا كل 5 ثواني • {now_str}"
        ),
        color=discord.Color.from_str("#1e2430"),
    )
    if bot.user and bot.user.display_avatar:
        emb.set_thumbnail(url=bot.user.display_avatar.url)
    return emb


async def update_live_stats_for_guild(
    guild: discord.Guild,
    target_channel: Optional[discord.abc.Messageable] = None,
    create_if_missing: bool = False,
) -> None:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("stats_channel_id", 0), 0)
    msg_id = safe_int(gdb.get("stats_message_id", 0), 0)

    channel = target_channel
    if channel is None and ch_id:
        ch = guild.get_channel(ch_id)
        if isinstance(ch, (discord.TextChannel, discord.Thread)):
            channel = ch
        elif ch_id:
            try:
                fetched = await bot.fetch_channel(ch_id)
                if isinstance(fetched, (discord.TextChannel, discord.Thread)):
                    channel = fetched
            except discord.HTTPException:
                channel = None

    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        return

    emb = build_real_stats_embed(guild)
    msg = None
    if msg_id:
        try:
            msg = await channel.fetch_message(msg_id)
        except discord.NotFound:
            msg = None
        except discord.HTTPException:
            return

    if msg is not None:
        try:
            await msg.edit(embed=emb)
            return
        except discord.HTTPException:
            return

    if create_if_missing:
        try:
            sent = await channel.send(embed=emb)
            gdb["stats_channel_id"] = channel.id
            gdb["stats_message_id"] = sent.id
            save_data(DB)
        except discord.HTTPException:
            pass


def build_owner_guilds_summary() -> list[dict]:
    cutoff = time.time() - (7 * 86400)
    rows = []
    for g in sorted(bot.guilds, key=lambda x: x.member_count or 0, reverse=True):
        gdb = get_guild_db(g.id)
        logs = gdb.get("identity_logs") or []
        week_ids = sum(1 for item in logs if float(item.get("ts", 0) or 0) >= cutoff)
        tickets_cnt = len(gdb.get("tickets") or {})
        rows.append({
            "id": g.id,
            "name": g.name,
            "members": g.member_count or 0,
            "owner_id": g.owner_id,
            "week_ids": week_ids,
            "tickets": tickets_cnt,
            "boosts": g.premium_subscription_count or 0,
        })
    return rows


def build_owner_panel_embed(page: int = 0, per_page: int = 8) -> tuple[discord.Embed, int]:
    rows = build_owner_guilds_summary()
    total_pages = max(1, (len(rows) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))

    total_week_ids = sum(r["week_ids"] for r in rows)
    total_members = sum(r["members"] for r in rows)
    total_tickets = sum(r["tickets"] for r in rows)
    uptime_txt = format_remaining(int(time.monotonic() - BOT_START_TIME))

    start = page * per_page
    chunk = rows[start:start + per_page]
    lines = []
    for idx, r in enumerate(chunk, start=start + 1):
        lines.append(
            f"`{idx:02d}.` **{r['name']}** (`{r['id']}`)\n"
            f"┗ 👥 `{r['members']:,}` • 🪪 `{r['week_ids']}` • 🎫 `{r['tickets']}` • 👑 <@{r['owner_id']}>"
        )

    emb = discord.Embed(
        title=f"👑 لوحة معلومات المالك الفاخرة • {BOT_BRAND}",
        description=(
            f"🤖 **البوت:** {bot.user.mention if bot.user else BOT_BRAND} (`{bot.user.id if bot.user else 0}`)\n"
            f"⏱️ **مدة التشغيل:** `{uptime_txt}` • 📡 **البنق:** `{round(bot.latency * 1000)}ms`\n"
            f"🌐 **السيرفرات:** `{len(rows):,}` • 👥 **الأعضاء:** `{total_members:,}`\n"
            f"🪪 **الهويات (7 أيام):** `{total_week_ids:,}` • 🎫 **التذاكر النشطة:** `{total_tickets:,}`\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            + ("\n".join(lines) if lines else "لا توجد سيرفرات حالياً.")
        ),
        color=discord.Color.from_str("#d4af37"),
    )
    if bot.user and bot.user.display_avatar:
        emb.set_thumbnail(url=bot.user.display_avatar.url)
    emb.set_footer(text=f"صفحة {page + 1}/{total_pages} • {BOT_BRAND}")
    return emb, total_pages


class OwnerPanelView(discord.ui.View):
    def __init__(self, owner_id: int, page: int = 0):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.page = page

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_hidden_owner(interaction.user, interaction.guild) and interaction.user.id != self.owner_id:
            await interaction.response.send_message("❌ هذه اللوحة لمالك البوت فقط.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="السابق", style=discord.ButtonStyle.secondary, emoji="◀️")
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(0, self.page - 1)
        emb, _ = build_owner_panel_embed(self.page)
        await interaction.response.edit_message(embed=emb, view=self)

    @discord.ui.button(label="التالي", style=discord.ButtonStyle.secondary, emoji="▶️")
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        _, total_pages = build_owner_panel_embed(self.page)
        self.page = min(total_pages - 1, self.page + 1)
        emb, _ = build_owner_panel_embed(self.page)
        await interaction.response.edit_message(embed=emb, view=self)

    @discord.ui.button(label="تحديث", style=discord.ButtonStyle.primary, emoji="🔄")
    async def refresh_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        emb, _ = build_owner_panel_embed(self.page)
        await interaction.response.edit_message(embed=emb, view=self)

    @discord.ui.button(label="تصدير JSON", style=discord.ButtonStyle.success, emoji="📄")
    async def export_json(self, interaction: discord.Interaction, button: discord.ui.Button):
        payload = json.dumps(build_owner_guilds_summary(), ensure_ascii=False, indent=2).encode("utf-8")
        file = discord.File(io.BytesIO(payload), filename="aurina_guilds_report.json")
        await interaction.response.send_message("📄 تم تصدير القائمة الكاملة للسيرفرات:", file=file)


def build_rajhi_embed() -> discord.Embed:
    return discord.Embed(title="خدمات مصرف الراجحي 🏦", description="اختر الخدمة المطلوبة من القائمة بالأسفل.", color=discord.Color.green())


def build_rajhi_admin_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    sal_count = len(gdb.get("salaries", {}))
    return discord.Embed(
        title="ادارهـ مـصـرف الراجحـي 🏦",
        description=f"تحكم كامل في حسابات العملاء، الرواتب، وإيقاف الخدمات من القائمة المنسدلة بالأسفل.\nالرواتب المسجلة: `{sal_count}/{MAX_SALARY_ROLES}` رتبة",
        color=discord.Color.dark_green(),
    )


def build_payment_embed() -> discord.Embed:
    return discord.Embed(title="🧾 السداد والاعتراض وكشف المخالفات", description="اختر من القائمة بالأسفل.", color=discord.Color.gold())


def build_phone_embed() -> discord.Embed:
    return discord.Embed(title="📱 الجوال والرسائل (SMS)", description=f"سعر الرسالة: **{SMS_COST_SR} SR** — اختر من القائمة.", color=discord.Color.from_str("#00a8ff"))


def build_security_embed(guild: discord.Guild) -> discord.Embed:
    sec = get_guild_db(guild.id).get("security", DEFAULT_SECURITY)

    def st(k: str) -> str:
        return "🟢 مفعّل" if sec.get(k, False) else "🔴 معطّل"

    emb = discord.Embed(
        title="🛡️ لوحة الحماية (وضع متوازن)",
        description="إدارة السيرفر ومالكه مستثنون تلقائياً من منع الروابط، وإضافة البوتات الموثوقة مسموحة لصاحب السيرفر.",
        color=discord.Color.red(),
    )
    for k, lbl in [
        ("antibot", "منع البوتات (غير الموثوقة)"),
        ("antilink", "منع الروابط (للأعضاء فقط)"),
        ("profanity_filter", "حماية السب"),
        ("strong_spam", "سبام قوي"),
        ("anti_webhook", "حماية الويب هوك"),
        ("no_channel_delete", "منع حذف الرومات"),
        ("no_channel_rename", "منع تغيير أسماء الرومات"),
        ("no_role_delete", "منع حذف الرتب"),
    ]:
        emb.add_field(name=lbl, value=st(k), inline=True)
    return emb


def build_broadcast_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    role_id = safe_int(gdb.get("broadcast_target_role_id", 0), 0)
    return discord.Embed(
        title="📡 لوحة البرودكاست (مخفية)",
        description=(
            f"**الجمهور:** {f'<@&{role_id}>' if role_id else 'الجميع (All)'}\n"
            f"**العنوان:** `{gdb.get('broadcast_title') or 'إعلان هام'}`\n"
            f"**الرسالة:** {(gdb.get('broadcast_message') or 'لم تُحدد')[:400]}"
        ),
        color=discord.Color.purple(),
    )


def build_ticket_panel_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    opts = extract_ticket_options(gdb)
    opts_txt = "\n".join(f"• {item['emoji'] + ' ' if item.get('emoji') else ''}{item['label']}" for item in opts)
    return discord.Embed(
        title=f"{BOT_BRAND} • بوابة التذاكر الفاخرة",
        description=f"اختر القسم المناسب من القائمة بالأسفل لفتح تذكرتك فوراً.\n\n**الأقسام المتاحة:**\n{opts_txt}",
        color=discord.Color.from_str("#d4af37"),
    )


def build_ticket_welcome_embed(guild: discord.Guild, owner: discord.Member, kind: str, num: int, custom_body: str, claimed_by: Optional[int] = None) -> discord.Embed:
    status_txt = f"🟢 مستلمة بواسطة <@{claimed_by}>" if claimed_by else "🟡 بانتظار الإدارة"
    emb = discord.Embed(
        title=f"حياك الله في تذكرة {BOT_BRAND}",
        description=(
            f"{custom_body}\n\n━━━━━━━━━━━━━━━━━━━━━━\n"
            f"**صاحب التذكرة:** {owner.mention}\n**رقم التذكرة:** `#{num:04d}`\n**القسم:** `{kind}`\n**الحالة:** {status_txt}"
        ),
        color=discord.Color.from_str("#10b981") if claimed_by else discord.Color.from_str("#d4af37"),
    )
    if guild.icon:
        emb.set_thumbnail(url=guild.icon.url)
    emb.set_footer(text=f"{BOT_BRAND} • VIP Support System")
    return emb


def build_announce_panel_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    ch_id = safe_int(gdb.get("announce_channel_id", 0), 0)
    ch_txt = f"<#{ch_id}>" if ch_id else "غير محدد"
    count = safe_int(gdb.get("announce_count", 0), 0)
    return discord.Embed(
        title="📢 لوحة الإعلانات",
        description=f"اضغط زر **ارسل إعلانك** بالأسفل لنشر إعلان جديد.\n**الروم المحدد:** {ch_txt}\n**عدد الإعلانات المرسلة:** `{count}`",
        color=discord.Color.blue(),
    )


def build_issues_panel_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    count = safe_int(gdb.get("issue_count", 0), 0)
    return discord.Embed(
        title="⚠️ لوحة مشاكل البوت",
        description=f"إذا واجهتك مشكلة في البوت اضغط زر **مشاكل البوت ⚠️** بالأسفل لإرسالها مباشرة.\n**عدد المشاكل المرسلة:** `{count}`",
        color=discord.Color.orange(),
    )


def build_suggestions_panel_embed(guild: discord.Guild) -> discord.Embed:
    gdb = get_guild_db(guild.id)
    count = safe_int(gdb.get("suggestion_count", 0), 0)
    return discord.Embed(
        title="💡 لوحة الاقتراحات",
        description=f"إذا عندك اقتراح لتطوير السيرفر أو البوت اضغط زر **اقتراحات 💡** بالأسفل لإرساله مباشرة.\n**عدد الاقتراحات المرسلة:** `{count}`",
        color=discord.Color.gold(),
    )


def build_frozen_report_embed(guild: discord.Guild) -> discord.Embed:
    bank = get_guild_db(guild.id).get("bank", {})
    frozen_lines = []
    for uid_str, acc in bank.items():
        if acc.get("frozen"):
            m = guild.get_member(safe_int(uid_str, 0))
            who = m.mention if m else f"<@{uid_str}>"
            frozen_lines.append(f"• {who} — `{short_account(acc)}` — **{safe_int(acc.get('balance', 0)):,} SR**")
    return discord.Embed(
        title="📄 كشف ايقاف خدمات",
        description="\n".join(frozen_lines) if frozen_lines else "لا توجد حسابات موقوفة الخدمات حالياً.",
        color=discord.Color.red(),
    )


def build_giveaway_embed(guild: discord.Guild, gw: dict) -> discord.Embed:
    ended = bool(gw.get("ended", False))
    prize = str(gw.get("prize") or "جائزة")
    winners_cnt = max(1, safe_int(gw.get("winners_count", 1), 1))
    entries = [int(x) for x in (gw.get("entries") or [])]
    host_id = safe_int(gw.get("host_id", 0), 0)
    end_ts = float(gw.get("end_ts", 0) or 0)
    host_member = guild.get_member(host_id)
    host_txt = f"@{host_member.display_name}" if host_member else f"<@{host_id}>"

    if not ended:
        desc = (
            f"🎁 **الجائزة:** **{prize}**\n"
            f"• **إجمالي الفائزين:** `{winners_cnt}`\n"
            f"• **المدة المتبقية:** <t:{int(end_ts)}:R>\n"
            f"• **مقدم بواسطة:** `{host_txt}`"
        )
        title = f"🎁 {winners_cnt} 🎁"
        color = discord.Color.from_str("#0ea5e9")
    else:
        winners = [int(x) for x in (gw.get("winners") or [])]
        winners_txt = "، ".join(f"<@{uid}>" for uid in winners) if winners else "لا يوجد مشاركون مؤهلون"
        desc = (
            f"🎁 **الجائزة:** **{prize}**\n"
            f"• **الفائزون:** {winners_txt}\n"
            f"• **مقدم بواسطة:** `{host_txt}`"
        )
        title = f"🏆 انتهى القيفأوي • {prize}"
        color = discord.Color.dark_gold()

    emb = discord.Embed(title=title, description=desc, color=color)
    banner_url = str(gw.get("banner_url") or "").strip()
    if banner_url.startswith(("http://", "https://")):
        emb.set_image(url=banner_url)
    emb.set_footer(text=f"المشاركون: {len(entries)} • {BOT_BRAND}")
    return emb


class GiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: str, entries_count: int = 0, ended: bool = False):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id

        join_btn = discord.ui.Button(
            label="دخول القيفأوي 🎁",
            style=discord.ButtonStyle.primary,
            custom_id=f"gw_join_{giveaway_id}",
            disabled=ended,
        )
        join_btn.callback = self._join
        self.add_item(join_btn)

        count_btn = discord.ui.Button(
            label=f"المشاركون ({entries_count})",
            style=discord.ButtonStyle.secondary,
            emoji="🙂",
            custom_id=f"gw_count_{giveaway_id}",
            disabled=True,
        )
        self.add_item(count_btn)

    async def _join(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        gdb = get_guild_db(interaction.guild.id)
        gw = (gdb.get("giveaways") or {}).get(self.giveaway_id)
        if not gw or gw.get("ended") or time.time() >= float(gw.get("end_ts", 0) or 0):
            await interaction.response.send_message("❌ هذا القيفأوي انتهى.", ephemeral=True)
            return

        req_role_id = safe_int(gw.get("required_role_id", 0), 0)
        if req_role_id and not any(r.id == req_role_id for r in interaction.user.roles):
            await interaction.response.send_message(f"❌ تحتاج رتبة <@&{req_role_id}> للمشاركة.", ephemeral=True)
            return

        min_msgs = max(0, safe_int(gw.get("min_messages", 0), 0))
        user_msgs = safe_int((gdb.get("user_msg_counts") or {}).get(str(interaction.user.id), 0), 0)
        if min_msgs > 0 and user_msgs < min_msgs:
            await interaction.response.send_message(f"❌ تحتاج **`{min_msgs}`** رسالة على الأقل للمشاركة (رسائلك: `{user_msgs}`).", ephemeral=True)
            return

        entries = [int(x) for x in (gw.get("entries") or [])]
        if interaction.user.id in entries:
            entries.remove(interaction.user.id)
            gw["entries"] = entries
            save_data(DB)
            msg = "↩️ تم إلغاء مشاركتك في القيفأوي."
        else:
            entries.append(interaction.user.id)
            gw["entries"] = entries
            save_data(DB)
            msg = "✅ تم تسجيل دخولك في القيفأوي بنجاح! بالتوفيق 🎁"

        if interaction.message:
            try:
                await interaction.message.edit(
                    embed=build_giveaway_embed(interaction.guild, gw),
                    view=GiveawayView(self.giveaway_id, entries_count=len(entries), ended=False),
                )
            except discord.HTTPException:
                pass
        await interaction.response.send_message(msg, ephemeral=True)


async def finish_giveaway(guild: discord.Guild, gw: dict) -> None:
    if gw.get("ended"):
        return
    gw["ended"] = True
    entries = [int(x) for x in (gw.get("entries") or [])]
    winners_cnt = max(1, safe_int(gw.get("winners_count", 1), 1))
    pool = [uid for uid in entries if guild.get_member(uid) is not None]
    winners = random.sample(pool, k=min(winners_cnt, len(pool))) if pool else []
    gw["winners"] = winners
    save_data(DB)

    ch = guild.get_channel(safe_int(gw.get("channel_id", 0), 0))
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            msg = await ch.fetch_message(safe_int(gw.get("message_id", 0), 0))
            await msg.edit(
                embed=build_giveaway_embed(guild, gw),
                view=GiveawayView(str(gw.get("id")), entries_count=len(entries), ended=True),
            )
        except discord.HTTPException:
            pass
        try:
            if winners:
                mentions = "، ".join(f"<@{uid}>" for uid in winners)
                await ch.send(f"🎊 مبروك للفائزين في قيفأوي **{gw.get('prize')}**: {mentions}")
            else:
                await ch.send(f"ℹ️ انتهى قيفأوي **{gw.get('prize')}** دون مشاركين مؤهلين.")
        except discord.HTTPException:
            pass

    for uid in winners:
        member = guild.get_member(uid)
        if member:
            await safe_dm(member, f"🏆 مبروك! فزت في قيفأوي **{gw.get('prize')}** في سيرفر **{guild.name}**.")


async def distribute_salaries_for_guild(guild: discord.Guild, force_all: bool = False) -> tuple[int, int]:
    gdb = get_guild_db(guild.id)
    salaries: dict = gdb.get("salaries", {})
    if not salaries:
        return 0, 0
    now_ts = time.time()
    paid_users = 0
    total_paid = 0
    changed = False

    for role_id_str, cfg in list(salaries.items()):
        role = guild.get_role(safe_int(role_id_str, 0))
        if not role:
            continue
        amt = safe_int(cfg.get("amount", 0), 0)
        interval_min = max(1, safe_int(cfg.get("interval_min", 60), 60))
        last_paid = float(cfg.get("last_paid", 0) or 0)
        if not force_all and (now_ts - last_paid) < interval_min * 60:
            continue
        cfg["last_paid"] = now_ts
        changed = True
        for m in role.members:
            if m.bot or amt <= 0:
                continue
            acc = get_bank_account(guild.id, m.id)
            acc["balance"] = safe_int(acc.get("balance", 0), 0) + amt
            add_tx(acc, f"راتب {role.name} +{amt:,} SR")
            paid_users += 1
            total_paid += amt
            await safe_dm(m, f"عزيزي العميل، تم إيداع مبلغ SAR ({amt:,}) في حسابكم بنجاح، رصيدكم الحالي هو SAR ({acc['balance']:,}).\n{m.mention}")

    if changed:
        save_data(DB)
    if total_paid > 0:
        await send_bank_log(guild, f"💸 تم توزيع رواتب بقيمة **{total_paid:,} SR** لـ **{paid_users}** مستفيد.")
    return paid_users, total_paid


async def resolve_ticket_log_target(guild: discord.Guild, gdb: dict):
    for key in ("ticket_log_channel_id", "log_channel_id"):
        log_id = safe_int(gdb.get(key, 0), 0)
        if not log_id:
            continue
        ch = guild.get_channel(log_id)
        if isinstance(ch, (discord.TextChannel, discord.Thread, discord.ForumChannel)):
            return ch
        try:
            fetched = await bot.fetch_channel(log_id)
            if isinstance(fetched, (discord.TextChannel, discord.Thread, discord.ForumChannel)):
                return fetched
        except discord.HTTPException:
            pass
    for ch in guild.text_channels:
        name = ch.name.lower()
        if any(k in name for k in ("ticket-log", "ticket_log", "tickets-log", "transcript", "logs", "لوق")):
            return ch
    return None


async def build_ticket_transcript_data(channel: discord.TextChannel, tinfo: dict) -> tuple[bytes, bytes, discord.Embed, str, str]:
    messages = []
    user_counts: dict[int, tuple[str, int, bool]] = {}
    history_error = ""
    try:
        async for m in channel.history(limit=250, oldest_first=True):
            ts_str = m.created_at.strftime("%Y-%m-%d %H:%M")
            display_name = getattr(m.author, "display_name", None) or getattr(m.author, "global_name", None) or str(m.author)
            author_label = f"{display_name} ({m.author})"
            parts = []
            if m.content:
                parts.append(m.content)
            if m.embeds:
                for emb in m.embeds:
                    if emb.title:
                        parts.append(f"[Embed: {emb.title}]")
                    if emb.description:
                        parts.append(emb.description[:200])
            if m.attachments:
                parts.extend(a.url for a in m.attachments)
            content = "\n".join(parts).strip() or "[رسالة بدون نص]"
            messages.append((ts_str, author_label, content))
            prev_name, prev_cnt, is_bot = user_counts.get(m.author.id, (display_name, 0, m.author.bot))
            user_counts[m.author.id] = (display_name, prev_cnt + 1, is_bot or m.author.bot)
    except discord.Forbidden:
        history_error = "البوت لا يملك صلاحية Read Message History داخل التذكرة"
    except Exception as exc:
        history_error = f"تعذر قراءة السجل: {exc}"

    num = safe_int(tinfo.get("number", 0), 0)
    closed_name = f"closed-{num:04d}" if num else channel.name
    panel_name = str(tinfo.get("kind") or "تكت")
    owner_id = safe_int(tinfo.get("owner_id", 0), 0)
    owner_mention = f"<@{owner_id}>" if owner_id else "غير معروف"

    txt_lines = [f"Ticket: {closed_name} | Panel: {panel_name} | Owner ID: {owner_id}", "=" * 55]
    if history_error:
        txt_lines.append(f"NOTE: {history_error}")
    html_rows = []
    for ts_str, author_label, content in messages:
        txt_lines.append(f"[{ts_str}] {author_label}: {content}")
        html_rows.append(
            f"<div class='msg'><div class='meta'><b>{html.escape(author_label)}</b> <span>{html.escape(ts_str)}</span></div>"
            f"<div class='body'>{html.escape(content).replace(chr(10), '<br>')}</div></div>"
        )

    txt_bytes = ("\n".join(txt_lines)).encode("utf-8")
    html_doc = (
        "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
        f"<title>Transcript - {html.escape(closed_name)}</title>"
        "<style>body{background:#111318;color:#e5e7eb;font-family:sans-serif;padding:24px}"
        ".msg{background:#1b1f27;border-radius:10px;padding:12px 14px;margin-bottom:10px}"
        ".meta{font-size:12px;color:#9ca3af;margin-bottom:6px;display:flex;justify-content:space-between}"
        ".body{font-size:14px;line-height:1.6}</style></head><body>"
        f"<h2>{html.escape(BOT_BRAND)} — {html.escape(closed_name)} ({html.escape(panel_name)})</h2>"
        + (f"<p style='color:#f59e0b'>{html.escape(history_error)}</p>" if history_error else "")
        + "".join(html_rows)
        + "</body></html>"
    )
    html_bytes = html_doc.encode("utf-8")
    b64_html = base64.b64encode(html_bytes[:180_000]).decode("ascii")
    direct_url = f"https://htmlpreview.github.io/?data:text/html;base64,{b64_html}" if len(b64_html) < 480 else ""

    human_users = [(uid, name, cnt) for uid, (name, cnt, is_bot) in user_counts.items() if not is_bot]
    ranked_users = human_users if human_users else [(uid, name, cnt) for uid, (name, cnt, _) in user_counts.items()]
    ranked_users.sort(key=lambda x: x[2], reverse=True)
    users_summary = "\n".join(f"`{cnt}` - <@{uid}> - **{html.escape(name)}**" for uid, name, cnt in ranked_users[:10]) if ranked_users else (f"⚠️ {history_error}" if history_error else "لا توجد رسائل")

    emb = discord.Embed(
        title=f"📁 لوق التذكرة • {closed_name}",
        description=f"**Ticket Owner**\n{owner_mention}\n\n**Ticket Name**\n`{closed_name}`\n\n**Panel Name**\n`{panel_name}`\n\n**Direct Transcript**\nUse Button / Attached File\n\n**Users in transcript**\n{users_summary}",
        color=discord.Color.from_str("#10b981"),
    )
    if channel.guild.icon:
        emb.set_thumbnail(url=channel.guild.icon.url)
    emb.set_footer(text=f"{BOT_BRAND} • Closed at {arabic_datetime_now()}")
    return html_bytes, txt_bytes, emb, direct_url, closed_name


async def send_ticket_log_with_fallback(guild: discord.Guild, gdb: dict, channel: discord.TextChannel, tinfo: dict, actor: discord.abc.User) -> tuple[bool, str]:
    html_bytes, txt_bytes, emb, direct_url, closed_name = await build_ticket_transcript_data(channel, tinfo)
    view = None
    if direct_url:
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Direct Link", url=direct_url, emoji="📎"))
    target = await resolve_ticket_log_target(guild, gdb)
    errors = []

    if isinstance(target, discord.ForumChannel):
        try:
            files = [discord.File(io.BytesIO(html_bytes), filename=f"transcript-{closed_name}.html"), discord.File(io.BytesIO(txt_bytes), filename=f"transcript-{closed_name}.txt")]
            kwargs = {"name": f"لوق-{closed_name}"[:90], "embed": emb, "files": files}
            if view:
                kwargs["view"] = view
            await target.create_thread(**kwargs)
            return True, f"تم إرسال اللوق في منتدى {target.mention}"
        except Exception as exc:
            errors.append(f"Forum: {exc}")
    elif isinstance(target, (discord.TextChannel, discord.Thread)):
        me = guild.me
        perms = target.permissions_for(me) if (me and isinstance(target, discord.abc.GuildChannel)) else None
        try:
            kwargs = {"embed": emb}
            if not perms or perms.attach_files:
                kwargs["files"] = [discord.File(io.BytesIO(html_bytes), filename=f"transcript-{closed_name}.html"), discord.File(io.BytesIO(txt_bytes), filename=f"transcript-{closed_name}.txt")]
            if view:
                kwargs["view"] = view
            await target.send(**kwargs)
            return True, f"تم إرسال اللوق إلى {target.mention}"
        except Exception as exc:
            errors.append(f"Files: {exc}")
            try:
                kwargs = {"embed": emb}
                if view:
                    kwargs["view"] = view
                await target.send(**kwargs)
                return True, f"تم إرسال ملخص اللوق إلى {target.mention}"
            except Exception as exc2:
                errors.append(f"Embed: {exc2}")

    dm_ok = await safe_dm(actor, content=f"⚠️ تعذر إرسال اللوق في الروم ({' | '.join(errors) or 'لا يوجد روم لوق'})، نسخة احتياطية لـ `{closed_name}`:", embed=emb)
    return (True, "أُرسل اللوق في الخاص (DM)") if dm_ok else (False, f"فشل إرسال اللوق ({' | '.join(errors) or 'تحقق من صلاحيات البوت'})")


async def refresh_ticket_panel_message(guild: discord.Guild, fallback_message: Optional[discord.Message] = None) -> None:
    gdb = get_guild_db(guild.id)
    opts = extract_ticket_options(gdb)
    view = TicketSelectView(opts)
    bot.add_view(view)
    emb = build_ticket_panel_embed(guild)
    ch_id = safe_int(gdb.get("ticket_panel_channel_id", 0), 0)
    msg_id = safe_int(gdb.get("ticket_panel_message_id", 0), 0)
    target_msg = fallback_message
    if ch_id and msg_id:
        ch = guild.get_channel(ch_id)
        if isinstance(ch, (discord.TextChannel, discord.Thread)):
            try:
                target_msg = await ch.fetch_message(msg_id)
            except discord.HTTPException:
                pass
    if target_msg is not None:
        try:
            await target_msg.edit(embed=emb, view=view)
        except discord.HTTPException:
            pass


class TicketAddMemberModal(discord.ui.Modal, title="إضافة عضو للتذكرة"):
    user_id_in = discord.ui.TextInput(label="آيدي العضو (User ID)", required=True, max_length=25)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return
        member = interaction.guild.get_member(safe_int(self.user_id_in.value, 0))
        if not member:
            await interaction.response.send_message("❌ لم يتم العثور على العضو.", ephemeral=True)
            return
        try:
            await interaction.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
            await interaction.response.send_message(f"✅ تم إضافة {member.mention} إلى التذكرة.")
        except discord.HTTPException:
            await interaction.response.send_message("❌ تعذر إضافة العضو.", ephemeral=True)


class TicketManageView(discord.ui.View):
    def __init__(self, channel: discord.TextChannel):
        super().__init__(timeout=120)
        self.channel = channel

    @discord.ui.button(label="إضافة عضو", style=discord.ButtonStyle.primary, emoji="➕")
    async def add_member(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketAddMemberModal())

    @discord.ui.button(label="قفل التذكرة", style=discord.ButtonStyle.secondary, emoji="🔐")
    async def lock_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild:
            return
        gdb = get_guild_db(interaction.guild.id)
        tinfo = (gdb.get("tickets") or {}).get(str(self.channel.id), {})
        owner = interaction.guild.get_member(safe_int(tinfo.get("owner_id", 0), 0))
        if owner:
            try:
                await self.channel.set_permissions(owner, view_channel=True, send_messages=False, read_message_history=True)
            except discord.HTTPException:
                pass
        await interaction.response.send_message("🔐 تم قفل التذكرة ومنع الكتابة مؤقتاً.")

    @discord.ui.button(label="إغلاق وحذف", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def close_delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild:
            return
        guild = interaction.guild
        target_ch = self.channel if isinstance(self.channel, discord.TextChannel) else interaction.channel
        if not isinstance(target_ch, discord.TextChannel):
            return
        gdb = get_guild_db(guild.id)
        tickets = gdb.setdefault("tickets", {})
        tinfo = tickets.get(str(target_ch.id), {"number": 0, "kind": "تكت", "owner_id": 0})
        await interaction.response.send_message("⏳ جاري حفظ اللوق وإغلاق التذكرة...")
        log_ok, log_info = await send_ticket_log_with_fallback(guild, gdb, target_ch, tinfo, interaction.user)
        tickets.pop(str(target_ch.id), None)
        save_data(DB)
        await asyncio.sleep(1.0)
        me = guild.me
        if me and not target_ch.permissions_for(me).manage_channels:
            try:
                await interaction.followup.send(f"{'✅' if log_ok else '⚠️'} {log_info} — لكن البوت لا يملك صلاحية **Manage Channels** لحذف التذكرة.", ephemeral=True)
            except discord.HTTPException:
                pass
            return
        try:
            await target_ch.delete(reason=f"إغلاق التذكرة بواسطة {interaction.user}")
        except (discord.Forbidden, discord.HTTPException) as exc:
            try:
                await interaction.followup.send(f"{'✅' if log_ok else '⚠️'} {log_info} — تعذر حذف الروم: `{exc}`", ephemeral=True)
            except discord.HTTPException:
                pass


class TicketActionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _is_staff(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return False
        gdb = get_guild_db(interaction.guild.id)
        support_role_id = safe_int(gdb.get("ticket_support_role_id", 0), 0)
        has_role = support_role_id and any(r.id == support_role_id for r in interaction.user.roles)
        return bool(has_role or is_admin(interaction))

    @discord.ui.button(label="استلام التكت", style=discord.ButtonStyle.success, emoji="✋", custom_id="aurina_ticket_claim_v1")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel) or not isinstance(interaction.user, discord.Member):
            return
        if not self._is_staff(interaction):
            await interaction.response.send_message("❌ هذا الزر للإدارة المحددة فقط.", ephemeral=True)
            return
        gdb = get_guild_db(interaction.guild.id)
        tinfo = gdb.setdefault("tickets", {}).setdefault(str(interaction.channel.id), {})
        tinfo["claimed_by"] = interaction.user.id
        save_data(DB)
        button.disabled = True
        button.label = f"مستلمة ({interaction.user.display_name[:14]})"
        if interaction.message:
            try:
                owner = interaction.guild.get_member(safe_int(tinfo.get("owner_id", 0), 0))
                if owner:
                    emb = build_ticket_welcome_embed(interaction.guild, owner, str(tinfo.get("kind") or "تذكرة"), safe_int(tinfo.get("number", 0), 0), str(tinfo.get("body") or ""), claimed_by=interaction.user.id)
                    await interaction.message.edit(embed=emb, view=self)
                else:
                    await interaction.message.edit(view=self)
            except discord.HTTPException:
                pass
        owner = interaction.guild.get_member(safe_int(tinfo.get("owner_id", 0), 0))
        if owner:
            dm_emb = discord.Embed(title=f"تم استلام تذكرتك • {BOT_BRAND}", description=f"قام الإداري {interaction.user.mention} باستلام تذكرتك في **{interaction.guild.name}**.\n**الروم:** {interaction.channel.mention}", color=discord.Color.from_str("#10b981"))
            await safe_dm(owner, content=owner.mention, embed=dm_emb)
        await interaction.response.send_message(f"تم استلام التذكرة بواسطة {interaction.user.mention} وتم إشعار صاحب التذكرة في الخاص.")

    @discord.ui.button(label="إدارة التكت", style=discord.ButtonStyle.primary, emoji="⚙️", custom_id="aurina_ticket_manage_v1")
    async def manage_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return
        if not self._is_staff(interaction):
            await interaction.response.send_message("❌ إدارة التكت للإدارة المحددة فقط.", ephemeral=True)
            return
        await interaction.response.send_message("⚙️ خيارات إدارة التذكرة:", view=TicketManageView(interaction.channel), ephemeral=True)

    @discord.ui.button(label="طلب الإدارة", style=discord.ButtonStyle.secondary, emoji="📣", custom_id="aurina_ticket_summon_v1")
    async def summon_admin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not isinstance(interaction.channel, discord.TextChannel):
            return
        gdb = get_guild_db(interaction.guild.id)
        tinfo = gdb.setdefault("tickets", {}).setdefault(str(interaction.channel.id), {})
        summons = safe_int(tinfo.get("summons", 0), 0)
        if summons >= MAX_ADMIN_SUMMONS:
            await interaction.response.send_message(f"❌ لقد وصلت للحد الأقصى لطلب الإدارة في هذه التذكرة (`{MAX_ADMIN_SUMMONS}/{MAX_ADMIN_SUMMONS}`).", ephemeral=True)
            return
        summons += 1
        tinfo["summons"] = summons
        save_data(DB)
        role_id = safe_int(gdb.get("ticket_support_role_id", 0), 0)
        ping_txt = f"<@&{role_id}>" if role_id else ""
        emb = discord.Embed(title=f"📣 طلب الإدارة • {BOT_BRAND}", description=f"تم طلب الإدارة بواسطة {interaction.user.mention} • **({summons}/{MAX_ADMIN_SUMMONS})**", color=discord.Color.from_str("#f59e0b"))
        await interaction.response.send_message(content=ping_txt or None, embed=emb)


class TicketSelectView(discord.ui.View):
    def __init__(self, options_list: list):
        super().__init__(timeout=None)
        normalized: list[tuple[str, Optional[str]]] = []
        for item in (options_list or ["دعم فني"])[:MAX_TICKET_OPTIONS]:
            if isinstance(item, dict):
                lbl = str(item.get("label") or "دعم فني").strip()[:80]
                emo = str(item.get("emoji") or "").strip() or None
                if lbl:
                    normalized.append((lbl, emo))
            else:
                lbl, emo = parse_ticket_option(str(item))
                normalized.append((lbl, emo))
        if not normalized:
            normalized = [("دعم فني", None)]
        select_options = [discord.SelectOption(label=name, value=f"opt_{idx}", emoji=emo) for idx, (name, emo) in enumerate(normalized)]
        select_options.append(discord.SelectOption(label="تحديث القائمة", value="refresh_panel"))
        self.option_names = [name for name, _ in normalized]
        sel = discord.ui.Select(placeholder=f"اختر نوع التذكرة • {BOT_BRAND}", min_values=1, max_values=1, custom_id="ticket_dropdown_v2", options=select_options)
        sel.callback = self._on_select
        self.add_item(sel)

    async def _on_select(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        gdb = get_guild_db(interaction.guild.id)
        val = interaction.data.get("values", ["opt_0"])[0]
        if val == "refresh_panel":
            await refresh_ticket_panel_message(interaction.guild, fallback_message=interaction.message)
            await interaction.response.send_message("✅ تم تحديث قائمة التذاكر.", ephemeral=True)
            return
        saved_opts = extract_ticket_options(gdb)
        idx = safe_int(val.replace("opt_", ""), 0)
        kind = saved_opts[idx]["label"] if 0 <= idx < len(saved_opts) else "تذكرة"
        num = safe_int(gdb.get("ticket_counter", 1), 1)
        gdb["ticket_counter"] = num + 1
        category = interaction.guild.get_channel(safe_int(gdb.get("ticket_category_id", 0), 0))
        parent = category if isinstance(category, discord.CategoryChannel) else None
        support_role = interaction.guild.get_role(safe_int(gdb.get("ticket_support_role_id", 0), 0))
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True)
        channel_name = re.sub(r"[^a-z0-9-]", "-", f"aurina-{num:04d}-{interaction.user.name[:10]}".lower()).strip("-") or f"aurina-{num:04d}"
        try:
            ch = await interaction.guild.create_text_channel(name=channel_name, category=parent, overwrites=overwrites, reason=f"تذكرة {kind} بواسطة {interaction.user}")
        except discord.HTTPException:
            await interaction.response.send_message("❌ تعذر إنشاء روم التذكرة، تحقق من صلاحيات البوت.", ephemeral=True)
            return
        custom_msg = str(gdb.get("ticket_message") or "").strip()
        body_txt = format_welcome_text(custom_msg, interaction.user).replace("{type}", kind).replace("{number}", f"{num:04d}") if custom_msg else "اكتب طلبك بوضوح وانتظر استلام الإدارة للتذكرة."
        gdb.setdefault("tickets", {})[str(ch.id)] = {"owner_id": interaction.user.id, "kind": kind, "number": num, "body": body_txt, "summons": 0, "claimed_by": 0}
        save_data(DB)
        ping_txt = support_role.mention if support_role else ""
        await ch.send(content=f"{interaction.user.mention} {ping_txt}".strip() or None, embed=build_ticket_welcome_embed(interaction.guild, interaction.user, kind, num, body_txt), view=TicketActionView())
        dm_emb = discord.Embed(title=f"تم فتح تذكرتك • {BOT_BRAND}", description=f"تم إنشاء تذكرتك بنجاح في **{interaction.guild.name}**.\n**القسم:** `{kind}`\n**الروم:** {ch.mention}", color=discord.Color.from_str("#d4af37"))
        await safe_dm(interaction.user, content=interaction.user.mention, embed=dm_emb)
        await refresh_ticket_panel_message(interaction.guild, fallback_message=interaction.message)
        await interaction.response.send_message(f"✅ تم فتح التذكرة: {ch.mention} وتم إرسال رسالة التأكيد في الخاص.", ephemeral=True)


class AnnouncementModal(discord.ui.Modal, title="إرسال إعلان"):
    message_in = discord.ui.TextInput(label="الاعلان", placeholder="اكتب إعلانك هنا...", required=True, max_length=1850, style=discord.TextStyle.paragraph)

    def __init__(self, view_ref: Optional[discord.ui.View] = None):
        super().__init__()
        self.view_ref = view_ref

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        gdb = get_guild_db(interaction.guild.id)
        channel = interaction.guild.get_channel(safe_int(gdb.get("announce_channel_id", 0), 0))
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("❌ لم يتم تحديد روم الإعلانات.", ephemeral=True)
            return
        body = self.message_in.value.strip()
        allowed = discord.AllowedMentions(users=True, roles=True, everyone="@everyone" in body or "@here" in body)
        try:
            await channel.send(content=f"{body}\n\n{interaction.user.mention}", allowed_mentions=allowed)
        except discord.HTTPException:
            await interaction.response.send_message("❌ تعذر إرسال الإعلان.", ephemeral=True)
            return
        gdb["announce_count"] = safe_int(gdb.get("announce_count", 0), 0) + 1
        save_data(DB)
        if interaction.message:
            try:
                await interaction.message.edit(embed=build_announce_panel_embed(interaction.guild), view=self.view_ref)
            except discord.HTTPException:
                pass
        await interaction.response.send_message(f"✅ تم إرسال إعلانك في {channel.mention}.", ephemeral=True)


class AnnouncementPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="ارسل إعلانك", style=discord.ButtonStyle.primary, emoji="📢", custom_id="announce_send_v1")
    async def send_announcement(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not is_admin(interaction):
            await interaction.response.send_message("❌ هذا الزر للإدارة فقط.", ephemeral=True)
            return
        await interaction.response.send_modal(AnnouncementModal(view_ref=self))


class BotIssueModal(discord.ui.Modal, title="إرسال مشكلة في البوت"):
    issue_in = discord.ui.TextInput(label="المشكلة", placeholder="اكتب وصف المشكلة هنا...", required=True, max_length=1800, style=discord.TextStyle.paragraph)

    def __init__(self, view_ref: Optional[discord.ui.View] = None):
        super().__init__()
        self.view_ref = view_ref

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        gdb = get_guild_db(interaction.guild.id)
        channel = interaction.guild.get_channel(safe_int(gdb.get("issue_channel_id", 0), 0))
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("❌ لم يتم تحديد روم مشاكل البوت.", ephemeral=True)
            return
        issue_number = safe_int(gdb.get("issue_count", 0), 0) + 1
        final_content = f"الشكوى: {self.issue_in.value.strip()}\n\nرقم الشكوى : {issue_number}\n\nمنشن للشخص: {interaction.user.mention}\n\n-"
        try:
            await channel.send(content=final_content, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            await interaction.response.send_message("❌ تعذر إرسال المشكلة.", ephemeral=True)
            return
        gdb["issue_count"] = issue_number
        save_data(DB)
        if interaction.message:
            try:
                await interaction.message.edit(embed=build_issues_panel_embed(interaction.guild), view=self.view_ref)
            except discord.HTTPException:
                pass
        await interaction.response.send_message(f"✅ تم إرسال مشكلتك في {channel.mention} (رقم الشكوى: `{issue_number}`).", ephemeral=True)


class BotIssuesPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="مشاكل البوت ⚠️", style=discord.ButtonStyle.primary, custom_id="bot_issues_send_v1")
    async def report_issue(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BotIssueModal(view_ref=self))


class SuggestionModal(discord.ui.Modal, title="إرسال اقتراح"):
    suggestion_in = discord.ui.TextInput(label="الاقتراح", placeholder="اكتب اقتراحك هنا...", required=True, max_length=1800, style=discord.TextStyle.paragraph)

    def __init__(self, view_ref: Optional[discord.ui.View] = None):
        super().__init__()
        self.view_ref = view_ref

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        gdb = get_guild_db(interaction.guild.id)
        channel = interaction.guild.get_channel(safe_int(gdb.get("suggestion_channel_id", 0), 0))
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("❌ لم يتم تحديد روم الاقتراحات.", ephemeral=True)
            return
        suggestion_number = safe_int(gdb.get("suggestion_count", 0), 0) + 1
        final_content = f"الاقتراح: {self.suggestion_in.value.strip()}\n\nرقم الاقتراح : {suggestion_number}\n\nمنشن للشخص: {interaction.user.mention}\n\n-"
        try:
            await channel.send(content=final_content, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException:
            await interaction.response.send_message("❌ تعذر إرسال الاقتراح.", ephemeral=True)
            return
        gdb["suggestion_count"] = suggestion_number
        save_data(DB)
        if interaction.message:
            try:
                await interaction.message.edit(embed=build_suggestions_panel_embed(interaction.guild), view=self.view_ref)
            except discord.HTTPException:
                pass
        await interaction.response.send_message(f"✅ تم إرسال اقتراحك في {channel.mention} (رقم الاقتراح: `{suggestion_number}`).", ephemeral=True)


class SuggestionsPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="اقتراحات 💡", style=discord.ButtonStyle.primary, custom_id="suggestions_send_v1")
    async def send_suggestion(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(SuggestionModal(view_ref=self))


class LoanReviewView(discord.ui.View):
    def __init__(self, user_id: int, amount: int):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.amount = amount

    @discord.ui.button(label="قبول القرض", style=discord.ButtonStyle.success, emoji="✅")
    async def approve_loan(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not can_manage_bank(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        acc = get_bank_account(interaction.guild.id, self.user_id)
        acc["balance"] = safe_int(acc.get("balance", 0), 0) + self.amount
        add_tx(acc, f"قرض معتمد +{self.amount:,} SR")
        save_data(DB)
        member = interaction.guild.get_member(self.user_id)
        mention = member.mention if member else f"<@{self.user_id}>"
        if member:
            await safe_dm(member, f"✅ تمت الموافقة على طلب القرض بقيمة **{self.amount:,} SR** وتم إيداعه في حسابك.\n{mention}")
        await send_bank_log(interaction.guild, f"✅ تم قبول قرض **{self.amount:,} SR** لـ {mention} بواسطة {interaction.user.mention}")
        await interaction.response.send_message(f"✅ تم قبول القرض وإيداع **{self.amount:,} SR**.")

    @discord.ui.button(label="رفض القرض", style=discord.ButtonStyle.danger, emoji="❌")
    async def reject_loan(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not can_manage_bank(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        member = interaction.guild.get_member(self.user_id)
        mention = member.mention if member else f"<@{self.user_id}>"
        if member:
            await safe_dm(member, f"❌ تم رفض طلب القرض بقيمة **{self.amount:,} SR**.\n{mention}")
        await interaction.response.send_message(f"❌ تم رفض طلب القرض لـ {mention}.")


class ObjectionReviewView(discord.ui.View):
    def __init__(self, user_id: int, vid: str):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.vid = vid

    @discord.ui.button(label="قبول الاعتراض", style=discord.ButtonStyle.success, emoji="✅")
    async def accept_obj(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not can_manage_bank(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        acc = get_bank_account(interaction.guild.id, self.user_id)
        for v in acc.get("violations", []):
            if str(v.get("id")).upper() == self.vid.upper():
                v["status"] = "cancelled"
        save_data(DB)
        member = interaction.guild.get_member(self.user_id)
        mention = member.mention if member else f"<@{self.user_id}>"
        if member:
            await safe_dm(member, f"عزيزي المستفيد، نفيدكم بأنه تمت الموافقة على الاعتراض المقدم على المخالفة المرورية رقم ( {self.vid} )، وتم إلغاء المخالفة.\n{mention}")
        await interaction.response.send_message(f"✅ تم قبول الاعتراض وإلغاء المخالفة `{self.vid}`.")

    @discord.ui.button(label="رفض الاعتراض", style=discord.ButtonStyle.danger, emoji="❌")
    async def reject_obj(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not can_manage_bank(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        member = interaction.guild.get_member(self.user_id)
        mention = member.mention if member else f"<@{self.user_id}>"
        if member:
            await safe_dm(member, f"عزيزي المستفيد، نفيدكم بأنه تم رفض الاعتراض المقدم على المخالفة المرورية رقم ( {self.vid} )، وذلك لعدم استيفاء شروط الاعتراض، \n{mention}")
        await interaction.response.send_message(f"❌ تم رفض الاعتراض على المخالفة `{self.vid}`.")


class ViolationModal(discord.ui.Modal, title="رصد مخالفة مرورية"):
    amount_in = discord.ui.TextInput(label="قيمة المخالفة (SR)", required=True, max_length=10)
    reason_in = discord.ui.TextInput(label="سبب المخالفة", required=True, max_length=150)

    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        amount = safe_int(self.amount_in.value, 0)
        if amount <= 0:
            await interaction.response.send_message("❌ قيمة غير صحيحة.", ephemeral=True)
            return
        vid = f"V{random.randint(10000, 99999)}"
        reason = self.reason_in.value.strip()
        dt_ar = arabic_datetime_now()
        acc = get_bank_account(interaction.guild.id, self.target.id)
        acc["violations"].append({"id": vid, "reason": reason, "amount": amount, "status": "unpaid", "by": interaction.user.id, "date": dt_ar})
        add_tx(acc, f"مخالفة {vid} بقيمة {amount:,} SR")
        save_data(DB)
        msg = (
            "** ##  تم رصد مخالفه مروريه :rotating_light:\n"
            f"قام الـعسـكري {interaction.user.mention} برصد مخالفه بـقـيـمـه {amount:,} SR يرجـى سـداد الـمخـالـفة بـأسرع وقت : **\n\n"
            f"** :id: رقـم الـمخـالـفة {vid}  **\n\n"
            f":clipboard: **الـسبـب: {reason} **\n\n"
            f":calendar_spiral: ** تاريخ المخالفه : {dt_ar} **\n{self.target.mention}"
        )
        dm_ok = await safe_dm(self.target, msg)
        await send_violation_log(interaction.guild, f"{msg}\nالعضو: {self.target.mention}")
        await interaction.response.send_message("✅ تم إرسال المخالفة في الخاص." if dm_ok else "⚠️ الخاص مغلق وتم تسجيلها في اللوق.", ephemeral=True)


class ObjectionModal(discord.ui.Modal, title="اعتراض على مخالفة"):
    vid_in = discord.ui.TextInput(label="رقم المخالفة", required=True, max_length=15)
    reason_in = discord.ui.TextInput(label="سبب الاعتراض", required=True, max_length=400, style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        ch = interaction.guild.get_channel(safe_int(get_guild_db(interaction.guild.id).get("violation_objection_channel_id", 0), 0))
        if not isinstance(ch, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("⚠️ لم يتم تحديد روم الاعتراضات.", ephemeral=True)
            return
        vid = self.vid_in.value.strip().upper()
        emb = discord.Embed(title="⚖️ طلب اعتراض على مخالفة", color=discord.Color.orange())
        emb.add_field(name="العضو", value=interaction.user.mention, inline=True)
        emb.add_field(name="رقم المخالفة", value=f"`{vid}`", inline=True)
        emb.add_field(name="السبب", value=self.reason_in.value.strip(), inline=False)
        await ch.send(embed=emb, view=ObjectionReviewView(interaction.user.id, vid))
        await interaction.response.send_message("✅ تم إرسال الاعتراض.", ephemeral=True)


class PayViolationModal(discord.ui.Modal, title="سداد مخالفة"):
    vid_in = discord.ui.TextInput(label="رقم المخالفة", required=True, max_length=15)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        acc = get_bank_account(interaction.guild.id, interaction.user.id)
        if acc.get("frozen"):
            await interaction.response.send_message("❌ الحساب موقوف.", ephemeral=True)
            return
        v = next((x for x in acc["violations"] if str(x.get("id")).upper() == self.vid_in.value.strip().upper()), None)
        if not v or v.get("status") != "unpaid":
            await interaction.response.send_message("❌ المخالفة غير موجودة أو مسددة.", ephemeral=True)
            return
        amt = safe_int(v.get("amount"), 0)
        if safe_int(acc.get("balance"), 0) < amt:
            await interaction.response.send_message("❌ الرصيد غير كافٍ.", ephemeral=True)
            return
        acc["balance"] -= amt
        v["status"] = "paid"
        add_tx(acc, f"سداد مخالفة {v['id']} ({amt:,} SR)")
        save_data(DB)
        await send_payment_log(interaction.guild, f"🧾 سداد مخالفة `{v['id']}` بقيمة **{amt:,} SR** بواسطة {interaction.user.mention}")
        await interaction.response.send_message(f"✅ تم سداد المخالفة `{v['id']}`.", ephemeral=True)


class LoanRequestModal(discord.ui.Modal, title="طلب قرض"):
    amount_in = discord.ui.TextInput(label="مبلغ القرض (SR)", required=True, max_length=12)
    reason_in = discord.ui.TextInput(label="السبب", required=True, max_length=250)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        amt = safe_int(self.amount_in.value, 0)
        if amt <= 0:
            await interaction.response.send_message("❌ مبلغ غير صحيح.", ephemeral=True)
            return
        ch = interaction.guild.get_channel(safe_int(get_guild_db(interaction.guild.id).get("loan_review_channel_id", 0), 0))
        if not isinstance(ch, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message("⚠️ لم يتم تحديد روم مراجعة القروض.", ephemeral=True)
            return
        emb = discord.Embed(title="🏦 طلب قرض جديد", color=discord.Color.blurple())
        emb.add_field(name="العضو", value=interaction.user.mention, inline=False)
        emb.add_field(name="المبلغ", value=f"**{amt:,} SR**", inline=False)
        emb.add_field(name="السبب", value=self.reason_in.value.strip(), inline=False)
        await ch.send(embed=emb, view=LoanReviewView(interaction.user.id, amt))
        await interaction.response.send_message("✅ تم إرسال طلب القرض للمراجعة.", ephemeral=True)


class BankMoneyModal(discord.ui.Modal, title="تعديل رصيد"):
    amount_in = discord.ui.TextInput(label="المبلغ (SR)", required=True, max_length=12)

    def __init__(self, target: discord.Member, mode: str):
        super().__init__()
        self.target = target
        self.mode = mode

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        amt = safe_int(self.amount_in.value, 0)
        if amt <= 0:
            await interaction.response.send_message("❌ مبلغ غير صحيح.", ephemeral=True)
            return
        acc = get_bank_account(interaction.guild.id, self.target.id)
        if self.mode == "add":
            acc["balance"] = safe_int(acc.get("balance"), 0) + amt
            add_tx(acc, f"إضافة +{amt:,} SR")
            await safe_dm(self.target, f"عزيزي العميل، تم إيداع مبلغ SAR ({amt:,}) في حسابكم بنجاح، رصيدكم الحالي هو SAR ({acc['balance']:,}).\n{self.target.mention}")
            await send_bank_log(interaction.guild, f"💵 إضافة **{amt:,} SR** إلى {self.target.mention} بواسطة {interaction.user.mention}")
        else:
            acc["balance"] = max(0, safe_int(acc.get("balance"), 0) - amt)
            add_tx(acc, f"سحب -{amt:,} SR")
            await safe_dm(self.target, f"عزيزي العميل، تم سحب مبلغ SAR ({amt:,}) من حسابكم، رصيدكم الحالي هو SAR ({acc['balance']:,}).\n{self.target.mention}")
            await send_bank_log(interaction.guild, f"➖ سحب **{amt:,} SR** من {self.target.mention} بواسطة {interaction.user.mention}")
        save_data(DB)
        await interaction.response.send_message(f"✅ الرصيد الحالي لـ {self.target.mention}: **{acc['balance']:,} SR**.", ephemeral=True)


class SalaryRoleModal(discord.ui.Modal, title="تحديد قيمة الراتب"):
    amount_in = discord.ui.TextInput(label="مبلغ الراتب (SR)", required=True, max_length=10)
    interval_in = discord.ui.TextInput(label="المدة بالدقائق (مثال: 60)", required=True, max_length=5, default="60")

    def __init__(self, role: discord.Role):
        super().__init__()
        self.role = role

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        amt = safe_int(self.amount_in.value, 0)
        mins = safe_int(self.interval_in.value, 0)
        if amt <= 0 or mins <= 0:
            await interaction.response.send_message("❌ قيم غير صحيحة.", ephemeral=True)
            return
        gdb = get_guild_db(interaction.guild.id)
        salaries = gdb["salaries"]
        rid = str(self.role.id)
        if rid not in salaries and len(salaries) >= MAX_SALARY_ROLES:
            await interaction.response.send_message(f"❌ الحد الأقصى للرواتب {MAX_SALARY_ROLES} رتبة.", ephemeral=True)
            return
        salaries[rid] = {"amount": amt, "interval_min": mins, "last_paid": time.time()}
        save_data(DB)
        await interaction.response.send_message(f"✅ تم حفظ راتب {self.role.mention}: **{amt:,} SR** كل **{mins}** دقيقة.", ephemeral=True)


class TransferModal(discord.ui.Modal, title="تحويل بنكي"):
    amount_in = discord.ui.TextInput(label="المبلغ (SR)", required=True, max_length=12)

    def __init__(self, receiver: discord.Member):
        super().__init__()
        self.receiver = receiver

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        amt = safe_int(self.amount_in.value, 0)
        if amt <= 0:
            await interaction.response.send_message("❌ مبلغ غير صحيح.", ephemeral=True)
            return
        sender = get_bank_account(interaction.guild.id, interaction.user.id)
        if sender.get("frozen") or safe_int(sender.get("balance"), 0) < amt:
            await interaction.response.send_message("❌ الرصيد غير كافٍ أو الخدمات موقوفة.", ephemeral=True)
            return
        recv = get_bank_account(interaction.guild.id, self.receiver.id)
        sender["balance"] -= amt
        recv["balance"] += amt
        dt_ar = arabic_datetime_now()
        add_tx(sender, f"تحويل إلى {self.receiver.display_name} -{amt:,} SR")
        add_tx(recv, f"تحويل من {interaction.user.display_name} +{amt:,} SR")
        save_data(DB)
        await safe_dm(self.receiver, f"حوالة داخلية واردة بـ {amt:,} SR\nلـ {short_account(sender)}\nاسم صاحب الحواله; {interaction.user.display_name}\n{dt_ar}\n{self.receiver.mention}")
        await safe_dm(interaction.user, f"حوالة محلية صادرة بـ {amt:,} SR\nمن {short_account(sender)}\nلـ : {self.receiver.display_name}\n{dt_ar}\n{interaction.user.mention}")
        await send_bank_log(interaction.guild, f"🏧 تحويل **{amt:,} SR** من {interaction.user.mention} إلى {self.receiver.mention}")
        await interaction.response.send_message(f"✅ تم تحويل **{amt:,} SR** إلى {self.receiver.mention}.", ephemeral=True)


class PhoneTopupModal(discord.ui.Modal, title="شحن رصيد STC"):
    amount_in = discord.ui.TextInput(label="المبلغ (SR)", required=True, max_length=10)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        amt = safe_int(self.amount_in.value, 0)
        if amt <= 0:
            await interaction.response.send_message("❌ مبلغ غير صحيح.", ephemeral=True)
            return
        acc = get_bank_account(interaction.guild.id, interaction.user.id)
        bal = safe_int(acc.get("balance"), 0)
        if acc.get("frozen") or bal < amt:
            await interaction.response.send_message("❌ الرصيد غير كافٍ أو الحساب موقوف.", ephemeral=True)
            return
        line = get_phone_line(interaction.guild.id, interaction.user.id)
        acc["balance"] = bal - amt
        line["credit"] = safe_int(line.get("credit"), 0) + amt
        add_tx(acc, f"شحن رصيد STC `{line['number']}` {amt:,} SR")
        save_data(DB)
        await send_bank_log(interaction.guild, f"⚡ شحن رصيد STC **{amt:,} SR** لـ {interaction.user.mention}")
        await interaction.response.send_message(f"✅ رصيد الجوال: **{line['credit']:,} SR** | رصيد البنك: **{acc['balance']:,} SR**.", ephemeral=True)


class SmsModal(discord.ui.Modal, title="إرسال رسالة نصية"):
    msg_in = discord.ui.TextInput(label="الرسالة", required=True, max_length=250, style=discord.TextStyle.paragraph)

    def __init__(self, target: discord.Member):
        super().__init__()
        self.target = target

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        line = get_phone_line(interaction.guild.id, interaction.user.id)
        if safe_int(line.get("credit"), 0) < SMS_COST_SR:
            await interaction.response.send_message(f"❌ رصيد الجوال أقل من {SMS_COST_SR} SR.", ephemeral=True)
            return
        line["credit"] -= SMS_COST_SR
        save_data(DB)
        txt = self.msg_in.value.strip()
        ok = await safe_dm(self.target, f"📩 من `{line['number']}` ({interaction.user.display_name}):\n{txt}\n{self.target.mention}")
        await send_sms_log(interaction.guild, interaction.user, line["number"], self.target, txt)
        await interaction.response.send_message("✅ تم الإرسال." if ok else "⚠️ الخاص مغلق.", ephemeral=True)


class BroadcastMessageModal(discord.ui.Modal, title="تحديد رسالة البرودكاست"):
    title_in = discord.ui.TextInput(label="العنوان", required=False, max_length=100)
    msg_in = discord.ui.TextInput(label="الرسالة", required=True, max_length=1500, style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        gdb = get_guild_db(interaction.guild.id)
        gdb["broadcast_title"] = self.title_in.value.strip() or "إعلان هام"
        gdb["broadcast_message"] = self.msg_in.value.strip()
        save_data(DB)
        if interaction.message:
            try:
                await interaction.message.edit(embed=build_broadcast_embed(interaction.guild))
            except discord.HTTPException:
                pass
        await interaction.response.send_message("✅ تم الحفظ.", ephemeral=True)


class AutoReplyRemoveView(discord.ui.View):
    def __init__(self, guild_id: int, replies: list[dict]):
        super().__init__(timeout=120)
        self.guild_id = guild_id
        options = [discord.SelectOption(label=f"{idx + 1}. {str(item.get('trigger', ''))[:45]}", value=str(idx)) for idx, item in enumerate(replies[:25])]
        sel = discord.ui.Select(placeholder="اختر الرد التلقائي لحذفه...", min_values=1, max_values=1, options=options)
        sel.callback = self._remove
        self.add_item(sel)

    async def _remove(self, interaction: discord.Interaction):
        gdb = get_guild_db(self.guild_id)
        replies = gdb.get("auto_replies", [])
        idx = safe_int(interaction.data["values"][0], -1)
        if 0 <= idx < len(replies):
            removed = replies.pop(idx)
            save_data(DB)
            await interaction.response.send_message(f"✅ تم حذف الرد: **`{removed.get('trigger')}`**.", ephemeral=True)


class RajhiUserPickView(discord.ui.View):
    def __init__(self, mode: str):
        super().__init__(timeout=120)
        self.mode = mode
        sel = discord.ui.UserSelect(placeholder="اختر العضو من السيرفر...", min_values=1, max_values=1)
        sel.callback = self._pick
        self.add_item(sel)

    async def _pick(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        m = interaction.guild.get_member(safe_int(interaction.data["values"][0], 0))
        if not isinstance(m, discord.Member) or m.bot:
            await interaction.response.send_message("❌ اختر عضواً حقيقياً.", ephemeral=True)
            return
        if self.mode in ("add", "sub"):
            await interaction.response.send_modal(BankMoneyModal(m, self.mode))
        elif self.mode == "freeze":
            acc = get_bank_account(interaction.guild.id, m.id)
            acc["frozen"] = True
            save_data(DB)
            await safe_dm(m, f"عزيزي العميل، نفيدكم بأنه تم تقييد بعض الخدمات المصرفية على حسابكم.\n{m.mention}")
            await interaction.response.send_message(f"✅ تم إيقاف خدمات {m.mention}.", ephemeral=True)
        elif self.mode == "unfreeze":
            acc = get_bank_account(interaction.guild.id, m.id)
            acc["frozen"] = False
            save_data(DB)
            await safe_dm(m, f"عزيزي العميل، تم رفع القيود عن حسابكم المصرفي.\n{m.mention}")
            await interaction.response.send_message(f"✅ تم رفع القيود عن {m.mention}.", ephemeral=True)
        elif self.mode == "violation":
            await interaction.response.send_modal(ViolationModal(m))


class SalaryRolePickView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        sel = discord.ui.RoleSelect(placeholder="اختر الرتبة لتحديد راتبها...", min_values=1, max_values=1)
        sel.callback = self._pick
        self.add_item(sel)

    async def _pick(self, interaction: discord.Interaction):
        if not interaction.guild:
            return
        r = interaction.guild.get_role(safe_int(interaction.data["values"][0], 0))
        if r:
            await interaction.response.send_modal(SalaryRoleModal(r))


class RajhiServicesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="خدمات مصرف الراجحي 🏦",
        custom_id="rajhi_services_v6",
        options=[
            discord.SelectOption(label="كشف رصيد و رقم الحساب", value="balance", emoji="📄"),
            discord.SelectOption(label="التحويل", value="transfer", emoji="🏧"),
            discord.SelectOption(label="طلب قرض", value="loan", emoji="🏦"),
            discord.SelectOption(label="تحديث القائمه", value="refresh", emoji="🔄"),
        ],
    )
    async def menu(self, interaction: discord.Interaction, select: discord.ui.Select):
        if not interaction.guild:
            return
        c = select.values[0]
        if c == "balance":
            acc = get_bank_account(interaction.guild.id, interaction.user.id)
            await interaction.response.send_message(f"📄 `{short_account(acc)}` | **{safe_int(acc.get('balance')):,} SR**", ephemeral=True)
        elif c == "transfer":
            v = discord.ui.View(timeout=90)
            sel = discord.ui.UserSelect(placeholder="اختر المستلم...", min_values=1, max_values=1)

            async def cb(inter: discord.Interaction):
                m = inter.guild.get_member(safe_int(inter.data["values"][0], 0)) if inter.guild else None
                if not m or m.bot or m.id == inter.user.id:
                    await inter.response.send_message("❌ اختيار غير صالح.", ephemeral=True)
                    return
                await inter.response.send_modal(TransferModal(m))

            sel.callback = cb
            v.add_item(sel)
            await interaction.response.send_message("اختر المستلم:", view=v, ephemeral=True)
        elif c == "loan":
            await interaction.response.send_modal(LoanRequestModal())
        elif c == "refresh":
            await interaction.response.send_message("✅ تم تحديث القائمة.", ephemeral=True)


class RajhiAdminView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="ادارهـ مـصـرف الراجحـي 🏦",
        custom_id="rajhi_admin_menu_v2",
        options=[
            discord.SelectOption(label="اضافة فلوس", value="add", emoji="💵"),
            discord.SelectOption(label="سحب فلوس", value="sub", emoji="➖"),
            discord.SelectOption(label="ايقاف خدمات", value="freeze", emoji="🚫"),
            discord.SelectOption(label="إعفاء ايقاف خدمات", value="unfreeze", emoji="🖨️"),
            discord.SelectOption(label="قيمه الرواتب", value="salary_set", emoji="💲"),
            discord.SelectOption(label="توزيع الرواتب", value="salary_pay", emoji="💸"),
            discord.SelectOption(label="كشف ايقاف خدمات", value="frozen_list", emoji="📄"),
            discord.SelectOption(label="تحديث القائمه", value="refresh", emoji="🔄"),
        ],
    )
    async def menu(self, interaction: discord.Interaction, select: discord.ui.Select):
        if not interaction.guild or not can_manage_bank(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        c = select.values[0]
        if c == "add":
            await interaction.response.send_message("اختر العضو:", view=RajhiUserPickView("add"), ephemeral=True)
        elif c == "sub":
            await interaction.response.send_message("اختر العضو:", view=RajhiUserPickView("sub"), ephemeral=True)
        elif c == "freeze":
            await interaction.response.send_message("اختر العضو:", view=RajhiUserPickView("freeze"), ephemeral=True)
        elif c == "unfreeze":
            await interaction.response.send_message("اختر العضو:", view=RajhiUserPickView("unfreeze"), ephemeral=True)
        elif c == "salary_set":
            await interaction.response.send_message("اختر الرتبة:", view=SalaryRolePickView(), ephemeral=True)
        elif c == "salary_pay":
            await interaction.response.defer(ephemeral=True)
            users_cnt, total_amt = await distribute_salaries_for_guild(interaction.guild, force_all=True)
            await interaction.followup.send(f"✅ تم توزيع **{total_amt:,} SR** لـ **{users_cnt}** مستفيد.", ephemeral=True)
        elif c == "frozen_list":
            await interaction.response.send_message(embed=build_frozen_report_embed(interaction.guild), ephemeral=True)
        elif c == "refresh":
            await interaction.response.send_message("✅ تم تحديث القائمة.", ephemeral=True)


class PaymentMenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="السداد والاعتراض والكشف...",
        custom_id="rajhi_pay_v6",
        options=[
            discord.SelectOption(label="سداد مخالفة", value="pay", emoji="🧾"),
            discord.SelectOption(label="اعتراض على مخالفة", value="objection", emoji="⚖️"),
            discord.SelectOption(label="كشف المخالفات", value="statement", emoji="📄"),
            discord.SelectOption(label="تحديث القائمه", value="refresh", emoji="🔄"),
        ],
    )
    async def menu(self, interaction: discord.Interaction, select: discord.ui.Select):
        c = select.values[0]
        if c == "pay":
            await interaction.response.send_modal(PayViolationModal())
        elif c == "objection":
            await interaction.response.send_modal(ObjectionModal())
        elif c == "statement":
            acc = get_bank_account(interaction.guild.id, interaction.user.id)
            unpaid = [v for v in acc.get("violations", []) if v.get("status") == "unpaid"]
            txt = "\n".join(f"• `{v['id']}` — {v['reason']} (**{safe_int(v.get('amount')):,} SR**)" for v in unpaid) or "لا توجد مخالفات"
            await interaction.response.send_message(f"📄 **مخالفاتك المستحقة:**\n{txt}", ephemeral=True)
        else:
            await interaction.response.send_message("✅ تم تحديث القائمة.", ephemeral=True)


class PhoneMenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="الجوال والرسائل...",
        custom_id="rajhi_phone_v6",
        options=[
            discord.SelectOption(label="رقمي ورصيدي", value="info", emoji="📱"),
            discord.SelectOption(label="شحن رصيد STC", value="topup", emoji="⚡"),
            discord.SelectOption(label="إرسال SMS", value="sms", emoji="✉️"),
            discord.SelectOption(label="تحديث القائمه", value="refresh", emoji="🔄"),
        ],
    )
    async def menu(self, interaction: discord.Interaction, select: discord.ui.Select):
        c = select.values[0]
        if c == "info":
            line = get_phone_line(interaction.guild.id, interaction.user.id)
            await interaction.response.send_message(f"📱 `{line['number']}` | **{safe_int(line.get('credit')):,} SR**", ephemeral=True)
        elif c == "topup":
            await interaction.response.send_modal(PhoneTopupModal())
        elif c == "sms":
            v = discord.ui.View(timeout=90)
            sel = discord.ui.UserSelect(placeholder="اختر المستلم...", min_values=1, max_values=1)

            async def cb(inter: discord.Interaction):
                m = inter.guild.get_member(safe_int(inter.data["values"][0], 0)) if inter.guild else None
                if not m or m.bot:
                    await inter.response.send_message("❌ اختيار غير صالح.", ephemeral=True)
                    return
                await inter.response.send_modal(SmsModal(m))

            sel.callback = cb
            v.add_item(sel)
            await interaction.response.send_message("اختر المستلم:", view=v, ephemeral=True)
        else:
            await interaction.response.send_message("✅ تم تحديث القائمة.", ephemeral=True)


class SecurityView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="تحكم بالحماية...",
        custom_id="rajhi_sec_v6",
        options=[
            discord.SelectOption(label="تفعيل كل الحماية", value="all_on", emoji="🟢"),
            discord.SelectOption(label="تعطيل كل الحماية", value="all_off", emoji="🔴"),
            discord.SelectOption(label="تبديل منع البوتات", value="antibot", emoji="🤖"),
            discord.SelectOption(label="تبديل منع الروابط", value="antilink", emoji="🔗"),
            discord.SelectOption(label="تبديل حماية السب", value="profanity_filter", emoji="🤬"),
            discord.SelectOption(label="تبديل سبام قوي", value="strong_spam", emoji="⚡"),
            discord.SelectOption(label="تبديل حماية الويب هوك", value="anti_webhook", emoji="🪝"),
            discord.SelectOption(label="تحديث القائمه", value="refresh", emoji="🔄"),
        ],
    )
    async def menu(self, interaction: discord.Interaction, select: discord.ui.Select):
        if not interaction.guild or not is_admin(interaction):
            await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
            return
        gdb = get_guild_db(interaction.guild.id)
        c = select.values[0]
        if c == "all_on":
            gdb["security"] = {k: True for k in DEFAULT_SECURITY}
        elif c == "all_off":
            gdb["security"] = dict(DEFAULT_SECURITY)
        elif c != "refresh":
            gdb["security"][c] = not bool(gdb["security"].get(c, False))
        save_data(DB)
        if interaction.message:
            try:
                await interaction.message.edit(embed=build_security_embed(interaction.guild), view=self)
            except discord.HTTPException:
                pass
        await interaction.response.send_message("✅ تم التحديث.", ephemeral=True)


class BroadcastView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        rs = discord.ui.RoleSelect(placeholder="الجميع (All) أو رتبة...", min_values=0, max_values=1)
        rs.callback = self._role
        self.add_item(rs)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_hidden_owner(interaction.user, interaction.guild):
            await interaction.response.send_message("❌ هذه اللوحة لمالك البوت فقط.", ephemeral=True)
            return False
        return True

    async def _role(self, i: discord.Interaction):
        vals = i.data.get("values", [])
        get_guild_db(i.guild.id)["broadcast_target_role_id"] = safe_int(vals[0], 0) if vals else 0
        save_data(DB)
        await i.response.send_message("✅ تم.", ephemeral=True)

    @discord.ui.button(label="تحديد رسالة البرودكاست", style=discord.ButtonStyle.secondary, emoji="📡", row=1)
    async def set_msg(self, i: discord.Interaction, b: discord.ui.Button):
        await i.response.send_modal(BroadcastMessageModal())

    @discord.ui.button(label="بدأ ارسال البرودكاست", style=discord.ButtonStyle.success, emoji="✅", row=2)
    async def send_bc(self, i: discord.Interaction, b: discord.ui.Button):
        gdb = get_guild_db(i.guild.id)
        txt = (gdb.get("broadcast_message") or "").strip()
        if not txt:
            await i.response.send_message("❌ حدد الرسالة أولاً.", ephemeral=True)
            return
        role = i.guild.get_role(safe_int(gdb.get("broadcast_target_role_id", 0), 0))
        await i.response.defer(ephemeral=True)
        ok = fail = 0
        for m in i.guild.members:
            if m.bot or (role and role not in m.roles):
                continue
            if await safe_dm(m, content=m.mention, embed=discord.Embed(title=gdb.get("broadcast_title") or "إعلان", description=txt, color=discord.Color.purple())):
                ok += 1
            else:
                fail += 1
        await i.followup.send(f"✅ تم: {ok} | ⚠️ فشل: {fail}", ephemeral=True)


def _sync_headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if BOT_SYNC_SECRET:
        headers["X-Bot-Secret"] = BOT_SYNC_SECRET
        headers["Authorization"] = f"Bearer {BOT_SYNC_SECRET}"
    return headers


async def _resolve_guild_channel(guild: discord.Guild, ch_id: int) -> Optional[discord.TextChannel]:
    if not ch_id:
        return None
    ch = guild.get_channel(ch_id)
    if isinstance(ch, discord.TextChannel):
        return ch
    try:
        fetched = await bot.fetch_channel(ch_id)
        if isinstance(fetched, discord.TextChannel):
            return fetched
    except Exception:
        pass
    return None


async def _execute_dashboard_command(item: dict) -> tuple[bool, str]:
    gid = safe_int(item.get("guild_id"), 0)
    cmd = str(item.get("command") or "").strip()
    data = item.get("data") or {}
    ch_id = safe_int(item.get("channel_id") or data.get("channel") or data.get("panel_channel"), 0)

    if cmd == "subscription_notify":
        uid = str(data.get("user_id") or "").strip()
        if uid:
            subs = load_subs()
            rec = subs.get(uid, {"user_id": uid, "username": f"User {uid}", "avatar": None, "in_guild": False, "is_admin": uid in ADMIN_IDS})
            prime_val = bool(data.get("prime", True))
            days_val = safe_int(data.get("days", 30), 30)
            rec["prime"] = prime_val
            rec["prime_expires_at"] = (datetime.now(timezone.utc) + timedelta(days=days_val)).isoformat() if prime_val and days_val > 0 else None
            subs[uid] = rec
            save_subs(subs)
        return True, "تم تحديث الاشتراك"

    guild = bot.get_guild(gid)
    if not guild:
        return False, f"البوت غير موجود في السيرفر {gid}"

    gdb = get_guild_db(guild.id)

    if cmd in ("verify_panel", "01_verify"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        role = guild.get_role(safe_int(data.get("role_id") or data.get("role"), 0))
        if not target_ch or not role:
            return False, "اختر الروم والرتبة للتفعيل"
        v = gdb["verify"]
        v["channel_id"], v["role_id"], v["enabled"] = target_ch.id, role.id, True
        msg = await target_ch.send(embed=discord.Embed(title="فعّل نفسك", description=f"اضغط {VERIFY_EMOJI}", color=discord.Color.teal()))
        await msg.add_reaction(VERIFY_EMOJI)
        v["message_id"] = msg.id
        save_data(DB)
        return True, f"تم نشر التفعيل في #{target_ch.name}"

    if cmd in ("optional_roles", "04_optional_roles"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم الرتب الاختيارية"
        roles = [safe_int(r, 0) for r in (data.get("roles") or []) if safe_int(r, 0)][:MAX_OPTIONAL_ROLES]
        gdb["optional_role_ids"] = list(dict.fromkeys(roles))
        save_data(DB)
        view = OptionalRolesView(guild)
        bot.add_view(view)
        await target_ch.send(embed=build_optional_roles_embed(guild), view=view)
        return True, f"تم نشر الرتب الاختيارية في #{target_ch.name}"

    if cmd in ("identity", "02_identity"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم الهوية أولاً"
        gdb["identity_channel_id"] = target_ch.id
        start_num = safe_int(data.get("start"), 0)
        if start_num > 0:
            gdb["id_counter"] = start_num
        roles = [safe_int(r, 0) for r in (data.get("roles") or []) if safe_int(r, 0)]
        if roles:
            gdb["identity_role_ids"] = roles[:MAX_IDENTITY_ROLES]
        save_data(DB)
        return True, f"تم حفظ الهوية في #{target_ch.name}"

    if cmd in ("welcome", "03_welcome"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم الترحيب أولاً"
        w = gdb["welcome"]
        w["enabled"] = True
        w["channel_id"] = target_ch.id
        if data.get("title"):
            w["title"] = str(data["title"]).strip()
        if data.get("message"):
            w["message"] = str(data["message"]).strip()
        if data.get("banner_url"):
            w["banner_url"] = str(data["banner_url"]).strip()
        if "dm_welcome" in data:
            w["dm_enabled"] = bool(data.get("dm_welcome"))
        roles = [safe_int(r, 0) for r in (data.get("roles") or []) if safe_int(r, 0)]
        if roles:
            w["role_id"] = roles[0]
        save_data(DB)
        return True, f"تم حفظ الترحيب في #{target_ch.name}"

    if cmd in ("autoreply", "12_add_autoreply"):
        trig = str(data.get("trigger") or "").strip()
        resp = str(data.get("response") or "").strip()
        role_id = safe_int(data.get("reply_role"), 0)
        exact = bool(data.get("exact_match", False))
        if not trig or not resp:
            return False, "أدخل الكلمة والرد"
        gdb.setdefault("auto_replies", []).append({"trigger": trig, "response": resp, "role_id": role_id, "exact": exact})
        save_data(DB)
        return True, f"تم إضافة الرد التلقائي: {trig}"

    if cmd in ("remove_autoreply", "13_remove_autoreply"):
        trig = str(data.get("trigger") or "").strip().lower()
        replies = gdb.get("auto_replies", [])
        before = len(replies)
        gdb["auto_replies"] = [r for r in replies if str(r.get("trigger", "")).strip().lower() != trig]
        save_data(DB)
        return True, f"تم حذف {before - len(gdb['auto_replies'])} رد تلقائي"

    if cmd in ("ticket_panel", "05_ticket_panel"):
        cat_id = safe_int(data.get("category"), 0)
        cat = guild.get_channel(cat_id)
        if isinstance(cat, discord.CategoryChannel):
            gdb["ticket_category_id"] = cat.id
        role_id = safe_int(data.get("admin_role"), 0)
        if role_id:
            gdb["ticket_support_role_id"] = role_id
        log_id = safe_int(data.get("log_channel"), 0)
        if log_id:
            gdb["ticket_log_channel_id"] = log_id
        if data.get("welcome_msg"):
            gdb["ticket_message"] = str(data["welcome_msg"]).strip()
        depts = [str(d).strip() for d in (data.get("departments") or []) if str(d).strip()][:MAX_TICKET_OPTIONS]
        if depts:
            gdb["ticket_options"] = [{"label": d, "emoji": None} for d in depts]
        target_ch = await _resolve_guild_channel(guild, ch_id or log_id)
        save_data(DB)
        if target_ch:
            view = TicketSelectView(extract_ticket_options(gdb))
            bot.add_view(view)
            sent = await target_ch.send(embed=build_ticket_panel_embed(guild), view=view)
            gdb["ticket_panel_channel_id"] = target_ch.id
            gdb["ticket_panel_message_id"] = sent.id
            save_data(DB)
            return True, f"تم نشر لوحة التذاكر في #{target_ch.name}"
        return True, "تم حفظ إعدادات التذاكر"

    if cmd in ("bank_panel", "06_bank_panel"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم خدمات البنك"
        loan_ch = safe_int(data.get("loan_review_channel"), 0)
        log_ch = safe_int(data.get("bank_log_channel"), 0)
        if loan_ch:
            gdb["loan_review_channel_id"] = loan_ch
        if log_ch:
            gdb["bank_log_channel_id"] = log_ch
        roles = [safe_int(r, 0) for r in (data.get("admin_roles") or []) if safe_int(r, 0)][:MAX_BANK_ADMIN_ROLES]
        if roles:
            gdb["bank_admin_role_ids"] = list(dict.fromkeys(roles))
        save_data(DB)
        await target_ch.send(embed=build_rajhi_embed(), view=RajhiServicesView())
        return True, f"تم نشر لوحة البنك في #{target_ch.name}"

    if cmd in ("bank_admin_panel", "07_bank_admin_panel"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم إدارة البنك"
        roles = [safe_int(r, 0) for r in (data.get("admin_roles") or []) if safe_int(r, 0)][:MAX_BANK_ADMIN_ROLES]
        if roles:
            gdb["bank_admin_role_ids"] = roles
            save_data(DB)
        await target_ch.send(embed=build_rajhi_admin_embed(guild), view=RajhiAdminView())
        return True, f"تم نشر لوحة إدارة البنك في #{target_ch.name}"

    if cmd in ("interior_panel", "08_violation"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم شؤون الداخلية"
        roles = [safe_int(r, 0) for r in (data.get("officer_roles") or []) if safe_int(r, 0)][:MAX_VIOLATION_ROLES]
        if roles:
            gdb["violation_recorder_role_ids"] = roles
            save_data(DB)
        await target_ch.send("🚨 اختر العضو لرصد المخالفة:", view=RajhiUserPickView("violation"))
        return True, f"تم نشر لوحة المخالفات في #{target_ch.name}"

    if cmd in ("payment_panel", "09_payment_panel"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم السداد"
        await target_ch.send(embed=build_payment_embed(), view=PaymentMenuView())
        return True, f"تم نشر لوحة السداد في #{target_ch.name}"

    if cmd in ("phone_panel", "10_phone_panel"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم الجوال"
        await target_ch.send(embed=build_phone_embed(), view=PhoneMenuView())
        return True, f"تم نشر لوحة الجوال في #{target_ch.name}"

    if cmd in ("security_panel", "11_security_panel"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم الحماية"
        await target_ch.send(embed=build_security_embed(guild), view=SecurityView())
        return True, f"تم نشر لوحة الحماية في #{target_ch.name}"

    if cmd in ("giveaway", "14_giveaway"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر روم القيفأوي"
        prize = str(data.get("prize") or "جائزة").strip()
        secs = parse_duration_seconds(str(data.get("duration") or "1h"))
        if not secs:
            return False, "مدة القيفأوي غير صحيحة"
        winners = max(1, min(20, safe_int(data.get("winners"), 1)))
        gw_id = f"GW{random.randint(100000, 999999)}"
        gw = {
            "id": gw_id, "guild_id": guild.id, "channel_id": target_ch.id, "message_id": 0,
            "host_id": safe_int(data.get("host_id"), guild.owner_id or 0), "prize": prize,
            "winners_count": winners, "required_role_id": safe_int(data.get("required_role"), 0),
            "min_messages": max(0, safe_int(data.get("min_messages"), 0)),
            "banner_url": str(data.get("banner_url") or "").strip(),
            "end_ts": time.time() + secs, "entries": [], "winners": [], "ended": False,
        }
        view = GiveawayView(gw_id, entries_count=0, ended=False)
        bot.add_view(view)
        sent = await target_ch.send(embed=build_giveaway_embed(guild, gw), view=view)
        gw["message_id"] = sent.id
        gdb.setdefault("giveaways", {})[gw_id] = gw
        save_data(DB)
        return True, f"تم إطلاق القيفأوي {gw_id}"

    if cmd in ("announce_panel", "15_announce_panel"):
        panel_ch = await _resolve_guild_channel(guild, ch_id)
        post_ch = await _resolve_guild_channel(guild, safe_int(data.get("post_channel"), 0))
        if post_ch:
            gdb["announce_channel_id"] = post_ch.id
            save_data(DB)
        if not panel_ch:
            return False, "اختر روم إرسال بانل الإعلانات"
        await panel_ch.send(embed=build_announce_panel_embed(guild), view=AnnouncementPanelView())
        return True, f"تم نشر لوحة الإعلانات في #{panel_ch.name}"

    if cmd in ("clear", "16_clear"):
        target_ch = await _resolve_guild_channel(guild, ch_id)
        if not target_ch:
            return False, "اختر الروم"
        amt = max(1, min(100, safe_int(data.get("amount"), 10)))
        deleted = await target_ch.purge(limit=amt)
        return True, f"تم حذف {len(deleted)} رسالة"

    if cmd in ("logs", "17_logs"):
        for k, dk in (
            ("violation_log_channel_id", "violation_log"),
            ("payment_log_channel_id", "payment_log"),
            ("sms_log_channel_id", "sms_log"),
            ("violation_objection_channel_id", "objection_channel"),
        ):
            val = safe_int(data.get(dk), 0)
            if val:
                gdb[k] = val
        save_data(DB)
        return True, "تم حفظ رومات اللوق"

    return False, f"أمر غير معروف: {cmd}"


async def dashboard_sync_loop(client: commands.Bot):
    await client.wait_until_ready()
    if not DASHBOARD_BACKEND_URL:
        return
    print(f"[dashboard_sync_loop] Connected to {DASHBOARD_BACKEND_URL}")
    async with httpx.AsyncClient(timeout=15.0) as http:
        while not client.is_closed():
            try:
                total_members = sum(g.member_count or 0 for g in client.guilds)
                await http.post(
                    f"{DASHBOARD_BACKEND_URL}/api/bot/stats",
                    headers=_sync_headers(),
                    json={
                        "bot_name": client.user.name if client.user else BOT_BRAND,
                        "bot_tier": BOT_TIER,
                        "guilds_count": len(client.guilds),
                        "members_count": total_members,
                    },
                )
                res = await http.get(f"{DASHBOARD_BACKEND_URL}/api/bot/poll?tier={BOT_TIER}", headers=_sync_headers())
                if res.status_code == 200:
                    commands_list = (res.json() or {}).get("commands") or []
                    acked_ids = []
                    for item in commands_list:
                        cid = str(item.get("id") or "")
                        if not cid:
                            continue
                        try:
                            ok, msg = await _execute_dashboard_command(item)
                        except Exception as exc:
                            ok, msg = False, str(exc)
                        acked_ids.append(cid)
                        try:
                            await http.post(
                                f"{DASHBOARD_BACKEND_URL}/api/bot/respond",
                                headers=_sync_headers(),
                                json={"command_id": cid, "guild_id": str(item.get("guild_id") or ""), "command": str(item.get("command") or ""), "ok": ok, "message": msg},
                            )
                        except Exception:
                            pass
                    if acked_ids:
                        await http.post(f"{DASHBOARD_BACKEND_URL}/api/bot/ack", headers=_sync_headers(), json={"ids": acked_ids})
            except Exception as exc:
                print(f"[dashboard_sync_loop] error: {exc}")
            await asyncio.sleep(3)


class BotClient(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(RajhiServicesView())
        self.add_view(RajhiAdminView())
        self.add_view(PaymentMenuView())
        self.add_view(PhoneMenuView())
        self.add_view(SecurityView())
        self.add_view(TicketActionView())
        self.add_view(AnnouncementPanelView())
        self.add_view(BotIssuesPanelView())
        self.add_view(SuggestionsPanelView())
        for gid_str, gdb in DB.items():
            if isinstance(gdb, dict):
                guild = self.get_guild(safe_int(gid_str, 0))
                if guild and gdb.get("optional_role_ids"):
                    self.add_view(OptionalRolesView(guild))
                self.add_view(TicketSelectView(extract_ticket_options(gdb)))
                gws = gdb.get("giveaways") or {}
                if isinstance(gws, dict):
                    for gw_id, gw in gws.items():
                        if isinstance(gw, dict):
                            self.add_view(GiveawayView(str(gw_id), entries_count=len(gw.get("entries") or []), ended=bool(gw.get("ended", False))))
        self.salary_loop.start()
        self.stats_loop.start()
        self.giveaway_loop.start()
        self.loop.create_task(dashboard_sync_loop(self))

    @tasks.loop(minutes=1)
    async def salary_loop(self):
        for g in self.guilds:
            try:
                await distribute_salaries_for_guild(g, force_all=False)
            except Exception:
                pass

    @salary_loop.before_loop
    async def before_salary_loop(self):
        await self.wait_until_ready()

    @tasks.loop(seconds=5)
    async def stats_loop(self):
        for g in self.guilds:
            try:
                await update_live_stats_for_guild(g, create_if_missing=False)
            except Exception:
                pass

    @stats_loop.before_loop
    async def before_stats_loop(self):
        await self.wait_until_ready()

    @tasks.loop(seconds=5)
    async def giveaway_loop(self):
        now_ts = time.time()
        for g in self.guilds:
            gws = get_guild_db(g.id).get("giveaways") or {}
            if not isinstance(gws, dict):
                continue
            for gw_id, gw in list(gws.items()):
                if not isinstance(gw, dict) or gw.get("ended"):
                    continue
                if now_ts >= float(gw.get("end_ts", 0) or 0):
                    try:
                        await finish_giveaway(g, gw)
                    except Exception:
                        pass
                else:
                    ch = g.get_channel(safe_int(gw.get("channel_id", 0), 0))
                    if isinstance(ch, (discord.TextChannel, discord.Thread)):
                        try:
                            msg = await ch.fetch_message(safe_int(gw.get("message_id", 0), 0))
                            await msg.edit(
                                embed=build_giveaway_embed(g, gw),
                                view=GiveawayView(str(gw_id), entries_count=len(gw.get("entries") or []), ended=False),
                            )
                        except discord.HTTPException:
                            pass

    @giveaway_loop.before_loop
    async def before_giveaway_loop(self):
        await self.wait_until_ready()


bot = BotClient()
RECENT_MESSAGES: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=6))


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    msg = "❌ تحتاج صلاحية Administrator." if isinstance(error, app_commands.MissingPermissions) else f"❌ خطأ: `{error}`"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


@bot.command(name="aurina_secret", aliases=["owner_panel", "bot_audit"])
async def cmd_aurina_secret(ctx: commands.Context):
    if not is_hidden_owner(ctx.author, ctx.guild):
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    emb, _ = build_owner_panel_embed(page=0)
    await ctx.channel.send(embed=emb, view=OwnerPanelView(owner_id=ctx.author.id, page=0))


@bot.command(name="bc_secret", aliases=["broadcast_secret", "aurina_bc"])
async def cmd_bc_secret(ctx: commands.Context, dm: str = ""):
    if not is_hidden_owner(ctx.author, ctx.guild) or not ctx.guild:
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    emb = build_broadcast_embed(ctx.guild)
    view = BroadcastView(ctx.guild)
    if dm.lower() in ("dm", "خاص", "private"):
        try:
            await ctx.author.send(embed=emb, view=view)
            return
        except discord.HTTPException:
            pass
    if isinstance(ctx.channel, (discord.TextChannel, discord.Thread)):
        await ctx.channel.send(embed=emb, view=view)


@bot.command(name="stats_secret", aliases=["aurina_stats", "botstats"])
async def cmd_stats_secret(ctx: commands.Context):
    if not is_hidden_owner(ctx.author, ctx.guild) or not ctx.guild:
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    if not isinstance(ctx.channel, (discord.TextChannel, discord.Thread)):
        return
    gdb = get_guild_db(ctx.guild.id)
    gdb["stats_channel_id"] = 0
    gdb["stats_message_id"] = 0
    save_data(DB)
    await update_live_stats_for_guild(ctx.guild, target_channel=ctx.channel, create_if_missing=True)


@bot.command(name="issues_panel", aliases=["bot_issues_panel", "issues_secret"])
async def cmd_issues_panel(ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
    if not ctx.guild:
        return
    if not (is_hidden_owner(ctx.author, ctx.guild) or (isinstance(ctx.author, discord.Member) and ctx.author.guild_permissions.administrator)):
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    target = channel or ctx.channel
    if isinstance(target, (discord.TextChannel, discord.Thread)):
        get_guild_db(ctx.guild.id)["issue_channel_id"] = target.id
        save_data(DB)
        await ctx.channel.send(embed=build_issues_panel_embed(ctx.guild), view=BotIssuesPanelView())


@bot.command(name="suggestions_panel", aliases=["bot_suggestions_panel", "suggestions_secret"])
async def cmd_suggestions_panel(ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
    if not ctx.guild:
        return
    if not (is_hidden_owner(ctx.author, ctx.guild) or (isinstance(ctx.author, discord.Member) and ctx.author.guild_permissions.administrator)):
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    target = channel or ctx.channel
    if isinstance(target, (discord.TextChannel, discord.Thread)):
        get_guild_db(ctx.guild.id)["suggestion_channel_id"] = target.id
        save_data(DB)
        await ctx.channel.send(embed=build_suggestions_panel_embed(ctx.guild), view=SuggestionsPanelView())


@bot.event
async def on_member_join(member: discord.Member):
    gdb = get_guild_db(member.guild.id)
    if member.bot and gdb.get("security", {}).get("antibot", False):
        if not await is_bot_added_by_privileged_user(member.guild, member):
            try:
                await member.ban(reason="حماية منع البوتات (إضافة غير موثوقة)")
            except discord.HTTPException:
                pass
            return
    w = gdb.get("welcome", {})
    if not w.get("enabled"):
        return
    role = member.guild.get_role(safe_int(w.get("role_id"), 0))
    if role:
        try:
            await member.add_roles(role, reason="رتبة ترحيب تلقائية")
        except discord.HTTPException:
            pass
    emb = discord.Embed(
        title=format_welcome_text(str(w.get("title") or "أهلاً بك في {server} 🎉"), member),
        description=format_welcome_text(str(w.get("message") or "حياك الله {user}"), member),
        color=discord.Color.teal(),
    )
    emb.set_thumbnail(url=member.display_avatar.url)
    banner_url = str(w.get("banner_url") or "").strip()
    if banner_url.startswith(("http://", "https://")):
        emb.set_image(url=banner_url)
    ch = member.guild.get_channel(safe_int(w.get("channel_id"), 0))
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            await ch.send(content=member.mention, embed=emb)
        except discord.HTTPException:
            pass
    if w.get("dm_enabled", True):
        await safe_dm(member, content=member.mention, embed=emb)


@bot.event
async def on_member_remove(member: discord.Member):
    released = release_claimed_identities_for_user(member.guild.id, member.id)
    if not released:
        return
    ch = member.guild.get_channel(safe_int(get_guild_db(member.guild.id).get("identity_channel_id", 0), 0))
    if isinstance(ch, (discord.TextChannel, discord.Thread)):
        try:
            await ch.send(f"🔓 تم تحرير الهوية {'، '.join(f'`{n}`' for n in released)} بعد خروج `{member.display_name}`.")
        except discord.HTTPException:
            pass


@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if not payload.guild_id or payload.user_id == (bot.user.id if bot.user else 0) or str(payload.emoji) != VERIFY_EMOJI:
        return
    v = get_guild_db(payload.guild_id).get("verify", {})
    if not v.get("enabled") or payload.message_id != safe_int(v.get("message_id"), 0):
        return
    guild = bot.get_guild(payload.guild_id)
    if not guild:
        return
    member = guild.get_member(payload.user_id)
    role = guild.get_role(safe_int(v.get("role_id"), 0))
    if member and role and not member.bot:
        try:
            await member.add_roles(role, reason="تفعيل ذاتي")
        except discord.HTTPException:
            pass


@bot.event
async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
    guild = channel.guild
    sec = get_guild_db(guild.id).get("security", DEFAULT_SECURITY)
    if not sec.get("no_channel_delete", False) or not guild.me or not guild.me.guild_permissions.view_audit_log:
        return
    try:
        async for entry in guild.audit_logs(limit=4, action=discord.AuditLogAction.channel_delete):
            if entry.target and entry.target.id == channel.id and entry.user:
                member = guild.get_member(entry.user.id)
                if member and not member.bot and not is_security_exempt_member(member, guild):
                    await send_bank_log(guild, f"🛡️ تنبيه أمني: تم حذف الروم `{channel.name}` بواسطة {member.mention}")
                break
    except discord.HTTPException:
        pass


@bot.event
async def on_guild_channel_update(before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
    if before.name == after.name:
        return
    guild = after.guild
    sec = get_guild_db(guild.id).get("security", DEFAULT_SECURITY)
    if not sec.get("no_channel_rename", False) or not guild.me or not guild.me.guild_permissions.view_audit_log:
        return
    try:
        async for entry in guild.audit_logs(limit=4, action=discord.AuditLogAction.channel_update):
            if entry.target and entry.target.id == after.id and entry.user:
                member = guild.get_member(entry.user.id)
                if member and not member.bot and not is_security_exempt_member(member, guild):
                    try:
                        await after.edit(name=before.name, reason="حماية منع تغيير أسماء الرومات")
                    except discord.HTTPException:
                        pass
                break
    except discord.HTTPException:
        pass


@bot.event
async def on_guild_role_delete(role: discord.Role):
    guild = role.guild
    sec = get_guild_db(guild.id).get("security", DEFAULT_SECURITY)
    if not sec.get("no_role_delete", False) or not guild.me or not guild.me.guild_permissions.view_audit_log:
        return
    try:
        async for entry in guild.audit_logs(limit=4, action=discord.AuditLogAction.role_delete):
            if entry.target and entry.target.id == role.id and entry.user:
                member = guild.get_member(entry.user.id)
                if member and not member.bot and not is_security_exempt_member(member, guild):
                    await send_bank_log(guild, f"🛡️ تنبيه أمني: تم حذف الرتبة `{role.name}` بواسطة {member.mention}")
                break
    except discord.HTTPException:
        pass


@bot.event
async def on_webhooks_update(channel: discord.abc.GuildChannel):
    guild = channel.guild
    sec = get_guild_db(guild.id).get("security", DEFAULT_SECURITY)
    if not sec.get("anti_webhook", False) or not guild.me or not guild.me.guild_permissions.manage_webhooks:
        return
    try:
        hooks = await guild.webhooks()
        for h in hooks:
            if h.channel_id == channel.id and h.user:
                member = guild.get_member(h.user.id)
                if not member or not is_security_exempt_member(member, guild):
                    await h.delete(reason="حماية الويب هوك")
    except discord.HTTPException:
        pass


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        await bot.process_commands(message)
        return
    gdb = get_guild_db(message.guild.id)
    ukey = str(message.author.id)
    gdb["user_msg_counts"][ukey] = safe_int(gdb["user_msg_counts"].get(ukey, 0), 0) + 1

    if safe_int(gdb.get("identity_channel_id", 0), 0) == message.channel.id and isinstance(message.author, discord.Member):
        raw_name = message.content.strip()
        try:
            await message.add_reaction("⏳")
        except discord.HTTPException:
            pass
        roblox_user = await verify_roblox_username(raw_name)
        if not roblox_user:
            try:
                if bot.user:
                    await message.remove_reaction("⏳", bot.user)
                await message.add_reaction("❌")
            except discord.HTTPException:
                pass
            await message.reply(f"❌ الاسم غلط يا {message.author.mention}! يجب إدخال يوزر **Roblox** صحيح.", mention_author=False)
            return

        verified_name = str(roblox_user.get("name") or raw_name)
        key_name = verified_name.lower()
        claimed = gdb.setdefault("claimed_identities", {})
        existing = claimed.get(key_name)
        if isinstance(existing, dict):
            owner_uid = safe_int(existing.get("user_id", 0), 0)
            if owner_uid and message.guild.get_member(owner_uid) is not None:
                try:
                    if bot.user:
                        await message.remove_reaction("⏳", bot.user)
                    await message.add_reaction("❌")
                except discord.HTTPException:
                    pass
                await message.reply(f"❌ يوزر **`{verified_name}`** محجوز مسبقاً بواسطة <@{owner_uid}>.", mention_author=False)
                return

        num = safe_int(gdb.get("id_counter", 1000), 1000)
        gdb["id_counter"] = num + 1
        nick = f"{num} | {verified_name}"[:32]
        claimed[key_name] = {"user_id": message.author.id, "username": verified_name, "nick": nick}
        logs = gdb.setdefault("identity_logs", [])
        logs.append({"user_id": message.author.id, "username": verified_name, "ts": time.time()})
        gdb["identity_logs"] = logs[-2000:]
        save_data(DB)

        try:
            await message.author.edit(nick=nick, reason="تفعيل الهوية عبر روبلوكس")
        except discord.HTTPException:
            pass
        for rid in [safe_int(x, 0) for x in gdb.get("identity_role_ids", [])[:MAX_IDENTITY_ROLES] if x]:
            r = message.guild.get_role(rid)
            if r:
                try:
                    await message.author.add_roles(r, reason="رتب الهوية التلقائية")
                except discord.HTTPException:
                    pass
        try:
            if bot.user:
                await message.remove_reaction("⏳", bot.user)
            await message.add_reaction("✅")
        except discord.HTTPException:
            pass
        await message.reply(f"✅ تم اعتماد هويتك: **`{nick}`** {message.author.mention}", mention_author=False)
        return

    sec = gdb.get("security", DEFAULT_SECURITY)
    member = message.author if isinstance(message.author, discord.Member) else None
    if not is_security_exempt_member(member, message.guild):
        if sec.get("profanity_filter", False) and contains_profanity(message.content):
            try:
                await message.delete()
                if member:
                    await member.timeout(discord.utils.utcnow() + timedelta(minutes=5), reason="مخالفة السب")
            except discord.HTTPException:
                pass
            return
        if sec.get("antilink", False) and URL_PATTERN.search(message.content):
            try:
                await message.delete()
                if isinstance(message.channel, (discord.TextChannel, discord.Thread)):
                    await message.channel.send(f"⚠️ {message.author.mention} الروابط مسموحة للإدارة فقط في هذا الروم.", delete_after=5)
            except discord.HTTPException:
                pass
            return
        if sec.get("strong_spam", False) and member:
            now = time.monotonic()
            hist = RECENT_MESSAGES[(message.guild.id, member.id)]
            hist.append(now)
            if sum(1 for t in hist if now - t <= 5) >= 6:
                hist.clear()
                try:
                    await member.timeout(discord.utils.utcnow() + timedelta(minutes=5), reason="سبام")
                except discord.HTTPException:
                    pass
                return

    if member and not message.content.startswith("!"):
        content_low = message.content.strip().lower()
        member_role_ids = {r.id for r in member.roles}
        for item in gdb.get("auto_replies", []):
            req_role = safe_int(item.get("role_id", 0), 0)
            if req_role and req_role not in member_role_ids:
                continue
            trig = str(item.get("trigger", "")).strip().lower()
            if not trig:
                continue
            matched = (content_low == trig) if item.get("exact", False) else (trig in content_low)
            if matched:
                try:
                    await message.channel.send(format_welcome_text(str(item.get("response", "")), member))
                except discord.HTTPException:
                    pass
                break

    await bot.process_commands(message)


@bot.event
async def on_ready():
    if SYNC_GUILD_ID:
        g = discord.Object(id=SYNC_GUILD_ID)
        bot.tree.clear_commands(guild=g)
        bot.tree.copy_global_to(guild=g)
        await bot.tree.sync(guild=g)
    else:
        await bot.tree.sync()
    for g in bot.guilds:
        try:
            await update_live_stats_for_guild(g, create_if_missing=False)
        except Exception:
            pass
    print(f"✅ Ready: {bot.user}")


# 1. التفعيل
@bot.tree.command(name="01_verify", description="نشر رسالة التفعيل الذاتي عبر رياكشن ✅")
@app_commands.describe(channel="روم نشر رسالة التفعيل", role="الرتبة التي تُمنح بعد التفعيل")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_01_verify(i: discord.Interaction, channel: discord.TextChannel, role: discord.Role):
    v = get_guild_db(i.guild.id)["verify"]
    v["channel_id"], v["role_id"], v["enabled"] = channel.id, role.id, True
    msg = await channel.send(embed=discord.Embed(title="فعّل نفسك", description=f"اضغط {VERIFY_EMOJI}", color=discord.Color.teal()))
    await msg.add_reaction(VERIFY_EMOJI)
    v["message_id"] = msg.id
    save_data(DB)
    await i.response.send_message("✅ تم النشر.", ephemeral=True)


# 2. الهوية
@bot.tree.command(name="02_identity", description="تحديد روم الهوية وبداية الترقيم ورتب التفعيل التلقائية")
@app_commands.describe(
    channel="روم تفعيل الهوية عبر Roblox",
    start_number="رقم بداية الهوية (مثال: 1000)",
    role_1="الرتبة التلقائية الأولى",
    role_2="رتبة تلقائية إضافية (اختياري)",
    role_3="رتبة تلقائية إضافية (اختياري)",
    role_4="رتبة تلقائية إضافية (اختياري)",
    role_5="رتبة تلقائية إضافية (اختياري)",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_02_identity(
    i: discord.Interaction,
    channel: discord.TextChannel,
    start_number: int,
    role_1: discord.Role,
    role_2: Optional[discord.Role] = None,
    role_3: Optional[discord.Role] = None,
    role_4: Optional[discord.Role] = None,
    role_5: Optional[discord.Role] = None,
):
    roles = [r.id for r in (role_1, role_2, role_3, role_4, role_5) if r]
    gdb = get_guild_db(i.guild.id)
    gdb["identity_channel_id"] = channel.id
    gdb["id_counter"] = max(1, safe_int(start_number, 1000))
    gdb["identity_role_ids"] = roles[:MAX_IDENTITY_ROLES]
    save_data(DB)
    await i.response.send_message(f"✅ تم حفظ الهوية في {channel.mention}.", ephemeral=True)


# 3. الترحيب
@bot.tree.command(name="03_welcome", description="إعداد رسالة الترحيب والرتبة التلقائية والخاص")
@app_commands.describe(
    channel="روم إرسال الترحيب",
    title="عنوان رسالة الترحيب",
    message="نص رسالة الترحيب",
    role="رتبة ترحيب تلقائية (اختياري)",
    banner_url="رابط صورة بنر الترحيب (اختياري)",
    dm_welcome="إرسال رسالة ترحيب في الخاص",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_03_welcome(
    i: discord.Interaction,
    channel: discord.TextChannel,
    title: str = "أهلاً بك في {server} 🎉",
    message: str = "حياك الله {user}",
    role: Optional[discord.Role] = None,
    banner_url: str = "",
    dm_welcome: bool = True,
):
    w = get_guild_db(i.guild.id)["welcome"]
    w.update({"enabled": True, "channel_id": channel.id, "role_id": role.id if role else 0, "title": title.strip(), "message": message.strip(), "banner_url": banner_url.strip(), "dm_enabled": bool(dm_welcome)})
    save_data(DB)
    await i.response.send_message("✅ تم تفعيل الترحيب.", ephemeral=True)


# 4. الرتب الاختيارية
@bot.tree.command(name="04_optional_roles", description="نشر لوحة الرتب الاختيارية (حتى 8 رتب)")
@app_commands.describe(
    channel="روم نشر لوحة الرتب الاختيارية",
    role_1="الرتبة الاختيارية الأولى",
    role_2="رتبة اختيارية إضافية (اختياري)",
    role_3="رتبة اختيارية إضافية (اختياري)",
    role_4="رتبة اختيارية إضافية (اختياري)",
    role_5="رتبة اختيارية إضافية (اختياري)",
    role_6="رتبة اختيارية إضافية (اختياري)",
    role_7="رتبة اختيارية إضافية (اختياري)",
    role_8="رتبة اختيارية إضافية (اختياري)",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_04_optional_roles(
    i: discord.Interaction,
    channel: discord.TextChannel,
    role_1: discord.Role,
    role_2: Optional[discord.Role] = None,
    role_3: Optional[discord.Role] = None,
    role_4: Optional[discord.Role] = None,
    role_5: Optional[discord.Role] = None,
    role_6: Optional[discord.Role] = None,
    role_7: Optional[discord.Role] = None,
    role_8: Optional[discord.Role] = None,
):
    roles = [r.id for r in (role_1, role_2, role_3, role_4, role_5, role_6, role_7, role_8) if r][:MAX_OPTIONAL_ROLES]
    gdb = get_guild_db(i.guild.id)
    gdb["optional_role_ids"] = list(dict.fromkeys(roles))
    save_data(DB)
    view = OptionalRolesView(i.guild)
    bot.add_view(view)
    await channel.send(embed=build_optional_roles_embed(i.guild), view=view)
    await i.response.send_message(f"✅ تم نشر الرتب الاختيارية ({len(gdb['optional_role_ids'])}/8).", ephemeral=True)


# 5. التكت
@bot.tree.command(name="05_ticket_panel", description="نشر لوحة التذاكر الفاخرة مع حفظ المحادثات في اللوق")
@app_commands.describe(
    category="كاتيقوري إنشاء التذاكر",
    support_role="رتبة الإدارة المسؤولة عن التذاكر",
    log_channel="روم حفظ لوق ونسخ التذاكر",
    ticket_message="رسالة الترحيب داخل التذكرة",
    option_1="اسم القسم الأول",
    emoji_1="إيموجي القسم الأول (اختياري)",
    option_2="اسم القسم الثاني (اختياري)",
    emoji_2="إيموجي القسم الثاني (اختياري)",
    option_3="اسم القسم الثالث (اختياري)",
    emoji_3="إيموجي القسم الثالث (اختياري)",
    option_4="اسم القسم الرابع (اختياري)",
    emoji_4="إيموجي القسم الرابع (اختياري)",
    option_5="اسم القسم الخامس (اختياري)",
    emoji_5="إيموجي القسم الخامس (اختياري)",
    option_6="اسم القسم السادس (اختياري)",
    emoji_6="إيموجي القسم السادس (اختياري)",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_05_ticket_panel(
    i: discord.Interaction,
    category: discord.CategoryChannel,
    support_role: discord.Role,
    log_channel: discord.TextChannel,
    ticket_message: str,
    option_1: str,
    emoji_1: Optional[str] = None,
    option_2: Optional[str] = None,
    emoji_2: Optional[str] = None,
    option_3: Optional[str] = None,
    emoji_3: Optional[str] = None,
    option_4: Optional[str] = None,
    emoji_4: Optional[str] = None,
    option_5: Optional[str] = None,
    emoji_5: Optional[str] = None,
    option_6: Optional[str] = None,
    emoji_6: Optional[str] = None,
):
    pairs = [(option_1, emoji_1), (option_2, emoji_2), (option_3, emoji_3), (option_4, emoji_4), (option_5, emoji_5), (option_6, emoji_6)]
    options = []
    for opt, emo in pairs:
        if opt and str(opt).strip():
            lbl, parsed_emo = parse_ticket_option(opt, emo)
            options.append({"label": lbl, "emoji": parsed_emo})
    gdb = get_guild_db(i.guild.id)
    gdb["ticket_category_id"] = category.id
    gdb["ticket_support_role_id"] = support_role.id
    gdb["ticket_log_channel_id"] = log_channel.id
    gdb["ticket_message"] = ticket_message.strip()
    gdb["ticket_options"] = options[:MAX_TICKET_OPTIONS]
    view = TicketSelectView(gdb["ticket_options"])
    bot.add_view(view)
    sent = await i.channel.send(embed=build_ticket_panel_embed(i.guild), view=view)
    gdb["ticket_panel_channel_id"] = i.channel.id
    gdb["ticket_panel_message_id"] = sent.id
    save_data(DB)
    await i.response.send_message("✅ تم نشر لوحة التذاكر الفاخرة.", ephemeral=True)


# 6. خدمات المواطنين للبنك
@bot.tree.command(name="06_bank_panel", description="نشر لوحة خدمات المواطنين لمصرف الراجحي")
@app_commands.describe(
    loan_review_channel="روم مراجعة طلبات القروض",
    bank_log_channel="روم لوق العمليات البنكية",
    bank_admin_role_1="رتبة إدارة البنك الأولى",
    bank_admin_role_2="رتبة إدارة بنك إضافية (اختياري)",
    bank_admin_role_3="رتبة إدارة بنك إضافية (اختياري)",
    bank_admin_role_4="رتبة إدارة بنك إضافية (اختياري)",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_06_bank_panel(
    i: discord.Interaction,
    loan_review_channel: discord.TextChannel,
    bank_log_channel: discord.TextChannel,
    bank_admin_role_1: discord.Role,
    bank_admin_role_2: Optional[discord.Role] = None,
    bank_admin_role_3: Optional[discord.Role] = None,
    bank_admin_role_4: Optional[discord.Role] = None,
):
    role_ids = [r.id for r in (bank_admin_role_1, bank_admin_role_2, bank_admin_role_3, bank_admin_role_4) if r]
    gdb = get_guild_db(i.guild.id)
    gdb["loan_review_channel_id"] = loan_review_channel.id
    gdb["bank_log_channel_id"] = bank_log_channel.id
    gdb["bank_admin_role_ids"] = list(dict.fromkeys(role_ids))[:MAX_BANK_ADMIN_ROLES]
    save_data(DB)
    await i.channel.send(embed=build_rajhi_embed(), view=RajhiServicesView())
    await i.response.send_message("✅ تم إرسال لوحة البنك.", ephemeral=True)


# 7. إدارة البنك
@bot.tree.command(name="07_bank_admin_panel", description="نشر لوحة إدارة مصرف الراجحي والرواتب")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_07_bank_admin_panel(i: discord.Interaction):
    await i.channel.send(embed=build_rajhi_admin_embed(i.guild), view=RajhiAdminView())
    await i.response.send_message("✅ تم الإرسال.", ephemeral=True)


# 8. رصد المخالفات
@bot.tree.command(name="08_violation", description="إرسال لوحة رصد المخالفات وتحديد الرتب المسموحة")
@app_commands.describe(
    violation_role_1="الرتبة المسموحة الأولى لرصد المخالفات",
    violation_role_2="رتبة إضافية لرصد المخالفات (اختياري)",
    violation_role_3="رتبة إضافية لرصد المخالفات (اختياري)",
    violation_role_4="رتبة إضافية لرصد المخالفات (اختياري)",
    violation_role_5="رتبة إضافية لرصد المخالفات (اختياري)",
    violation_role_6="رتبة إضافية لرصد المخالفات (اختياري)",
)
async def cmd_08_violation(
    i: discord.Interaction,
    violation_role_1: discord.Role,
    violation_role_2: Optional[discord.Role] = None,
    violation_role_3: Optional[discord.Role] = None,
    violation_role_4: Optional[discord.Role] = None,
    violation_role_5: Optional[discord.Role] = None,
    violation_role_6: Optional[discord.Role] = None,
):
    if not i.guild or not isinstance(i.user, discord.Member) or not isinstance(i.channel, (discord.TextChannel, discord.Thread)):
        return
    role_ids = [r.id for r in (violation_role_1, violation_role_2, violation_role_3, violation_role_4, violation_role_5, violation_role_6) if r]
    get_guild_db(i.guild.id)["violation_recorder_role_ids"] = list(dict.fromkeys(role_ids))[:MAX_VIOLATION_ROLES]
    save_data(DB)
    await i.channel.send("🚨 اختر العضو لرصد المخالفة:", view=RajhiUserPickView("violation"))
    await i.response.send_message("✅ تم حفظ رتب المخالفات وإرسال اللوحة.", ephemeral=True)


# 9. تسديد المخالفات
@bot.tree.command(name="09_payment_panel", description="نشر لوحة تسديد المخالفات والاعتراض والكشف")
async def cmd_09_payment_panel(i: discord.Interaction):
    await i.channel.send(embed=build_payment_embed(), view=PaymentMenuView())
    await i.response.send_message("✅ تم الإرسال.", ephemeral=True)


# 10. الجوال
@bot.tree.command(name="10_phone_panel", description="نشر لوحة الجوال وشحن STC وإرسال SMS")
async def cmd_10_phone_panel(i: discord.Interaction):
    await i.channel.send(embed=build_phone_embed(), view=PhoneMenuView())
    await i.response.send_message("✅ تم الإرسال.", ephemeral=True)


# 11. الحماية
@bot.tree.command(name="11_security_panel", description="نشر لوحة الحماية والتحكم بالأنظمة الأمنية")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_11_security_panel(i: discord.Interaction):
    await i.channel.send(embed=build_security_embed(i.guild), view=SecurityView())
    await i.response.send_message("✅ تم الإرسال.", ephemeral=True)


# 12. الرد التلقائي
@bot.tree.command(name="12_add_autoreply", description="إضافة رد تلقائي لكلمة أو عبارة في السيرفر")
@app_commands.describe(
    trigger="الكلمة أو العبارة المطلوبة",
    response="نص الرد التلقائي",
    role="رتبة مطلوبة لتفعيل الرد (اختياري)",
    exact_match="مطابقة تامة للكلمة فقط",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_12_add_autoreply(i: discord.Interaction, trigger: str, response: str, role: Optional[discord.Role] = None, exact_match: bool = False):
    gdb = get_guild_db(i.guild.id)
    gdb.setdefault("auto_replies", []).append({"trigger": trigger.strip(), "response": response.strip(), "role_id": role.id if role else 0, "exact": bool(exact_match)})
    save_data(DB)
    await i.response.send_message("✅ تم إضافة الرد التلقائي.", ephemeral=True)


# 13. حذف رد تلقائي
@bot.tree.command(name="13_remove_autoreply", description="حذف رد تلقائي محفوظ من القائمة")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_13_remove_autoreply(i: discord.Interaction):
    replies = get_guild_db(i.guild.id).get("auto_replies", [])
    if not replies:
        await i.response.send_message("ℹ️ لا توجد ردود.", ephemeral=True)
        return
    await i.response.send_message("اختر للحذف:", view=AutoReplyRemoveView(i.guild.id, replies), ephemeral=True)


# 14. قيفأوي
@bot.tree.command(name="14_giveaway", description="إطلاق قيفأوي مع شروط رتبة أو رسائل وسحب تلقائي")
@app_commands.describe(
    prize="جائزة القيفأوي",
    duration="المدة (مثال: 10m أو 2h أو 1d)",
    winners="عدد الفائزين (1 إلى 20)",
    required_role="رتبة مطلوبة للمشاركة (اختياري)",
    min_messages="الحد الأدنى لعدد الرسائل (اختياري)",
    banner_url="رابط صورة بنر القيفأوي (اختياري)",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_14_giveaway(
    i: discord.Interaction,
    prize: str,
    duration: str,
    winners: app_commands.Range[int, 1, 20] = 1,
    required_role: Optional[discord.Role] = None,
    min_messages: app_commands.Range[int, 0, 10000] = 0,
    banner_url: str = "",
):
    secs = parse_duration_seconds(duration)
    if not secs:
        await i.response.send_message("❌ مدة غير صحيحة.", ephemeral=True)
        return
    gw_id = f"GW{random.randint(100000, 999999)}"
    gw = {
        "id": gw_id, "guild_id": i.guild.id, "channel_id": i.channel.id, "message_id": 0,
        "host_id": i.user.id, "prize": prize.strip(), "winners_count": int(winners),
        "required_role_id": required_role.id if required_role else 0, "min_messages": int(min_messages),
        "banner_url": banner_url.strip(), "end_ts": time.time() + secs, "entries": [], "winners": [], "ended": False,
    }
    view = GiveawayView(gw_id, entries_count=0, ended=False)
    bot.add_view(view)
    sent = await i.channel.send(embed=build_giveaway_embed(i.guild, gw), view=view)
    gw["message_id"] = sent.id
    get_guild_db(i.guild.id).setdefault("giveaways", {})[gw_id] = gw
    save_data(DB)
    await i.response.send_message(f"✅ تم إطلاق القيفأوي (`{gw_id}`).", ephemeral=True)


# 15. انشر إعلانك
@bot.tree.command(name="15_announce_panel", description="نشر لوحة الإعلانات وتحديد روم النشر")
@app_commands.describe(channel="الروم الذي ستُرسل فيه الإعلانات")
@app_commands.checks.has_permissions(administrator=True)
async def cmd_15_announce_panel(i: discord.Interaction, channel: discord.TextChannel):
    await i.response.defer(ephemeral=True)
    get_guild_db(i.guild.id)["announce_channel_id"] = channel.id
    save_data(DB)
    await i.channel.send(embed=build_announce_panel_embed(i.guild), view=AnnouncementPanelView())
    await i.followup.send(f"✅ تم التسطيب على {channel.mention}.", ephemeral=True)


# 16. حذف رسائل
@bot.tree.command(name="16_clear", description="حذف عدد محدد من الرسائل في الروم الحالي")
@app_commands.describe(amount="عدد الرسائل المراد حذفها (1 إلى 100)")
@app_commands.checks.has_permissions(manage_messages=True)
async def cmd_16_clear(i: discord.Interaction, amount: app_commands.Range[int, 1, 100] = 10):
    await i.response.defer(ephemeral=True)
    deleted = await i.channel.purge(limit=amount)
    await i.followup.send(f"✅ تم حذف {len(deleted)}.", ephemeral=True)


# 17. اللوق
@bot.tree.command(name="17_logs", description="تحديد رومات لوك المخالفات والسداد والرسائل والاعتراضات")
@app_commands.describe(
    violation_log="روم لوق المخالفات",
    payment_log="روم لوق السداد",
    sms_log="روم لوق الرسائل النصية",
    objection_channel="روم استقبال الاعتراضات",
)
@app_commands.checks.has_permissions(administrator=True)
async def cmd_17_logs(i: discord.Interaction, violation_log: discord.TextChannel, payment_log: discord.TextChannel, sms_log: discord.TextChannel, objection_channel: discord.TextChannel):
    gdb = get_guild_db(i.guild.id)
    gdb["violation_log_channel_id"] = violation_log.id
    gdb["payment_log_channel_id"] = payment_log.id
    gdb["sms_log_channel_id"] = sms_log.id
    gdb["violation_objection_channel_id"] = objection_channel.id
    save_data(DB)
    await i.response.send_message("✅ تم حفظ الرومات.", ephemeral=True)


web_app = FastAPI(title=f"{BOT_BRAND} Dashboard")

ALLOWED_ORIGINS = [
    o.strip()
    for o in (os.getenv("ALLOWED_ORIGINS") or "https://aurina-dashboard.onrender.com,https://aurina-dashboardd.onrender.com").split(",")
    if o.strip()
]
web_app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    session = verify_session(request.cookies.get("orina_session"))
    if not session:
        raise HTTPException(status_code=401, detail="سجّل دخولك بحساب Discord أولاً")
    return session


def require_controller(request: Request) -> dict:
    session = require_auth(request)
    if str(session.get("user_id")) not in ADMIN_IDS:
        raise HTTPException(status_code=403, detail="حسابك غير مخوّل للتحكم بالبوت")
    return session


@web_app.get("/health")
def bot_health():
    return {"status": "ok", "bot_ready": bot.is_ready(), "guilds": len(bot.guilds), "bot_tier": BOT_TIER, "dashboard_backend_url": DASHBOARD_BACKEND_URL}


@web_app.get("/auth/discord/login")
def discord_login():
    if not DISCORD_CLIENT_ID or not DISCORD_REDIRECT_URI:
        raise HTTPException(status_code=500, detail="إعدادات Discord OAuth2 غير مكتملة")
    params = urlencode({"client_id": DISCORD_CLIENT_ID, "redirect_uri": DISCORD_REDIRECT_URI, "response_type": "code", "scope": "identify guilds"})
    return RedirectResponse(f"https://discord.com/oauth2/authorize?{params}")


@web_app.get("/auth/discord/callback")
async def discord_callback(code: str, request: Request):
    async with httpx.AsyncClient(timeout=15) as client:
        tok = await client.post(
            "https://discord.com/api/oauth2/token",
            data={"client_id": DISCORD_CLIENT_ID, "client_secret": DISCORD_CLIENT_SECRET, "grant_type": "authorization_code", "code": code, "redirect_uri": DISCORD_REDIRECT_URI},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if tok.status_code != 200:
            raise HTTPException(status_code=400, detail="فشل تبادل رمز Discord")
        headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}
        user = (await client.get("https://discord.com/api/users/@me", headers=headers)).json()
        guilds = (await client.get("https://discord.com/api/users/@me/guilds", headers=headers)).json()

    uid = str(user["id"])
    session_data = {
        "user_id": uid,
        "username": user.get("username"),
        "avatar": user.get("avatar"),
        "in_guild": any(safe_int(g.get("id"), 0) == GUILD_ID for g in guilds) if isinstance(guilds, list) else False,
        "is_admin": uid in ADMIN_IDS,
        "exp": int(time.time()) + 86400 * 7,
    }
    upsert_registered_user(session_data)
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    resp = RedirectResponse("/")
    resp.set_cookie("orina_session", sign_session(session_data), httponly=True, secure=is_https, samesite="lax", path="/", max_age=86400 * 7)
    return resp


@web_app.post("/auth/logout")
def auth_logout():
    resp = RedirectResponse("/")
    resp.delete_cookie("orina_session", path="/")
    return resp


@web_app.get("/auth/me")
def auth_me(request: Request):
    session = verify_session(request.cookies.get("orina_session"))
    if not session:
        return {"authenticated": False, "is_admin": False}
    uid = str(session["user_id"])
    return {"authenticated": True, **session, "is_admin": uid in ADMIN_IDS}


@web_app.get("/api/prime/status")
def prime_status(request: Request):
    session = verify_session(request.cookies.get("orina_session"))
    if not session:
        return {"authenticated": False, "prime": False, "is_admin": False}
    uid = str(session["user_id"])
    rec = load_subs().get(uid, {})
    return {"authenticated": True, "user_id": uid, "username": session.get("username"), "is_admin": uid in ADMIN_IDS, "prime": user_has_prime(uid), "prime_expires_at": rec.get("prime_expires_at")}


@web_app.get("/api/admin/users")
def list_users(user: dict = Depends(require_controller)):
    subs = load_subs()
    rows = [{**rec, "prime_active": is_prime_active(rec)} for rec in subs.values()]
    rows.sort(key=lambda x: x.get("last_login", ""), reverse=True)
    return {"users": rows}


class GrantPrimePayload(BaseModel):
    user_id: str
    prime: bool
    days: int | None = 30


@web_app.post("/api/admin/prime")
def set_user_prime(payload: GrantPrimePayload, user: dict = Depends(require_controller)):
    subs = load_subs()
    uid = payload.user_id.strip()
    rec = subs.get(uid, {"user_id": uid, "username": f"User {uid}", "avatar": None, "in_guild": False, "is_admin": uid in ADMIN_IDS})
    rec["prime"] = payload.prime
    rec["prime_expires_at"] = (datetime.now(timezone.utc) + timedelta(days=payload.days)).isoformat() if payload.prime and payload.days and payload.days > 0 else None
    subs[uid] = rec
    save_subs(subs)
    return {"ok": True, "user": {**rec, "prime_active": is_prime_active(rec)}}


class FeedbackPayload(BaseModel):
    kind: Literal["rating", "suggestion", "issue"]
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=2, max_length=1800)


@web_app.post("/api/feedback")
async def post_feedback(payload: FeedbackPayload, session: dict = Depends(require_auth)):
    channel_id = CHANNEL_MAP[payload.kind]
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"تعذر الوصول للروم: {e}")
    embed = discord.Embed(title=TITLES_MAP[payload.kind], description=payload.message.strip(), color=COLORS_MAP[payload.kind])
    embed.add_field(name="المرسل", value=f"<@{session['user_id']}> (`{session.get('username')}`)", inline=True)
    if payload.kind == "rating" and payload.rating:
        embed.add_field(name="التقييم", value="⭐" * payload.rating + f" ({payload.rating}/5)", inline=True)
    embed.set_footer(text=f"{BOT_BRAND} Dashboard")
    try:
        await channel.send(embed=embed)
    except discord.Forbidden:
        raise HTTPException(status_code=403, detail="البوت يفتقر لصلاحية الإرسال في الروم")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"فشل الإرسال: {e}")
    return {"ok": True, "channel_id": channel_id}


@web_app.get("/dashboard", response_class=HTMLResponse)
@web_app.get("/", response_class=HTMLResponse)
def dashboard_index():
    html_path = Path("index.html")
    if html_path.exists():
        return html_path.read_text(encoding="utf-8")
    return f"<h1>{BOT_BRAND} Dashboard</h1><a href='/auth/discord/login'>دخول Discord</a>"


def _run_api_server():
    port = safe_int(os.getenv("PORT"), 10000)
    uvicorn.run(web_app, host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise RuntimeError("عيّن BOT_TOKEN")
    threading.Thread(target=_run_api_server, daemon=True).start()
    bot.run(BOT_TOKEN)
