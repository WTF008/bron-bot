import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import services
from . import telegram as tg
from .config import BACKEND_URL, FRONTEND_URL, TELEGRAM_DRY_RUN, WEBHOOK_SECRET
from .db import init_db
from .routers import admin, bot, client, owner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")
# httpx so'rov URL'ini (ichida bot tokeni bor) logga yozmasin
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


async def setup_telegram() -> None:
    """Webhook, buyruqlar va Mini App menyu tugmasini avtomatik sozlash."""
    if TELEGRAM_DRY_RUN or not BACKEND_URL:
        log.info("Telegram sozlash o'tkazib yuborildi (dry-run yoki BACKEND_URL yo'q)")
        return
    ok = await tg.call(
        "setWebhook",
        url=f"{BACKEND_URL}/tg/webhook",
        secret_token=WEBHOOK_SECRET,
        allowed_updates='["message","callback_query"]',
        max_connections=20,
    )
    log.info("setWebhook: %s", ok)
    await tg.call(
        "setMyCommands",
        commands=[
            {"command": "start", "description": "Bosh sahifa"},
            {"command": "bronlarim", "description": "Mening bronlarim"},
            {"command": "biznes", "description": "Tashkilot paneli"},
            {"command": "help", "description": "Yordam"},
        ],
    )
    await tg.call(
        "setMyShortDescription",
        short_description="Salon, klinika, avtoservisga navbat. Bekor qilingan vaqtlar darhol sizga!",
    )
    await tg.call(
        "setMyDescription",
        description=(
            "Bron bot — xizmat ko‘rsatuvchi tashkilotlarga navbat olish.\n\n"
            "🔥 Kimdir bronni bekor qilsa, bo‘shagan vaqt obunachilarga avtomatik e’lon qilinadi. "
            "Birinchi tasdiqlagan mijoz oladi.\n\n"
            "🏢 Tashkilotlar uchun: bo‘sh vaqt sababli yo‘qotiladigan daromad kamayadi."
        ),
    )
    if FRONTEND_URL:
        await tg.call(
            "setChatMenuButton",
            menu_button={"type": "web_app", "text": "📅 Bron", "web_app": {"url": FRONTEND_URL}},
        )


async def expiry_loop() -> None:
    while True:
        try:
            n = await services.expire_old_offers()
            if n:
                log.info("%s ta e'lon muddati tugadi", n)
        except Exception:
            log.exception("expiry_loop xato")
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        await setup_telegram()
    except Exception:
        log.exception("Telegram sozlashda xato")
    task = asyncio.create_task(expiry_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await tg.close()


app = FastAPI(title="Bron bot API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Avtorizatsiya cookie emas, Telegram imzosi orqali
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(client.router)
app.include_router(owner.router)
app.include_router(admin.router)
app.include_router(bot.router)


@app.get("/")
async def root():
    return {"name": "Bron bot API", "status": "ok"}


@app.get("/health")
async def health():
    return {"ok": True}
