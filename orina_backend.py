# غيّر هذه الدوال/المسارات في orina_backend.py:

@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "maintenance": False,
        "status": "online",
        "bot_token_set": bool(DISCORD_BOT_TOKEN),
        "queue_secret_set": bool(BOT_QUEUE_SECRET),
    }


@app.get("/auth/me")
def auth_me(user: dict[str, Any] | None = Depends(get_current_user)) -> dict[str, Any]:
    if not user:
        return {
            "authenticated": False,
            "is_admin": False,
            "maintenance": False,
            "status_text": "متصل وجاهز ⚡",
            "client_id": DISCORD_CLIENT_ID,
        }
    return {
        "authenticated": True,
        "maintenance": False,
        "status_text": "متصل وجاهز ⚡",
        "client_id": DISCORD_CLIENT_ID,
        "bot_token_set": bool(DISCORD_BOT_TOKEN),
        **user,
    }


@app.get("/api/bot/queue/status/{queue_id}")
def bot_queue_status_by_id(queue_id: int, user: dict[str, Any] = Depends(require_auth)) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, guild_id, command_id, action, status, error_message, updated_at FROM dispatch_queue WHERE id = ?",
            (queue_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="الأمر غير موجود")
    return dict(row)


@app.post("/api/bot/queue/{queue_id}/ack")
def bot_ack_queue(
    queue_id: int,
    request: Request,
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    verify_bot_auth(request)
    status = str(payload.get("status") or "done").strip()
    if status not in {"done", "failed", "processing", "pending"}:
        status = "done"
    err = str(payload.get("error") or payload.get("error_message") or "")[:300]
    now = utc_now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT id FROM dispatch_queue WHERE id = ?", (queue_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="غير موجود")
        conn.execute(
            "UPDATE dispatch_queue SET status = ?, error_message = ?, updated_at = ? WHERE id = ?",
            (status, err, now, queue_id),
        )
        conn.commit()
    return {"ok": True, "id": queue_id, "queue_id": queue_id, "status": status}
