"""Mijoz uchun API: joylar, bo'sh vaqtlar, bron qilish, bekor qilish, obuna."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import bg, services
from ..auth import current_user
from ..db import get_db
from ..models import Booking, Business, Mute, Slot, SlotWaitlist, Subscription, User
from ..schemas import SubscribeIn, booking_out, business_out, slot_out, user_out
from ..utils import CATEGORIES, as_utc, utcnow

router = APIRouter(prefix="/api", tags=["client"])


@router.get("/me")
async def me(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):  # noqa: D103
    biz = (await db.execute(select(Business).where(Business.owner_id == user.id))).scalar_one_or_none()
    return {"user": user_out(user), "business": business_out(biz) if biz else None}


@router.get("/categories")
async def categories():
    return [{"key": k, "emoji": e, "label": label} for k, (e, label) in CATEGORIES.items()]


@router.get("/businesses")
async def list_businesses(
    category: str | None = None,
    q: str | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Business).where(Business.is_active.is_(True))
    if category:
        stmt = stmt.where(Business.category == category)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Business.name.ilike(like), Business.address.ilike(like)))
    businesses = (await db.execute(stmt.order_by(Business.id.desc()).limit(100))).scalars().unique().all()

    now = utcnow()
    free_counts = dict(
        (
            await db.execute(
                select(Slot.business_id, func.count(Slot.id))
                .where(Slot.status == "free", Slot.start_at > now, Slot.start_at < now + timedelta(days=7))
                .group_by(Slot.business_id)
            )
        ).all()
    )
    subscribed = set(
        (await db.execute(select(Subscription.business_id).where(Subscription.client_id == user.id))).scalars()
    )
    return [
        business_out(b, free_count=free_counts.get(b.id, 0), subscribed=b.id in subscribed)
        for b in businesses
    ]


@router.get("/businesses/{business_id}")
async def get_business(
    business_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    biz = await db.get(Business, business_id)
    if biz is None or not biz.is_active:
        raise HTTPException(404, "Tashkilot topilmadi")
    sub = (
        await db.execute(
            select(Subscription).where(
                Subscription.business_id == business_id, Subscription.client_id == user.id
            )
        )
    ).scalar_one_or_none()
    subs_count = (
        await db.execute(select(func.count(Subscription.id)).where(Subscription.business_id == business_id))
    ).scalar_one()
    return business_out(
        biz,
        subscribed=sub is not None,
        subscribed_service_id=sub.service_id if sub else None,
        subscribers=subs_count,
        is_owner=biz.owner_id == user.id,
    )


@router.get("/businesses/{business_id}/slots")
async def business_free_slots(
    business_id: int,
    days: int = Query(default=7, ge=1, le=31),
    service_id: int | None = None,
    include_booked: bool = False,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Bo'sh vaqtlar. include_booked=true — band vaqtlar ham (navbatga turish uchun)."""
    biz = await db.get(Business, business_id)
    if biz is None or not biz.is_active:
        return []
    now = utcnow()
    statuses = ["free", "booked"] if include_booked else ["free"]
    stmt = select(Slot).where(
        Slot.business_id == business_id,
        Slot.status.in_(statuses),
        Slot.start_at > now,
        Slot.start_at < now + timedelta(days=days),
    )
    if service_id:
        stmt = stmt.where(Slot.service_id == service_id)
    slots = (await db.execute(stmt.order_by(Slot.start_at).limit(400))).scalars().all()
    if not include_booked:
        return [slot_out(s) for s in slots]

    booked_ids = [s.id for s in slots if s.status == "booked"]
    mine_booked, my_wait, wait_counts = set(), set(), {}
    if booked_ids:
        mine_booked = set(
            (
                await db.execute(
                    select(Booking.slot_id).where(
                        Booking.slot_id.in_(booked_ids), Booking.client_id == user.id, Booking.status == "active"
                    )
                )
            ).scalars()
        )
        my_wait = set(
            (
                await db.execute(
                    select(SlotWaitlist.slot_id).where(
                        SlotWaitlist.slot_id.in_(booked_ids), SlotWaitlist.client_id == user.id
                    )
                )
            ).scalars()
        )
        wait_counts = dict(
            (
                await db.execute(
                    select(SlotWaitlist.slot_id, func.count(SlotWaitlist.id))
                    .where(SlotWaitlist.slot_id.in_(booked_ids))
                    .group_by(SlotWaitlist.slot_id)
                )
            ).all()
        )
    return [
        slot_out(s, mine=s.id in mine_booked, waitlisted=s.id in my_wait, waitlist_count=wait_counts.get(s.id, 0))
        for s in slots
    ]


