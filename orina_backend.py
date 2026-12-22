import os
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

app = FastAPI(title="ORINA BOT Dashboard Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DISCORD_API_BASE = "https://discord.com/api/v10"
DEFAULT_REDIRECT_URI = "https://aurina-dashboardd.onrender.com/auth/discord/callback"

OAUTH_STATES: dict[str, bool] = {}
SESSIONS: dict[str, dict] = {}


def _clean_env(*names: str) -> str:
    for name in names:
        val = os.getenv(name)
        if val and val.strip():
            return val.strip()
    return ""


def get_oauth_config() -> dict:
    client_id = _clean_env("DISCORD_CLIENT_ID", "CLIENT_ID", "APPLICATION_ID")
    client_secret = _clean_env("DISCORD_CLIENT_SECRET", "CLIENT_SECRET")
    redirect_uri = _clean_env("DISCORD_REDIRECT_URI", "REDIRECT_URI") or DEFAULT_REDIRECT_URI

    missing = []
    if not client_id:
        missing.append("DISCORD_CLIENT_ID")
    if not client_secret:
        missing.append("DISCORD_CLIENT_SECRET")
    if not redirect_uri:
        missing.append("DISCORD_REDIRECT_URI")

    if missing:
        raise HTTPException(
            status_code=500,
            detail={"error": "إعدادات Discord OAuth2 غير مكتملة", "missing": missing},
        )

    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


@app.get("/", response_class=HTMLResponse)
def root():
    if os.path.exists("index.html"):
        with open("index.html", "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse(
        """
        <html>
          <body style="font-family:sans-serif;background:#111;color:#fff;padding:40px;">
            <h2>ORINA BOT Dashboard</h2>
            <p><a href="/auth/discord/login" style="color:#5865F2;">تسجيل الدخول عبر Discord</a></p>
            <p><a href="/auth/discord/debug-env" style="color:#99aab5;">فحص المتغيرات</a></p>
          </body>
        </html>
        """
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/auth/discord/debug-env")
def debug_env():
    client_id = _clean_env("DISCORD_CLIENT_ID", "CLIENT_ID", "APPLICATION_ID")
    client_secret = _clean_env("DISCORD_CLIENT_SECRET", "CLIENT_SECRET")
    redirect_uri = _clean_env("DISCORD_REDIRECT_URI", "REDIRECT_URI") or DEFAULT_REDIRECT_URI
    return {
        "has_DISCORD_CLIENT_ID": bool(client_id),
        "has_DISCORD_CLIENT_SECRET": bool(client_secret),
        "DISCORD_REDIRECT_URI": redirect_uri,
    }


@app.get("/auth/discord/login")
def discord_login():
    cfg = get_oauth_config()
    state = secrets.token_urlsafe(24)
    OAUTH_STATES[state] = True

    params = urlencode(
        {
            "client_id": cfg["client_id"],
            "response_type": "code",
            "redirect_uri": cfg["redirect_uri"],
            "scope": "identify guilds",
            "state": state,
        }
    )
    return RedirectResponse(f"https://discord.com/api/oauth2/authorize?{params}")


@app.get("/auth/discord/callback")
async def discord_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    if error:
        raise HTTPException(status_code=400, detail=f"رفض Discord التفويض: {error}")

    cfg = get_oauth_config()

    if not code or not state or OAUTH_STATES.pop(state, None) is None:
        raise HTTPException(status_code=400, detail="رمز التحقق غير صالح أو منتهي")

    token_data = {
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": cfg["redirect_uri"],
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_res = await client.post(
            f"{DISCORD_API_BASE}/oauth2/token",
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_res.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail={"error": "فشل تبديل الكود مع Discord", "discord": token_res.text},
            )

        token_json = token_res.json()
        access_token = token_json.get("access_token")
        if not access_token:
            raise HTTPException(status_code=400, detail="لم يتم استلام access_token")

        headers = {"Authorization": f"Bearer {access_token}"}
        user_res = await client.get(f"{DISCORD_API_BASE}/users/@me", headers=headers)
        guilds_res = await client.get(f"{DISCORD_API_BASE}/users/@me/guilds", headers=headers)

    user_data = user_res.json() if user_res.status_code == 200 else {}
    guilds_data = guilds_res.json() if guilds_res.status_code == 200 else []

    session_id = secrets.token_urlsafe(24)
    SESSIONS[session_id] = {
        "user": user_data,
        "guilds": guilds_data,
    }

    response = RedirectResponse(url="/dashboard")
    response.set_cookie(
        key="orina_session",
        value=session_id,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=86400,
    )
    return response


@app.get("/api/me")
def api_me(request: Request):
    session_id = request.cookies.get("orina_session")
    if not session_id or session_id not in SESSIONS:
        raise HTTPException(status_code=401, detail="غير مسجل دخول")
    return SESSIONS[session_id]


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    session_id = request.cookies.get("orina_session")
    if not session_id or session_id not in SESSIONS:
        return RedirectResponse(url="/auth/discord/login")

    user = SESSIONS[session_id]["user"]
    username = user.get("global_name") or user.get("username") or "مستخدم"
    user_id = user.get("id", "")
    guilds_count = len(SESSIONS[session_id].get("guilds", []))

    return HTMLResponse(
        f"""
        <html>
          <body style="font-family:sans-serif;background:#111;color:#fff;padding:40px;">
            <h2>مرحبًا {username}</h2>
            <p>ID: {user_id}</p>
            <p>عدد السيرفرات: {guilds_count}</p>
            <p><a href="/auth/discord/logout" style="color:#ed4245;">تسجيل الخروج</a></p>
          </body>
        </html>
        """
    )


@app.get("/auth/discord/logout")
def logout(request: Request):
    session_id = request.cookies.get("orina_session")
    if session_id:
        SESSIONS.pop(session_id, None)
    res = RedirectResponse(url="/")
    res.delete_cookie("orina_session")
    return res
