import os

API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEB_BASE_URL = os.environ.get("WEB_BASE_URL", "http://localhost:8000")

PREFIXES = [".", "/"]
TEMP_DIR = "downloads"
SAVED_CHAT = "me"
DB_PATH = "bot.db"
