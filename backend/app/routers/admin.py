"""Bosh administrator paneli: butun platforma bo'yicha nazorat."""

import asyncio
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import bg
from .. import telegram as tg
from ..auth import admin_user, is_admin
from ..db import get_db
from ..models import Booking, Business, Offer, Slot, Subscription, User
from ..schemas import BroadcastIn, business_out, owner_booking_out, slot_out, user_out
from ..utils import CATEGORIES, as_utc, esc, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"])

# Qayta sotilgan (bo'shagan vaqt e'loni orqali olingan va bekor qilinmagan) bron sharti
_recovered = (Booking.via_offer_id.is_not(None)) & (Booking.status != "cancelled")


async def _count(db: AsyncSession, stmt) -> int:
    return int((await db.execute(stmt)).scalar_one() or 0)


# ------------------------------------------------------------------ umumiy ko'rinish

@router.get("/overview")
async def overview(_: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    now = utcnow()
    week = now - timedelta(days=7)

    users = await _count(db, select(func.count(User.id)))
    users_week = await _count(db, select(func.count(User.id)).where(User.created_at >= week))
    blocked_users = await _count(db, select(func.count(User.id)).where(User.is_blocked.is_(True)))
    biz_total = await _count(db, select(func.count(Business.id)))
    biz_blocked = await _count(db, select(func.count(Business.id)).where(Business.is_active.is_(False)))
    subs = await _count(db, select(func.count(Subscription.id)))

    b = (
        await db.execute(
            select(
                func.count(Booking.id),
                func.sum(case((Booking.status == "active", 1), else_=0)),
                func.sum(case((Booking.status == "cancelled", 1), else_=0)),
                func.sum(case((Booking.status == "completed", 1), else_=0)),
                func.sum(case((Booking.status == "no_show", 1), else_=0)),
                func.sum(case((_recovered, 1), else_=0)),
                func.sum(case((_recovered, Slot.price), else_=0)),
                func.sum(case((Booking.created_at >= week, 1), else_=0)),
            ).join(Slot, Slot.id == Booking.slot_id)
        )
    ).one()
    offers = await _count(db, select(func.count(Offer.id)))
    offers_sent = await _count(db, select(func.coalesce(func.sum(Offer.sent_count), 0)))
    upcoming = dict(
        (
            await db.execute(
                select(Slot.status, func.count(Slot.id)).where(Slot.start_at > now).group_by(Slot.status)
            )
        ).all()
    )
    lost = (
        await db.execute(
            select(func.count(func.distinct(Slot.id)), func.coalesce(func.sum(Slot.price), 0))
            .where(Slot.status == "free", Slot.start_at <= now, Slot.release_count > 0)
        )
    ).one()

    top = (
        await db.execute(
            select(Business.id, Business.name, Business.category, func.count(Booking.id),
                   func.coalesce(func.sum(Slot.price), 0))
            .select_from(Business)
            .join(Slot, Slot.business_id == Business.id)
            .join(Booking, Booking.slot_id == Slot.id)
            .where(_recovered)
            .group_by(Business.id, Business.name, Business.category)
            .order_by(func.coalesce(func.sum(Slot.price), 0).desc())
            .limit(5)
        )
    ).all()

    recovered = int(b[5] or 0)
    return {
        "users": users,
        "users_week": users_week,
        "blocked_users": blocked_users,
        "businesses": biz_total,
        "businesses_blocked": biz_blocked,
        "subscriptions": subs,
        "bookings": int(b[0] or 0),
        "bookings_active": int(b[1] or 0),
        "bookings_cancelled": int(b[2] or 0),
        "bookings_completed": int(b[3] or 0),
        "bookings_no_show": int(b[4] or 0),
        "bookings_week": int(b[7] or 0),
        "recovered": recovered,
        "recovered_revenue": int(b[6] or 0),
        "lost": int(lost[0] or 0),
        "lost_revenue": int(lost[1] or 0),
        "offers": offers,
        "offers_sent": offers_sent,
        "recovery_rate": round(100 * recovered / (recovered + int(lost[0] or 0)))
        if (recovered + int(lost[0] or 0))
        else None,
        "upcoming_free": upcoming.get("free", 0),
        "upcoming_booked": upcoming.get("booked", 0),
        "top": [
            {"id": bid, "name": name, "emoji": CATEGORIES.get(cat, CATEGORIES["boshqa"])[0],
             "recovered": n, "revenue": int(rev)}
            for bid, name, cat, n, rev in top
        ],
    }


# ------------------------------------------------------------------ tashkilotlar

@router.get("/businesses")
async def businesses(
    q: str | None = None,
    _: User = Depends(admin_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Business).join(User, User.id == Business.owner_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Business.name.ilike(like), Business.address.ilike(like), User.username.ilike(like),
                User.first_name.ilike(like))
        )
    items = (await db.execute(stmt.order_by(Business.id.desc()).limit(300))).scalars().unique().all()
    ids = [b.id for b in items]
    if not ids:
        return []
    now = utcnow()

    bstats = {
        row[0]: row[1:]
        for row in (
            await db.execute(
                select(
                    Slot.business_id,
                    func.count(Booking.id),
                    func.sum(case((Booking.status == "cancelled", 1), else_=0)),
                    func.sum(case((_recovered, 1), else_=0)),
                    func.sum(case((_recovered, Slot.price), else_=0)),
                )
                .join(Booking, Booking.slot_id == Slot.id)
                .where(Slot.business_id.in_(ids))
                .group_by(Slot.business_id)
            )
        ).all()
    }
    subs = dict(
        (
            await db.execute(
                select(Subscription.business_id, func.count(Subscription.id))
                .where(Subscription.business_id.in_(ids))
                .group_by(Subscription.business_id)
            )
        ).all()
    )
    upcoming = dict(
        (
            await db.execute(
                select(Slot.business_id, func.count(Slot.id))
                .where(Slot.business_id.in_(ids), Slot.start_at > now)
                .group_by(Slot.business_id)
            )
        ).all()
    )

    out = []
    for biz in items:
        st = bstats.get(biz.id, (0, 0, 0, 0))
        out.append(
            business_out(
                biz,
                owner=user_out(biz.owner),
                created_at=as_utc(biz.created_at).isoformat(),
                stats={
                    "bookings": int(st[0] or 0),
                    "cancelled": int(st[1] or 0),
                    "recovered": int(st[2] or 0),
                    "recovered_revenue": int(st[3] or 0),
                    "subscribers": subs.get(biz.id, 0),
                    "upcoming_slots": upcoming.get(biz.id, 0),
                },
            )
        )
    return out


async def _set_business_active(db: AsyncSession, business_id: int, active: bool) -> dict:
    biz = await db.get(Business, business_id)
    if biz is None:
        raise HTTPException(404, "Tashkilot topilmadi")
    biz.is_active = active
    await db.commit()
    text = (
        f"✅ <b>{esc(biz.name)}</b> qayta faollashtirildi. Mijozlar yana bron qila oladi."
        if active
        else f"⛔ <b>{esc(biz.name)}</b> administrator tomonidan vaqtincha bloklandi.\n"
        "Bo‘sh vaqtlar mijozlarga ko‘rsatilmaydi. Savollar bo‘lsa, administratorga murojaat qiling."
    )
    bg.spawn(tg.send_message(biz.owner.tg_id, text))
    return {"ok": True, "is_active": active}


@router.post("/businesses/{business_id}/block")
async def block_business(business_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_business_active(db, business_id, False)


@router.post("/businesses/{business_id}/unblock")
async def unblock_business(business_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_business_active(db, business_id, True)


# ------------------------------------------------------------------ foydalanuvchilar

@router.get("/users")
async def users(
    q: str | None = None,
    _: User = Depends(admin_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User)
    if q and q.strip():
        term = q.strip().lstrip("@")
        like = f"%{term}%"
        conds = [User.first_name.ilike(like), User.last_name.ilike(like), User.username.ilike(like),
                 User.phone.ilike(like)]
        if term.isdigit():
            conds.append(User.tg_id == int(term))
        stmt = stmt.where(or_(*conds))
    items = (await db.execute(stmt.order_by(User.id.desc()).limit(300))).scalars().all()
    ids = [u.id for u in items]
    if not ids:
        return []
    stats = {
        row[0]: row[1:]
        for row in (
            await db.execute(
                select(
                    Booking.client_id,
                    func.count(Booking.id),
                    func.sum(case(((Booking.status == "cancelled") & (Booking.cancelled_by == "client"), 1), else_=0)),
                    func.sum(case((Booking.status == "no_show", 1), else_=0)),
                    func.sum(case((_recovered, 1), else_=0)),
                )
                .where(Booking.client_id.in_(ids), Booking.guest_name.is_(None))
                .group_by(Booking.client_id)
            )
        ).all()
    }
    owned = dict(
        (await db.execute(select(Business.owner_id, Business.name).where(Business.owner_id.in_(ids)))).all()
    )
    out = []
    for u in items:
        st = stats.get(u.id, (0, 0, 0, 0))
        out.append(
            {
                **user_out(u),
                "created_at": as_utc(u.created_at).isoformat(),
                "bot_started": u.bot_started,
                "business": owned.get(u.id),
                "stats": {
                    "bookings": int(st[0] or 0),
                    "cancelled": int(st[1] or 0),
                    "no_show": int(st[2] or 0),
                    "recovered": int(st[3] or 0),
                },
            }
        )
    return out


async def _set_user_blocked(db: AsyncSession, user_id: int, blocked: bool) -> dict:
    u = await db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    if blocked and is_admin(u):
        raise HTTPException(400, "Administratorni bloklab bo‘lmaydi")
    u.is_blocked = blocked
    await db.commit()
    return {"ok": True, "is_blocked": blocked}


async def _set_owner_access(db: AsyncSession, user_id: int, allowed: bool) -> dict:
    u = await db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    u.can_own = allowed
    await db.commit()
    if allowed:
        from ..routers.bot import open_app_kb

        bg.spawn(
            tg.send_message(
                u.tg_id,
                "✅ <b>Sizga tashkilot egasi huquqi berildi</b>\n\n"
                "Mini App → «Biznesim» bo‘limida tashkilotingizni qo‘shing: xizmatlar, ish jadvali, "
                "bronlar va bo‘shagan vaqtlarni qayta sotish statistikasi.",
                open_app_kb("🏢 Biznesim panelini ochish", "tab=biz"),
            )
        )
    return {"ok": True, "can_own": allowed}


@router.post("/users/{user_id}/grant-owner")
async def grant_owner(user_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_owner_access(db, user_id, True)


@router.post("/users/{user_id}/revoke-owner")
async def revoke_owner(user_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_owner_access(db, user_id, False)


@router.post("/users/{user_id}/block")
async def block_user(user_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_user_blocked(db, user_id, True)


@router.post("/users/{user_id}/unblock")
async def unblock_user(user_id: int, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_user_blocked(db, user_id, False)


# ------------------------------------------------------------------ bronlar

@router.get("/bookings")
async def bookings(
    status: str | None = Query(default=None, pattern="^(active|cancelled|completed|no_show|recovered)$"),
    _: User = Depends(admin_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Booking).join(Slot, Slot.id == Booking.slot_id)
    if status == "recovered":
        stmt = stmt.where(_recovered)
    elif status:
        stmt = stmt.where(Booking.status == status)
    rows = (await db.execute(stmt.order_by(Booking.id.desc()).limit(150))).scalars().all()
    return [
        {
            **owner_booking_out(b),
            "created_at": as_utc(b.created_at).isoformat(),
            "cancelled_by": b.cancelled_by,
            "slot": slot_out(b.slot),
        }
        for b in rows
    ]


# ------------------------------------------------------------------ xabar yuborish

@router.post("/broadcast")
async def broadcast(body: BroadcastIn, admin: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    stmt = select(User.tg_id).where(User.is_blocked.is_(False))
    if body.target == "owners":
        stmt = stmt.where(User.id.in_(select(Business.owner_id)))
    elif body.target == "clients":
        stmt = stmt.where(User.id.not_in(select(Business.owner_id)))
    chat_ids = list((await db.execute(stmt)).scalars())
    bg.spawn(_send_broadcast(chat_ids, body.text, admin.tg_id))
    return {"queued": len(chat_ids)}


async def _send_broadcast(chat_ids: list[int], text: str, admin_chat: int) -> None:
    body = f"📢 <b>Bron bot</b>\n\n{esc(text)}"
    results = await asyncio.gather(*(tg.send_message(cid, body) for cid in chat_ids))
    ok = sum(1 for r in results if r)
    await tg.send_message(
        admin_chat, f"✅ Xabar yuborildi: <b>{ok}</b> / {len(chat_ids)}\n(qolganlari botni bloklagan yoki ishga tushirmagan)"
    )


@router.get("/check")
async def check(_: User = Depends(admin_user)):
    return {"ok": True}

