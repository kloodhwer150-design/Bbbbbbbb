import json
from datetime import datetime, timezone
from fastapi import Body, Depends, HTTPException, Request
from fastapi.responses import FileResponse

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

def _ensure_tables(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS guild_command_configs (
            guild_id TEXT NOT NULL,
            command_id TEXT NOT NULL,
            edition TEXT NOT NULL DEFAULT 'standard',
            config_json TEXT NOT NULL DEFAULT '{}',
            updated_by TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, command_id, edition)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id TEXT NOT NULL,
            actor_name TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

def _log_action(conn, actor_id: str, actor_name: str, action: str, detail: str):
    conn.execute(
        "INSERT INTO audit_logs (actor_id, actor_name, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (actor_id, actor_name, action, detail, datetime.now(timezone.utc).isoformat()),
    )

@app.get("/")
def serve_index():
    return FileResponse("index.html")

@app.get("/api/commands")
def list_commands(user=Depends(get_current_user)):
    is_prime = bool(user and user.get("prime_active"))
    return {"commands": COMMANDS_CATALOG, "prime_active": is_prime}

@app.get("/api/commands/{command_id}/config")
def get_command_config(command_id: str, guild_id: str = "default", edition: str = "standard", user=Depends(require_auth)):
    if command_id not in {c["id"] for c in COMMANDS_CATALOG}:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    with get_db() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT config_json, updated_at FROM guild_command_configs WHERE guild_id=? AND command_id=? AND edition=?",
            (guild_id, command_id, edition),
        ).fetchone()
    return {
        "command_id": command_id,
        "guild_id": guild_id,
        "edition": edition,
        "config": json.loads(row["config_json"]) if row else {"enabled": True, "channel_id": "", "role_id": "", "message": ""},
        "updated_at": row["updated_at"] if row else None,
    }

@app.post("/api/commands/{command_id}/config")
def save_command_config(command_id: str, payload: dict = Body(...), user=Depends(require_auth)):
    cmd = next((c for c in COMMANDS_CATALOG if c["id"] == command_id), None)
    if not cmd:
        raise HTTPException(status_code=404, detail="أمر غير موجود")
    edition = "premium" if payload.get("edition") == "premium" else "standard"
    if (cmd["premium"] or edition == "premium") and not user.get("prime_active") and not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="هذا الأمر/النسخة يتطلب اشتراك البريميوم")
    guild_id = str(payload.get("guild_id") or "default").strip() or "default"
    config_obj = {
        "enabled": bool(payload.get("enabled", True)),
        "channel_id": str(payload.get("channel_id") or "").strip(),
        "role_id": str(payload.get("role_id") or "").strip(),
        "message": str(payload.get("message") or "").strip(),
    }
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        _ensure_tables(conn)
        conn.execute("""
            INSERT INTO guild_command_configs (guild_id, command_id, edition, config_json, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, command_id, edition) DO UPDATE SET
                config_json=excluded.config_json,
                updated_by=excluded.updated_by,
                updated_at=excluded.updated_at
        """, (guild_id, command_id, edition, json.dumps(config_obj, ensure_ascii=False), str(user["user_id"]), now))
        _log_action(conn, str(user["user_id"]), str(user.get("username") or ""), "save_command", f"{command_id} ({edition}) @ {guild_id}")
        conn.commit()
    return {"ok": True, "updated_at": now}

@app.get("/api/admin/stats")
def admin_stats(user=Depends(require_admin)):
    with get_db() as conn:
        _ensure_tables(conn)
        users_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        prime_count = conn.execute("SELECT COUNT(*) AS c FROM users WHERE prime_active=1").fetchone()["c"]
        fb_count = conn.execute("SELECT COUNT(*) AS c FROM feedback").fetchone()["c"]
        cfg_count = conn.execute("SELECT COUNT(*) AS c FROM guild_command_configs").fetchone()["c"]
    return {"users": users_count, "prime_users": prime_count, "feedback": fb_count, "configured_commands": cfg_count}

@app.get("/api/admin/logs")
def admin_logs(user=Depends(require_admin)):
    with get_db() as conn:
        _ensure_tables(conn)
        rows = conn.execute("SELECT actor_name, actor_id, action, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT 50").fetchall()
    return {"logs": [dict(r) for r in rows]}
