import asyncio
import os
import time
from typing import Optional

from pyrogram import Client, filters
from pyrogram.errors import FloodWait
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from yt_dlp import YoutubeDL

import config
import db

# phone -> running user Client (MTProto session)
USER_CLIENTS: dict[str, Client] = {}

bot = Client(
    "bot_main",
    api_id=config.API_ID,
    api_hash=config.API_HASH,
    bot_token=config.BOT_TOKEN,
    in_memory=True,
)


# ============================================================
# SESSION PLUMBING
# ============================================================
def get_user_client_for_user(user_id) -> Optional[Client]:
    link = db.get_link(str(user_id))
    if not link:
        return None
    return USER_CLIENTS.get(link["phone"])


async def start_user_client(phone: str, session_str: str) -> Client:
    uc = Client(
        f"user_{phone}",
        api_id=config.API_ID,
        api_hash=config.API_HASH,
        session_string=session_str,
        in_memory=True,
    )
    await uc.start()
    uc.add_handler(filters.create(lambda _, __, m: True)(auto_view_handler))
    USER_CLIENTS[phone] = uc
    return uc


def is_view_once(media) -> bool:
    if not media:
        return False
    return bool(
        getattr(media, "ttl_seconds", None)
        or getattr(media, "view_once", False)
    )


# ============================================================
# COMMANDS
# ============================================================
@bot.on_message(filters.command("ping", prefixes=config.PREFIXES))
async def ping_handler(client: Client, message: Message):
    t0 = time.time()
    r = await message.reply_text("🏓 Pinging...")
    ms = (time.time() - t0) * 1000
    await r.edit_text(f"🏓 **Pong!**\nLatency: `{ms:.2f} ms`")


@bot.on_message(filters.command("id", prefixes=config.PREFIXES))
async def id_handler(client: Client, message: Message):
    await message.reply_text(f"Your Telegram user id: `{message.from_user.id}`")


@bot.on_message(filters.command("menu", prefixes=config.PREFIXES))
async def menu_handler(client: Client, message: Message):
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📌 .ping", callback_data="ping"),
         InlineKeyboardButton("🎵 .play", callback_data="play")],
        [InlineKeyboardButton("🖼️ .vv", callback_data="vv"),
         InlineKeyboardButton("🔄 .autoview", callback_data="autoview")],
        [InlineKeyboardButton("📊 .status", callback_data="status"),
         InlineKeyboardButton("🗑 .unlink", callback_data="unlink")],
    ])
    await message.reply_text(
        "**🤖 Bot Menu**\n\n"
        "`.ping` – latency\n"
        "`.id` – your numeric user id\n"
        "`.play <query>` – YouTube audio\n"
        "`.vv` – reply to view-once media\n"
        "`.autoview` – toggle auto-save (per-user)\n"
        "`.status` – check session link\n"
        "`.unlink` – remove linked session\n"
        "`.pair` – get the web pairing URL",
        reply_markup=kb,
    )


@bot.on_message(filters.command("pair", prefixes=config.PREFIXES))
async def pair_handler(client: Client, message: Message):
    await message.reply_text(
        f"🔗 **Pair via the web portal:**\n{config.WEB_BASE_URL}/\n\n"
        "Open it, enter your numeric user id (send `.id` here to get it) "
        "and your phone number, then the OTP.\n"
        "After linking, run `.status` to confirm."
    )


@bot.on_message(filters.command("status", prefixes=config.PREFIXES) & filters.private)
async def status_handler(client: Client, message: Message):
    uid = str(message.from_user.id)
    link = db.get_link(uid)
    if not link:
        return await message.reply_text(
            f"❌ Not linked. Open {config.WEB_BASE_URL}/ to pair."
        )
    phone = link["phone"]
    active = phone in USER_CLIENTS
    av = db.get_setting(f"autoview:{uid}", "off")
    await message.reply_text(
        f"✅ Linked phone: `{phone}`\n"
        f"Session active: `{active}`\n"
        f"Auto-view: `{av}`"
    )


