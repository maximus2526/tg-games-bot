import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/memologia.db")

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN не задано. Створіть файл .env з BOT_TOKEN=... або передайте змінну оточення."
    )