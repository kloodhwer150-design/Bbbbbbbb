import asyncio
import base64
import os
import time
from typing import Any, Callable, Dict, Optional, Tuple

import discord
import httpx

FULL_BOT_INVITE_PERMISSIONS = 8  # Administrator / جميع الصلاحيات


def build_full_invite_url(client_id: str) -> str:
    return (
        f"https://discord.com/oauth2/authorize?client_id={client_id}"
        f"&permissions={FULL_BOT_INVITE_PERMISSIONS}&scope=bot%20applications.commands"
    )


def _sync_headers(secret: str, edition: str) -> Dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "X-Bot-Edition": edition,
        "X-Edition": edition,
    }
    if secret:
        headers["X-Bot-Secret"] = secret
        headers["Authorization"] = f"Bearer {secret}"
    return headers


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except Exception:
        return default


async def sync_guilds_metadata(
    client: discord.Client,
    http: httpx.AsyncClient,
    backend_url: str,
    secret: str,
    edition: str,
) -> None:
    headers = _sync_headers(secret, edition)
    for guild in client.guilds:
        channels = []
        categories = []
        for ch in guild.channels:
            if isinstance(ch, discord.CategoryChannel):
                categories.append({"id": str(ch.id), "name": ch.name})
            elif isinstance(ch, (discord.TextChannel, discord.ForumChannel)):
                channels.append({"id": str(ch.id), "name": ch.name, "type": int(getattr(ch, "type", 0) or 0)})

        roles = [
            {"id": str(r.id), "name": r.name}
            for r in guild.roles
            if not r.is_default()
        ]
        payload = {
            "guild_id": str(guild.id),
            "edition": edition,
            "name": guild.name,
            "member_count": int(guild.member_count or 0),
            "channels": channels[:300],
            "roles": roles[:250],
            "categories": categories[:100],
        }
        try:
            await http.post(f"{backend_url}/api/bot/guild-data", headers=headers, json=payload)
        except Exception:
            pass


async def default_command_executor(
    client: discord.Client,
    item: Dict[str, Any],
    edition: str,
) -> Tuple[bool, str]:
    cmd = str(item.get("command") or "").strip().lower()
    gid = _safe_int(item.get("guild_id"), 0)
    data = dict(item.get("data") or {})
    ch_id = _safe_int(item.get("channel_id") or data.get("channel_id") or data.get("channel"), 0)

    if cmd == "bot_avatar":
        raw_b64 = str(data.get("avatar_base64") or "").strip()
        if not raw_b64:
            return False, "لم يتم إرسال صورة"
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            img_bytes = base64.b64decode(raw_b64)
            await client.user.edit(avatar=img_bytes)
            return True, f"تم تحديث صورة بوت {edition}"
        except Exception as exc:
            return False, f"فشل تغيير الصورة: {exc}"

    guild = client.get_guild(gid)
    if not guild:
        return False, f"البوت ({edition}) غير موجود في السيرفر {gid}"

    channel = guild.get_channel(ch_id) if ch_id else None
    if channel is None and ch_id:
        try:
            channel = await client.fetch_channel(ch_id)
        except Exception:
            channel = None

    if cmd == "verify_panel":
        role_id = _safe_int(data.get("role_id") or (data.get("roles") or [0])[0], 0)
        role = guild.get_role(role_id)
        if not isinstance(channel, discord.TextChannel) or not role:
            return False, "تحديد الروم والرتبة مطلوب"
        msg = await channel.send(
            embed=discord.Embed(
                title="فعّل نفسك",
                description=f"اضغط ✅ للحصول على رتبة {role.mention}",
                color=discord.Color.teal(),
            )
        )
        await msg.add_reaction("✅")
        return True, f"تم نشر التفعيل في #{channel.name}"

    if cmd in (
        "id_panel",
        "welcome_panel",
        "16_ticket_panel",
        "05_bank_panel",
        "07_bank_admin_panel",
        "interior_fines_panel",
        "07_payment_panel",
        "08_phone_panel",
        "17_announce_panel",
    ):
        if not isinstance(channel, discord.TextChannel):
            return False, "الروم المحدد غير صالح"
        await channel.send(
            embed=discord.Embed(
                title=f"تم تفعيل لوحة {cmd}",
                description=f"النسخة: `{edition}`",
                color=discord.Color.blurple(),
            )
        )
        return True, f"تم تنفيذ {cmd} في #{channel.name}"

    return False, f"أمر غير مدعوم في البوت: {cmd}"


async def dashboard_sync_loop(
    client: discord.Client,
    backend_url: Optional[str] = None,
    secret: Optional[str] = None,
    edition: Optional[str] = None,
    executor: Optional[Callable[[discord.Client, Dict[str, Any], str], Any]] = None,
) -> None:
    await client.wait_until_ready()

    base_url = (backend_url or os.getenv("DASHBOARD_BACKEND_URL") or "").strip().rstrip("/")
    ed = (edition or os.getenv("BOT_TIER") or "standard").strip().lower()
    ed = "premium" if ed in ("premium", "prime", "pro", "vip") else "standard"
    sec = (
        secret
        or (os.getenv("PREMIUM_BOT_SYNC_SECRET") if ed == "premium" else os.getenv("BOT_SYNC_SECRET"))
        or os.getenv("BOT_SYNC_SECRET")
        or ""
    ).strip()

    if not base_url:
        return

    headers = _sync_headers(sec, ed)
    last_meta_sync = 0.0
    exec_fn = executor or default_command_executor

    async with httpx.AsyncClient(timeout=15.0) as http:
        while not client.is_closed():
            try:
                now = time.time()
                if now - last_meta_sync >= 45:
                    await sync_guilds_metadata(client, http, base_url, sec, ed)
                    last_meta_sync = now

                total_members = sum(g.member_count or 0 for g in client.guilds)
                await http.post(
                    f"{base_url}/api/bot/stats",
                    headers=headers,
                    json={
                        "edition": ed,
                        "bot_name": client.user.name if client.user else f"ORINA {ed.upper()}",
                        "guilds_count": len(client.guilds),
                        "members_count": total_members,
                    },
                )

                res = await http.get(
                    f"{base_url}/api/bot/poll",
                    params={"edition": ed, "tier": ed},
                    headers=headers,
                )
                if res.status_code == 200:
                    commands_list = (res.json() or {}).get("commands") or []
                    acked_ids = []
                    for item in commands_list:
                        cid = str(item.get("id") or "").strip()
                        if not cid:
                            continue
                        try:
                            ok, msg = await exec_fn(client, item, ed)
                        except Exception as exc:
                            ok, msg = False, str(exc)

                        acked_ids.append(cid)
                        try:
                            await http.post(
                                f"{base_url}/api/bot/respond",
                                headers=headers,
                                json={
                                    "command_id": cid,
                                    "guild_id": str(item.get("guild_id") or ""),
                                    "command": str(item.get("command") or ""),
                                    "edition": ed,
                                    "ok": bool(ok),
                                    "message": str(msg),
                                },
                            )
                        except Exception:
                            pass

                    if acked_ids:
                        await http.post(
                            f"{base_url}/api/bot/ack",
                            headers=headers,
                            json={"ids": acked_ids, "edition": ed},
                        )
            except Exception as exc:
                print(f"[dashboard_sync_loop:{ed}] error: {exc}")

            await asyncio.sleep(3)