@bot.on_message(filters.command("unlink", prefixes=config.PREFIXES) & filters.private)
async def unlink_handler(client: Client, message: Message):
    uid = str(message.from_user.id)
    link = db.get_link(uid)
    if link:
        phone = link["phone"]
        uc = USER_CLIENTS.pop(phone, None)
        if uc:
            try:
                await uc.stop()
            except Exception:
                pass
        db.del_session(phone)
    db.del_link(uid)
    await message.reply_text("🗑 Session removed.")


@bot.on_message(filters.command("vv", prefixes=config.PREFIXES) & filters.private)
async def vv_handler(client: Client, message: Message):
    uid = str(message.from_user.id)
    uc = get_user_client_for_user(uid)
    if not uc:
        return await message.reply_text(
            f"❌ No linked session. Pair at {config.WEB_BASE_URL}/"
        )

    if not message.reply_to_message:
        return await message.reply_text("❌ Reply to a view-once message with `.vv`.")

    replied = message.reply_to_message
    if not is_view_once(replied.media):
        return await message.reply_text("❌ That is not view-once / timed media.")

    status = await message.reply_text("⏳ Downloading...")
    try:
        path = await replied.download()
        if not path:
            return await status.edit_text("❌ Media gone before download.")
        await uc.send_document(
            config.SAVED_CHAT, path, caption="✅ Saved view-once media"
        )
        await status.edit_text("✅ Saved to your Saved Messages.")
        os.remove(path)
    except Exception as e:
        await status.edit_text(f"❌ Failed: `{e}`")


@bot.on_message(filters.command("autoview", prefixes=config.PREFIXES) & filters.private)
async def autoview_handler(client: Client, message: Message):
    uid = str(message.from_user.id)
    key = f"autoview:{uid}"
    cur = db.get_setting(key, "off")
    new = "on" if cur == "off" else "off"
    db.set_setting(key, new)
    await message.reply_text(
        f"Auto-view for you: **{'✅ ON' if new == 'on' else '❌ OFF'}**"
    )


@bot.on_message(filters.command("play", prefixes=config.PREFIXES))
async def play_handler(client: Client, message: Message):
    parts = message.text.split(None, 1)
    query = parts[1].strip() if len(parts) > 1 else None
    if not query:
        return await message.reply_text("Usage: `.play <song or URL>`")

    status = await message.reply_text("🔍 Searching...")
    os.makedirs(config.TEMP_DIR, exist_ok=True)

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(config.TEMP_DIR, "%(title)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=True)
            if "entries" in info:
                info = info["entries"][0]
            path = ydl.prepare_filename(info)
        await status.edit_text("📤 Uploading...")
        await message.reply_audio(
            audio=path,
            title=info.get("title", "Unknown"),
            performer=info.get("uploader", "Unknown"),
            caption="🎵 via `.play`",
        )
        await status.delete()
        os.remove(path)
    except Exception as e:
        await status.edit_text(f"❌ Play failed: `{e}`")


# ============================================================
# AUTO-VIEW HANDLER (per-user, per-phone)
# ============================================================
async def auto_view_handler(client: Client, message: Message):
    phone = None
    for p, c in USER_CLIENTS.items():
        if c is client:
            phone = p
            break
    if not phone:
        return

    with db._conn() as c:
        row = c.execute(
            "SELECT user_id FROM links WHERE phone = ?", (phone,)
        ).fetchone()
    if not row:
        return
    uid = row["user_id"]

    if db.get_setting(f"autoview:{uid}", "off") != "on":
        return
    if message.out or not is_view_once(message.media):
        return

    try:
        path = await message.download()
        if not path:
            return
        await client.send_document(
            config.SAVED_CHAT,
            path,
            caption=f"🔄 Auto-saved from {message.chat.first_name or 'Private'}",
        )
        os.remove(path)
    except FloodWait as e:
        await asyncio.sleep(e.value)
    except Exception:
        pass


# ============================================================
# LIFECYCLE
# ============================================================
async def start_bot():
    db.init_db()
    await bot.start()


async def restore_sessions():
    for row in db.all_sessions():
        try:
            await start_user_client(row["phone"], row["session_str"])
        except Exception:
            pass


async def stop_all():
    try:
        await bot.stop()
    except Exception:
        pass
    for uc in list(USER_CLIENTS.values()):
        try:
            await uc.stop()
        except Exception:
            pass
    USER_CLIENTS.clear()
