"""Telegram Mini App initData tekshiruvi va joriy foydalanuvchini aniqlash."""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from .config import ADMIN_TG_IDS, BOT_TOKEN, DEV_MODE, INIT_DATA_MAX_AGE
from .db import IS_SQLITE, get_db
from .models import Business, User


def verify_init_data(init_data: str, bot_token: str = BOT_TOKEN) -> dict:
    """Telegram imzosini tekshiradi va foydalanuvchi ma'lumotini qaytaradi."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        raise HTTPException(401, "initData noto‘g‘ri formatda")
    received_hash = pairs.pop("hash", None)
    if not received_hash or not bot_token:
        raise HTTPException(401, "Imzo yo‘q")

    data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received_hash):
        raise HTTPException(401, "Imzo mos kelmadi")

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        auth_date = 0
    if INIT_DATA_MAX_AGE and time.time() - auth_date > INIT_DATA_MAX_AGE:
        raise HTTPException(401, "Sessiya eskirgan, Mini App’ni qayta oching")

    try:
        return json.loads(pairs["user"])
    except (KeyError, ValueError):
        raise HTTPException(401, "Foydalanuvchi ma’lumoti yo‘q")


async def upsert_user(db: AsyncSession, tg_user: dict) -> User:
    tg_id = int(tg_user["id"])
    user = (await db.execute(select(User).where(User.tg_id == tg_id))).scalar_one_or_none()
    if user is None:
        # Bir vaqtda kelgan parallel so'rovlar dublikat yaratmasligi uchun ON CONFLICT DO NOTHING
        insert = sqlite_insert if IS_SQLITE else pg_insert
        await db.execute(
            insert(User)
            .values(tg_id=tg_id, first_name=(tg_user.get("first_name") or "")[:128])
            .on_conflict_do_nothing(index_elements=["tg_id"])
        )
        user = (await db.execute(select(User).where(User.tg_id == tg_id))).scalar_one()
    user.first_name = (tg_user.get("first_name") or "")[:128]
    user.last_name = (tg_user.get("last_name") or None) and tg_user["last_name"][:128]
    user.username = tg_user.get("username") or None
    if tg_user.get("allows_write_to_pm"):
        user.bot_started = True
    await db.flush()
    return user


async def current_user(
    authorization: str | None = Header(default=None),
    x_dev_user: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    if authorization and authorization.lower().startswith("tma "):
        tg_user = verify_init_data(authorization[4:])
    elif DEV_MODE and x_dev_user:
        # Faqat lokal test uchun: X-Dev-User: 111:Ali
        tid, _, name = x_dev_user.partition(":")
        tg_user = {"id": int(tid), "first_name": name or f"Dev {tid}"}
    else:
        raise HTTPException(401, "Mini App’ni Telegram orqali oching")

    user = await upsert_user(db, tg_user)
    await db.commit()
    if user.is_blocked and not is_admin(user):
        raise HTTPException(403, {"code": "blocked", "message": "Hisobingiz administrator tomonidan bloklangan"})
    return user


def is_admin(user: User) -> bool:
    return user.tg_id in ADMIN_TG_IDS


def can_own(user: User) -> bool:
    return is_admin(user) or bool(user.can_own)


async def owner_user(user: User = Depends(current_user)) -> User:
    """«Biznesim» paneli faqat admin ruxsat bergan foydalanuvchilar uchun."""
    if not can_own(user):
        raise HTTPException(
            403, {"code": "no_owner_access", "message": "Bu bo‘lim faqat administrator ruxsat bergan tashkilotlar uchun"}
        )
    return user


async def admin_user(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(403, "Faqat administrator uchun")
    return user


async def owner_business(
    user: User = Depends(owner_user), db: AsyncSession = Depends(get_db)
) -> Business:
    biz = (await db.execute(select(Business).where(Business.owner_id == user.id))).scalar_one_or_none()
    if biz is None:
        raise HTTPException(404, "Sizda hali tashkilot yo‘q")
    if not biz.is_active:
        raise HTTPException(403, {"code": "biz_blocked", "message": "Tashkilotingiz administrator tomonidan bloklangan"})
    return biz
