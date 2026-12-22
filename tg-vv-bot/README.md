# Telegram Pair-Portal Bot

Single-process Telegram bot with a web pairing portal. Handles `.ping`,
`.menu`, `.play`, `.pair`, `.status`, `.unlink`, `.vv`, `.autoview`.
View-once saving uses a linked MTProto user session, not the Bot API.

## Deploy to Railway

1. Push this repo to GitHub.
2. Railway → **New Project → Deploy from GitHub repo** → pick the repo.
3. Set env vars in Railway:
   - `BOT_TOKEN` — from @BotFather
   - `WEB_BASE_URL` — public Railway URL, e.g. `https://yourapp.up.railway.app`
   - `PORT` — Railway injects it; leave alone
4. Railway runs `uvicorn web_main:app` from `Procfile`. Wait for build.
5. Open `WEB_BASE_URL/` in a browser, enter your **Telegram user id** and phone,
   then the OTP. After 2FA (if enabled) the session is stored and the user
   client starts.
6. In chat with the bot, use `.status` to confirm, then `.vv` / `.autoview`.

## How linking maps

- Web stores `sessions(phone → session_str)` and `links(user_id → phone)`.
- Bot resolves `user_id → phone → running client` when you run `.vv`.
- `.autoview` is per-user, stored as `settings["autoview:<user_id>"] = on|off`.

## SQLite persistence

`bot.db` is on ephemeral disk by default. To persist:

1. Railway → service → **Volumes → Mount** at `/app/data`.
2. Edit `config.py`: `DB_PATH = "/app/data/bot.db"`.
3. Redeploy.

## Public API pair

`config.py` uses Telegram Web's public `API_ID=2040` / `API_HASH=b184...`.
Shared by many tools → more rate-limits. If `.pair` returns `FLOOD`, create
your own app at https://my.telegram.org and swap `API_ID`/`API_HASH` in
`config.py`. Nothing else changes.

## Local run

```bash
pip install -r requirements.txt
export BOT_TOKEN=...
export WEB_BASE_URL=http://localhost:8000
uvicorn web_main:app --host 0.0.0.0 --port 8000
