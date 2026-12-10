import hashlib
import os
from zoneinfo import ZoneInfo


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


BOT_TOKEN = _env("BOT_TOKEN")
BOT_USERNAME = _env("BOT_USERNAME", "bron1ar_bot").lstrip("@")

# Render avtomatik beradi: https://<service>.onrender.com
BACKEND_URL = (_env("BACKEND_URL") or _env("RENDER_EXTERNAL_URL")).rstrip("/")
FRONTEND_URL = _env("FRONTEND_URL").rstrip("/")

DATABASE_URL = _env("DATABASE_URL", "sqlite+aiosqlite:///./bron.db")

# Webhook so'rovlari faqat Telegram'dan kelishini tekshirish uchun
WEBHOOK_SECRET = _env("WEBHOOK_SECRET") or (
    hashlib.sha256(f"wh:{BOT_TOKEN}".encode()).hexdigest()[:48] if BOT_TOKEN else "dev-secret"
)

# DEV_MODE=1 bo'lsa Telegram'siz (brauzerda) test qilish mumkin: X-Dev-User sarlavhasi bilan
DEV_MODE = _env("DEV_MODE") == "1"

# Telegram'ga haqiqiy so'rov yubormasdan faqat log yozish (testlar uchun)
TELEGRAM_DRY_RUN = _env("TELEGRAM_DRY_RUN") == "1" or not BOT_TOKEN

TZ = ZoneInfo(_env("APP_TZ", "Asia/Tashkent"))

# initData necha soniyagacha yaroqli (7 kun)
INIT_DATA_MAX_AGE = int(_env("INIT_DATA_MAX_AGE", str(7 * 24 * 3600)))

# Bosh adminlar (vergul bilan): ADMIN_TG_IDS=6862946049,123
ADMIN_TG_IDS = {int(x) for x in _env("ADMIN_TG_IDS", "6862946049").split(",") if x.strip().isdigit()}
