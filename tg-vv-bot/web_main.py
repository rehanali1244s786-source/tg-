import re
import secrets
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pyrogram import Client
from pyrogram.errors import SessionPasswordNeeded

import config
import db
import bot_main

# session_id -> {"phone", "user_id", "hash", "client": Client}
PAIR_STATE: dict[str, dict] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    await bot_main.start_bot()
    await bot_main.restore_sessions()
    yield
    await bot_main.stop_all()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

PHONE_RE = re.compile(r"^\+\d{7,15}$")


def _get_pair(request: Request):
    sid = request.cookies.get("sid")
    if not sid or sid not in PAIR_STATE:
        return None, None
    return sid, PAIR_STATE[sid]


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "web_base": config.WEB_BASE_URL},
    )


@app.post("/pair")
async def pair(request: Request, phone: str = Form(...), user_id: str = Form(...)):
    phone = phone.strip()
    user_id = user_id.strip()
    if not PHONE_RE.match(phone):
        return templates.TemplateResponse(
            "index.html",
            {
                "request": request,
                "web_base": config.WEB_BASE_URL,
                "error": "Invalid phone. Use country code, e.g. +923001234567",
            },
            status_code=400,
        )
    if not user_id.isdigit():
        return templates.TemplateResponse(
            "index.html",
            {
                "request": request,
                "web_base": config.WEB_BASE_URL,
                "error": "Telegram numeric user id required.",
            },
            status_code=400,
        )

    sid = secrets.token_hex(16)
    tmp = Client(
        f"pair_{sid[:8]}",
        api_id=config.API_ID,
        api_hash=config.API_HASH,
        in_memory=True,
    )
    await tmp.connect()
    try:
        sent = await tmp.send_code(phone)
    except Exception as e:
        await tmp.disconnect()
        return templates.TemplateResponse(
            "index.html",
            {
                "request": request,
                "web_base": config.WEB_BASE_URL,
                "error": f"send_code failed: {e}",
            },
            status_code=400,
        )

    PAIR_STATE[sid] = {
        "phone": phone,
        "user_id": user_id,
        "hash": sent.phone_code_hash,
        "client": tmp,
    }

    resp = RedirectResponse(url="/otp", status_code=303)
    resp.set_cookie("sid", sid, httponly=True, max_age=600)
    return resp


@app.get("/otp", response_class=HTMLResponse)
async def otp_get(request: Request, needs_password: bool = False):
    return templates.TemplateResponse(
        "pair.html",
        {
            "request": request,
            "needs_password": needs_password,
            "web_base": config.WEB_BASE_URL,
        },
    )


@app.post("/otp")
async def otp_post(
    request: Request,
    code: Optional[str] = Form(None),
    password: Optional[str] = Form(None),
):
    sid, st = _get_pair(request)
    if not sid or not st:
        return templates.TemplateResponse(
            "index.html",
            {
                "request": request,
                "web_base": config.WEB_BASE_URL,
                "error": "Pairing session expired. Start again.",
            },
            status_code=400,
        )

    client: Client = st["client"]
    phone = st["phone"]
    user_id = st["user_id"]

    try:
        if password:
            await client.check_password(password)
        else:
            try:
                await client.sign_in(phone, st["hash"], code)
            except SessionPasswordNeeded:
                return templates.TemplateResponse(
                    "pair.html",
                    {
                        "request": request,
                        "needs_password": True,
                        "web_base": config.WEB_BASE_URL,
                        "error": "2FA enabled — enter your password.",
                    },
                    status_code=200,
                )

        session_str = await client.export_session_string()
        await client.disconnect()
    except Exception as e:
        return templates.TemplateResponse(
            "pair.html",
            {
                "request": request,
                "needs_password": False,
                "web_base": config.WEB_BASE_URL,
                "error": f"Sign-in failed: {e}",
            },
            status_code=400,
        )

    PAIR_STATE.pop(sid, None)

    db.put_session(phone, session_str)
    db.put_link(user_id, phone)
    await bot_main.start_user_client(phone, session_str)

    return RedirectResponse(url="/success", status_code=303)


@app.get("/success", response_class=HTMLResponse)
async def success(request: Request):
    return templates.TemplateResponse(
        "success.html",
        {"request": request, "web_base": config.WEB_BASE_URL},
    )


@app.get("/healthz")
async def healthz():
    return {"ok": True}