@router.post("/businesses/{business_id}/subscribe")
async def subscribe(
    business_id: int,
    body: SubscribeIn,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    biz = await db.get(Business, business_id)
    if biz is None:
        raise HTTPException(404, "Tashkilot topilmadi")
    if body.service_id and body.service_id not in {s.id for s in biz.services}:
        raise HTTPException(400, "Xizmat topilmadi")
    sub = (
        await db.execute(
            select(Subscription).where(
                Subscription.business_id == business_id, Subscription.client_id == user.id
            )
        )
    ).scalar_one_or_none()
    if sub is None:
        sub = Subscription(client_id=user.id, business_id=business_id)
        db.add(sub)
    sub.service_id = body.service_id
    await db.execute(Mute.__table__.delete().where(Mute.client_id == user.id, Mute.business_id == business_id))
    await db.commit()
    return {"subscribed": True, "service_id": sub.service_id, "bot_started": user.bot_started}


@router.delete("/businesses/{business_id}/subscribe")
async def unsubscribe(
    business_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    sub = (
        await db.execute(
            select(Subscription).where(
                Subscription.business_id == business_id, Subscription.client_id == user.id
            )
        )
    ).scalar_one_or_none()
    if sub:
        await db.delete(sub)
        await db.commit()
    return {"subscribed": False}


@router.get("/slots/free")
async def free_slots_feed(
    category: str | None = None,
    hot: bool = False,
    days: int = Query(default=3, ge=1, le=14),
    _: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Yaqin kunlardagi barcha bo'sh vaqtlar. Bekor qilinib bo'shaganlar birinchi."""
    now = utcnow()
    stmt = (
        select(Slot)
        .join(Business, Business.id == Slot.business_id)
        .where(
            Business.is_active.is_(True),
            Slot.status == "free",
            Slot.start_at > now,
            Slot.start_at < now + timedelta(days=days),
        )
    )
    if category:
        stmt = stmt.where(Business.category == category)
    if hot:
        stmt = stmt.where(Slot.release_count > 0)
    slots = (
        await db.execute(stmt.order_by(Slot.start_at).limit(200))
    ).scalars().all()
    # Bo'shagan ("hot") vaqtlar yuqorida, keyin vaqt bo'yicha
    slots = sorted(slots, key=lambda s: (0 if (s.release_count or 0) > 0 else 1, s.start_at))
    return [slot_out(s) for s in slots]


@router.get("/slots/{slot_id}")
async def get_slot(slot_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    slot = await db.get(Slot, slot_id)
    if slot is None:
        raise HTTPException(404, "Vaqt topilmadi")
    mine = (
        await db.execute(
            select(Booking.id).where(
                Booking.slot_id == slot_id, Booking.client_id == user.id, Booking.status == "active"
            )
        )
    ).scalar_one_or_none()
    my_wait = (
        await db.execute(
            select(SlotWaitlist.id).where(SlotWaitlist.slot_id == slot_id, SlotWaitlist.client_id == user.id)
        )
    ).scalar_one_or_none()
    wait_count = (
        await db.execute(select(func.count(SlotWaitlist.id)).where(SlotWaitlist.slot_id == slot_id))
    ).scalar_one()
    return slot_out(slot, my_booking_id=mine, waitlisted=my_wait is not None, waitlist_count=wait_count)


@router.post("/slots/{slot_id}/waitlist")
async def join_waitlist(slot_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Band vaqtga navbatga turish: bo'shasa, birinchilardan bo'lib xabar olasiz."""
    slot = await db.get(Slot, slot_id)
    if slot is None or not slot.business.is_active:
        raise HTTPException(404, "Vaqt topilmadi")
    if as_utc(slot.start_at) <= utcnow():
        raise HTTPException(410, {"code": "expired", "message": "Bu vaqt o‘tib ketdi"})
    if slot.status == "free":
        raise HTTPException(409, {"code": "free", "message": "Bu vaqt bo‘sh — uni hoziroq band qilishingiz mumkin"})
    if slot.status != "booked":
        raise HTTPException(409, {"code": "closed", "message": "Bu vaqtga navbat yo‘q"})
    mine = (
        await db.execute(
            select(Booking.id).where(
                Booking.slot_id == slot_id, Booking.client_id == user.id, Booking.status == "active"
            )
        )
    ).scalar_one_or_none()
    if mine:
        raise HTTPException(409, {"code": "already_yours", "message": "Bu vaqt allaqachon sizniki"})
    exists = (
        await db.execute(
            select(SlotWaitlist.id).where(SlotWaitlist.slot_id == slot_id, SlotWaitlist.client_id == user.id)
        )
    ).scalar_one_or_none()
    if not exists:
        db.add(SlotWaitlist(slot_id=slot_id, client_id=user.id))
        await db.commit()
    count = (
        await db.execute(select(func.count(SlotWaitlist.id)).where(SlotWaitlist.slot_id == slot_id))
    ).scalar_one()
    return {"waitlisted": True, "waitlist_count": count, "bot_started": user.bot_started}


@router.delete("/slots/{slot_id}/waitlist")
async def leave_waitlist(slot_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await db.execute(
        SlotWaitlist.__table__.delete().where(SlotWaitlist.slot_id == slot_id, SlotWaitlist.client_id == user.id)
    )
    await db.commit()
    return {"waitlisted": False}


@router.get("/my/waitlist")
async def my_waitlist(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(SlotWaitlist)
            .join(Slot, Slot.id == SlotWaitlist.slot_id)
            .where(SlotWaitlist.client_id == user.id, Slot.start_at > utcnow())
            .order_by(Slot.start_at)
        )
    ).scalars().all()
    return [slot_out(w.slot, waitlisted=True) for w in rows]


@router.post("/slots/{slot_id}/book")
async def book_slot(slot_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    try:
        booking, closed = await services.claim_slot(db, slot_id, user)
    except services.BookingError as e:
        raise HTTPException(e.status, {"code": e.code, "message": e.message})
    bg.spawn(services.after_claim(booking.id, closed))
    return {**booking_out(booking), "bot_started": user.bot_started, "has_phone": bool(user.phone)}


@router.get("/my/bookings")
async def my_bookings(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Booking)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(Booking.client_id == user.id, Booking.guest_name.is_(None))
            .order_by(Slot.start_at.desc())
            .limit(100)
        )
    ).scalars().all()
    now = utcnow()
    upcoming = [b for b in rows if b.status == "active" and as_utc(b.slot.start_at) > now]
    upcoming.sort(key=lambda b: b.slot.start_at)
    history = [b for b in rows if b not in upcoming]
    return {
        "upcoming": [booking_out(b) for b in upcoming],
        "history": [booking_out(b) for b in history[:30]],
    }


@router.post("/bookings/{booking_id}/cancel")
async def cancel_my_booking(
    booking_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
):
    booking = await db.get(Booking, booking_id)
    if booking is None or booking.client_id != user.id or booking.is_guest:
        raise HTTPException(404, "Bron topilmadi")
    try:
        offer = await services.cancel_booking(db, booking, by="client")
    except services.BookingError as e:
        raise HTTPException(e.status, {"code": e.code, "message": e.message})
    bg.spawn(services.after_cancel(booking.id, offer.id, by="client"))
    return {"ok": True, "booking": booking_out(booking)}


@router.get("/my/subscriptions")
async def my_subscriptions(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    subs = (
        await db.execute(select(Subscription).where(Subscription.client_id == user.id))
    ).scalars().all()
    out = []
    for s in subs:
        biz = await db.get(Business, s.business_id)
        if biz:
            out.append({"business": business_out(biz), "service_id": s.service_id})
    return out
