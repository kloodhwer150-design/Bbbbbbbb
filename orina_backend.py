"""
ORINA Dashboard backend
Requirements:
    pip install aiohttp

Environment variables (set these in your hosting panel):
    DASHBOARD_SECRET=long-random-admin-secret
    BOT_SYNC_SECRET=another-long-random-bot-secret
    HOST=0.0.0.0
    PORT=8080

Run:
    python orina_backend.py

Keep secrets on the server only. Never put them in index.html.
"""
import asyncio
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path

from aiohttp import web

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "orina_commands.sqlite3"
INDEX_PATH = ROOT / "index.html"

DASHBOARD_SECRET = os.getenv("DASHBOARD_SECRET", "")
BOT_SYNC_SECRET = os.getenv("BOT_SYNC_SECRET", "")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
POLL_WAIT_SECONDS = 20

if not DASHBOARD_SECRET or not BOT_SYNC_SECRET:
    raise RuntimeError(
        "Set DASHBOARD_SECRET and BOT_SYNC_SECRET in your hosting environment before starting."
    )


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS commands (
                id TEXT PRIMARY KEY,
                command TEXT NOT NULL,
                target TEXT NOT NULL DEFAULT 'normal',
                payload TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                result TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bot_status (
                target TEXT PRIMARY KEY,
                online INTEGER NOT NULL DEFAULT 0,
                last_seen REAL NOT NULL DEFAULT 0
            )
        """)
        for target in ("normal", "prime"):
            conn.execute(
                "INSERT OR IGNORE INTO bot_status(target, online, last_seen) VALUES (?, 0, 0)",
                (target,),
            )


def authorized(request, expected):
    supplied = request.headers.get("Authorization", "")
    if supplied.startswith("Bearer "):
        supplied = supplied[7:]
    return bool(supplied) and secrets.compare_digest(supplied, expected)


def json_error(message, status=400):
    return web.json_response({"ok": False, "error": message}, status=status)


async def index(request):
    if not INDEX_PATH.exists():
        return web.Response(text="index.html is missing", status=404)
    return web.FileResponse(INDEX_PATH)


async def dashboard_status(request):
    if not authorized(request, DASHBOARD_SECRET):
        return json_error("رمز لوحة التحكم غير صحيح", 401)
    with db() as conn:
        bots = conn.execute(
            "SELECT target, online, last_seen FROM bot_status ORDER BY target"
        ).fetchall()
        recent = conn.execute(
            """SELECT id, command, target, status, result, created_at
               FROM commands ORDER BY created_at DESC LIMIT 15"""
        ).fetchall()
    now = time.time()
    return web.json_response({
        "ok": True,
        "bots": [
            {
                "target": row["target"],
                "online": bool(row["online"]) and now - row["last_seen"] < 45,
                "last_seen": row["last_seen"],
            } for row in bots
        ],
        "commands": [dict(row) for row in recent],
    })


async def submit_command(request):
    if not authorized(request, DASHBOARD_SECRET):
        return json_error("رمز لوحة التحكم غير صحيح", 401)
    try:
        body = await request.json()
    except Exception:
        return json_error("صيغة الطلب غير صحيحة")
    command = str(body.get("command", "")).strip()
    target = str(body.get("target", "normal")).strip().lower()
    if target not in ("normal", "prime"):
        return json_error("النسخة المحددة غير صحيحة")
    if not command or len(command) > 500:
        return json_error("اكتب أمرًا من 1 إلى 500 حرف")
    command_id = secrets.token_urlsafe(12)
    now = time.time()
    with db() as conn:
        conn.execute(
            """INSERT INTO commands(id, command, target, payload, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
            (command_id, command, target, json.dumps({}, ensure_ascii=False), now, now),
        )
    return web.json_response({"ok": True, "id": command_id, "message": "تم إرسال الأمر إلى قائمة الانتظار"})


async def bot_poll(request):
    if not authorized(request, BOT_SYNC_SECRET):
        return json_error("مفتاح ربط البوت غير صحيح", 401)
    target = request.query.get("target", "normal").lower()
    if target not in ("normal", "prime"):
        return json_error("target must be normal or prime")
    with db() as conn:
        conn.execute(
            "UPDATE bot_status SET online=1, last_seen=? WHERE target=?",
            (time.time(), target),
        )
        row = conn.execute(
            """SELECT id, command, target, payload FROM commands
               WHERE target=? AND status='pending'
               ORDER BY created_at ASC LIMIT 1""",
            (target,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE commands SET status='processing', updated_at=? WHERE id=?",
                (time.time(), row["id"]),
            )
    if not row:
        return web.json_response({"ok": True, "command": None})
    return web.json_response({
        "ok": True,
        "command": {
            "id": row["id"],
            "text": row["command"],
            "target": row["target"],
            "payload": json.loads(row["payload"]),
        },
    })


async def bot_ack(request):
    if not authorized(request, BOT_SYNC_SECRET):
        return json_error("مفتاح ربط البوت غير صحيح", 401)
    try:
        body = await request.json()
    except Exception:
        return json_error("صيغة الطلب غير صحيحة")
    command_id = str(body.get("id", ""))
    status = str(body.get("status", "done"))
    result = str(body.get("result", ""))[:1500]
    if status not in ("done", "failed"):
        return json_error("status must be done or failed")
    with db() as conn:
        cur = conn.execute(
            "UPDATE commands SET status=?, result=?, updated_at=? WHERE id=?",
            (status, result, time.time(), command_id),
        )
    if cur.rowcount == 0:
        return json_error("الأمر غير موجود", 404)
    return web.json_response({"ok": True})


async def bot_heartbeat(request):
    if not authorized(request, BOT_SYNC_SECRET):
        return json_error("مفتاح ربط البوت غير صحيح", 401)
    target = request.query.get("target", "normal").lower()
    if target not in ("normal", "prime"):
        return json_error("target must be normal or prime")
    with db() as conn:
        conn.execute(
            "UPDATE bot_status SET online=1, last_seen=? WHERE target=?",
            (time.time(), target),
        )
    return web.json_response({"ok": True})


async def on_startup(app):
    init_db()


def create_app():
    app = web.Application(client_max_size=1024 * 1024)
    app.on_startup.append(on_startup)
    app.router.add_get("/", index)
    app.router.add_get("/api/status", dashboard_status)
    app.router.add_post("/api/command", submit_command)
    app.router.add_get("/api/bot/poll", bot_poll)
    app.router.add_post("/api/bot/ack", bot_ack)
    app.router.add_post("/api/bot/heartbeat", bot_heartbeat)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host=HOST, port=PORT)
