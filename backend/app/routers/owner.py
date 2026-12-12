"""Tashkilot egasi uchun API: profil, xizmatlar, jadval (slotlar), statistika."""

from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import bg, services
from ..auth import current_user, owner_business, owner_user
from ..db import get_db
from ..models import Booking, Business, Offer, Service, Slot, SlotWaitlist, Subscription, User
from ..schemas import (
    BulkSlotsIn,
    BusinessIn,
    BusinessPatch,
    ManualBookIn,
    ServiceIn,
    ServicePatch,
    business_out,
    owner_booking_out,
    service_out,
    slot_out,
)
from ..utils import as_utc, local_day_bounds, local_to_utc, to_local, today_local, utcnow

router = APIRouter(prefix="/api/owner", tags=["owner"])


def _err(e: services.BookingError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


async def _own_slot(db: AsyncSession, biz: Business, slot_id: int) -> Slot:
    slot = await db.get(Slot, slot_id)
    if slot is None or slot.business_id != biz.id:
        raise HTTPException(404, "Vaqt topilmadi")
    return slot


async def _active_booking(db: AsyncSession, slot_id: int) -> Booking | None:
    return (
        await db.execute(
            select(Booking).where(Booking.slot_id == slot_id, Booking.status == "active")
        )
    ).scalar_one_or_none()


# ------------------------------------------------------------------ tashkilot

@router.get("/business")
async def get_my_business(user: User = Depends(owner_user), db: AsyncSession = Depends(get_db)):
    biz = (await db.execute(select(Business).where(Business.owner_id == user.id))).scalar_one_or_none()
    if biz is None:
        return {"business": None}
    subs = (
        await db.execute(select(func.count(Subscription.id)).where(Subscription.business_id == biz.id))
    ).scalar_one()
    return {"business": business_out(biz, subscribers=subs)}


@router.post("/business")
async def create_business(
    body: BusinessIn, user: User = Depends(owner_user), db: AsyncSession = Depends(get_db)
):
    exists = (await db.execute(select(Business.id).where(Business.owner_id == user.id))).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "Sizda allaqachon tashkilot bor")
    biz = Business(owner_id=user.id, **body.model_dump())
    db.add(biz)
    await db.commit()
    await db.refresh(biz, attribute_names=["services", "owner"])
    return {"business": business_out(biz, subscribers=0)}


@router.patch("/business")
async def update_business(
    body: BusinessPatch, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "name" and not v:
            continue
        setattr(biz, k, v if v is not None or k == "channel" else getattr(biz, k))
    await db.commit()
    return {"business": business_out(biz)}


# ------------------------------------------------------------------ xizmatlar

@router.post("/services")
async def add_service(
    body: ServiceIn, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    svc = Service(business_id=biz.id, **body.model_dump())
    db.add(svc)
    await db.commit()
    return service_out(svc)


@router.patch("/services/{service_id}")
async def edit_service(
    service_id: int,
    body: ServicePatch,
    biz: Business = Depends(owner_business),
    db: AsyncSession = Depends(get_db),
):
    svc = await db.get(Service, service_id)
    if svc is None or svc.business_id != biz.id:
        raise HTTPException(404, "Xizmat topilmadi")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(svc, k, v)
    await db.commit()
    return service_out(svc)


@router.delete("/services/{service_id}")
async def delete_service(
    service_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    svc = await db.get(Service, service_id)
    if svc is None or svc.business_id != biz.id:
        raise HTTPException(404, "Xizmat topilmadi")
    svc.is_active = False
    await db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ jadval

@router.get("/slots/days")
async def slot_days(
    days: int = Query(default=14, ge=1, le=31),
    biz: Business = Depends(owner_business),
    db: AsyncSession = Depends(get_db),
):
    """Kalendar chizig'i uchun: har kun nechta bo'sh / band vaqt bor."""
    start_day = today_local()
    start, _ = local_day_bounds(start_day)
    end = start + timedelta(days=days)
    slots = (
        await db.execute(
            select(Slot.start_at, Slot.status).where(
                Slot.business_id == biz.id, Slot.start_at >= start, Slot.start_at < end
            )
        )
    ).all()
    out = {(start_day + timedelta(days=i)).isoformat(): {"free": 0, "booked": 0} for i in range(days)}
    now = utcnow()
    for start_at, status in slots:
        key = to_local(start_at).date().isoformat()
        if key not in out:
            continue
        if status == "free":
            if as_utc(start_at) > now:
                out[key]["free"] += 1
        else:
            out[key]["booked"] += 1
    return [{"date": k, **v} for k, v in out.items()]


@router.get("/slots")
async def day_slots(
    date: str | None = None,
    biz: Business = Depends(owner_business),
    db: AsyncSession = Depends(get_db),
):
    try:
        day = datetime.strptime(date, "%Y-%m-%d").date() if date else today_local()
    except ValueError:
        raise HTTPException(400, "Sana formati: YYYY-MM-DD")
    start, end = local_day_bounds(day)
    slots = (
        await db.execute(
            select(Slot)
            .where(Slot.business_id == biz.id, Slot.start_at >= start, Slot.start_at < end)
            .order_by(Slot.start_at, Slot.id)
        )
    ).scalars().all()
    ids = [s.id for s in slots]
    bookings: dict[int, Booking] = {}
    if ids:
        rows = (
            await db.execute(
                select(Booking)
                .where(Booking.slot_id.in_(ids), Booking.status != "cancelled")
                .order_by(Booking.id)
            )
        ).scalars().all()
        bookings = {b.slot_id: b for b in rows}
    open_offers = set()
    if ids:
        open_offers = set(
            (
                await db.execute(
                    select(Offer.slot_id).where(Offer.slot_id.in_(ids), Offer.status == "open")
                )
            ).scalars()
        )
    wait_counts = {}
    if ids:
        wait_counts = dict(
            (
                await db.execute(
                    select(SlotWaitlist.slot_id, func.count(SlotWaitlist.id))
                    .where(SlotWaitlist.slot_id.in_(ids))
                    .group_by(SlotWaitlist.slot_id)
                )
            ).all()
        )
    return {
        "date": day.isoformat(),
        "slots": [
            slot_out(
                s,
                booking=owner_booking_out(bookings[s.id]) if s.id in bookings else None,
                announced=s.id in open_offers,
                waitlist_count=wait_counts.get(s.id, 0),
            )
            for s in slots
        ],
    }


@router.post("/slots/bulk")
async def create_slots(
    body: BulkSlotsIn, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    svc = await db.get(Service, body.service_id)
    if svc is None or svc.business_id != biz.id or not svc.is_active:
        raise HTTPException(400, "Xizmatni tanlang")
    t_start = time.fromisoformat(body.start)
    t_end = time.fromisoformat(body.end)
    if t_end <= t_start:
        raise HTTPException(400, "Tugash vaqti boshlanishdan keyin bo‘lishi kerak")
    step = timedelta(minutes=body.step_min or svc.duration_min)
    duration = timedelta(minutes=svc.duration_min)
    price = body.price if body.price is not None else svc.price
    master = (body.master or "").strip() or None
    now = utcnow()

    created = 0
    skipped = 0
    for d in range(body.days):
        day = body.date + timedelta(days=d)
        cur = local_to_utc(day, t_start)
        day_end = local_to_utc(day, t_end)
        day_start, day_next = local_day_bounds(day)
        existing = {
            (as_utc(s), m)
            for s, m in (
                await db.execute(
                    select(Slot.start_at, Slot.master).where(
                        Slot.business_id == biz.id,
                        Slot.service_id == svc.id,
                        Slot.start_at >= day_start,
                        Slot.start_at < day_next,
                    )
                )
            ).all()
        }
        while cur + duration <= day_end:
            if cur <= now or (cur, master) in existing:
                skipped += 1
            else:
                db.add(
                    Slot(
                        business_id=biz.id,
                        service_id=svc.id,
                        master=master,
                        start_at=cur,
                        end_at=cur + duration,
                        price=price,
                    )
                )
                created += 1
                if created >= 300:
                    break
            cur += step
    await db.commit()
    return {"created": created, "skipped": skipped}


@router.delete("/slots/{slot_id}")
async def delete_slot(
    slot_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    slot = await _own_slot(db, biz, slot_id)
    if slot.status != "free":
        raise HTTPException(409, "Band vaqtni o‘chirib bo‘lmaydi — avval bronni bekor qiling")
    has_history = (
        await db.execute(select(func.count(Booking.id)).where(Booking.slot_id == slot_id))
    ).scalar_one()
    if has_history:
        # Statistikani buzmaslik uchun tarixi bor slotni o'chirmaymiz, faqat yopamiz
        slot.status = "closed"
        await db.execute(
            Offer.__table__.update()
            .where(Offer.slot_id == slot_id, Offer.status == "open")
            .values(status="withdrawn")
        )
    else:
        await db.execute(Offer.__table__.delete().where(Offer.slot_id == slot_id))
        await db.delete(slot)
    await db.commit()
    return {"ok": True}


@router.post("/slots/{slot_id}/release")
async def release_slot(
    slot_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    """Mijoz qo'ng'iroq qilib bekor qildi / kelmaydi — vaqtni bo'shatib, avtomatik e'lon qilish."""
    slot = await _own_slot(db, biz, slot_id)
    booking = await _active_booking(db, slot_id)
    if booking is None:
        raise HTTPException(409, "Bu vaqtda faol bron yo‘q")
    try:
        offer = await services.cancel_booking(db, booking, by="business")
    except services.BookingError as e:
        raise _err(e)
    bg.spawn(services.after_cancel(booking.id, offer.id, by="business"))
    await db.refresh(slot)
    return slot_out(slot, booking=None, announced=True)


@router.post("/slots/{slot_id}/announce")
async def announce_slot(
    slot_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    """Bo'sh vaqtni qo'lda obunachilarga e'lon qilish."""
    slot = await _own_slot(db, biz, slot_id)
    try:
        offer = await services.create_manual_offer(db, slot)
    except services.BookingError as e:
        raise _err(e)
    bg.spawn(services.broadcast_offer(offer.id, notify_owner="📣 <b>Bo‘sh vaqt e’lon qilindi</b>"))
    return {"ok": True}


@router.post("/slots/{slot_id}/manual-book")
async def manual_book(
    slot_id: int,
    body: ManualBookIn,
    user: User = Depends(current_user),
    biz: Business = Depends(owner_business),
    db: AsyncSession = Depends(get_db),
):
    """Telefon orqali yozilgan mijozni jadvalga kiritish."""
    await _own_slot(db, biz, slot_id)
    try:
        booking, closed = await services.claim_slot(
            db, slot_id, user, guest_name=body.name.strip(), guest_phone=body.phone.strip()
        )
    except services.BookingError as e:
        raise _err(e)
    bg.spawn(services.after_claim(booking.id, closed))
    return {"ok": True, "booking": owner_booking_out(booking)}


async def _finish(db: AsyncSession, biz: Business, slot_id: int, status: str) -> dict:
    slot = await _own_slot(db, biz, slot_id)
    booking = await _active_booking(db, slot_id)
    if booking is None:
        raise HTTPException(409, "Bu vaqtda faol bron yo‘q")
    booking.status = status
    slot.status = status
    await db.commit()
    return {"ok": True}


@router.post("/slots/{slot_id}/complete")
async def complete_slot(
    slot_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    return await _finish(db, biz, slot_id, "completed")


@router.post("/slots/{slot_id}/no-show")
async def no_show_slot(
    slot_id: int, biz: Business = Depends(owner_business), db: AsyncSession = Depends(get_db)
):
    return await _finish(db, biz, slot_id, "no_show")


# ------------------------------------------------------------------ statistika

@router.get("/stats")
async def stats(
    days: int = Query(default=30, ge=1, le=365),
    biz: Business = Depends(owner_business),
    db: AsyncSession = Depends(get_db),
):
    now = utcnow()
    since = now - timedelta(days=days)

    bookings = (
        await db.execute(
            select(Booking)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(Slot.business_id == biz.id, Booking.created_at >= since)
        )
    ).scalars().all()
    offers = (
        await db.execute(
            select(Offer)
            .join(Slot, Slot.id == Offer.slot_id)
            .where(Slot.business_id == biz.id, Offer.created_at >= since)
            .order_by(Offer.id.desc())
        )
    ).scalars().all()

    cancelled = [b for b in bookings if b.status == "cancelled"]
    reminded = [b for b in bookings if b.reminded_at is not None]
    confirmed = [b for b in reminded if b.confirmed_at is not None]
    # Eslatmadan keyin oldindan bekor qilingan — vaqt qayta sotish uchun bo'shadi
    early_cancel = [
        b for b in reminded
        if b.status == "cancelled" and b.cancelled_at and as_utc(b.cancelled_at) >= as_utc(b.reminded_at)
    ]
    recovered = [b for b in bookings if b.via_offer_id is not None and b.status != "cancelled"]
    recovered_revenue = sum(b.slot.price for b in recovered)

    # Bo'shab, hech kim olmagan va vaqti o'tib ketgan slotlar — yo'qotilgan daromad
    lost_slots = {}
    for o in offers:
        s = o.slot
        if s.status == "free" and as_utc(s.start_at) <= now:
            lost_slots[s.id] = s
    lost_revenue = sum(s.price for s in lost_slots.values())
    pending = {o.slot_id for o in offers if o.status == "open" and as_utc(o.slot.start_at) > now}

    upcoming = (
        await db.execute(
            select(Slot.status, func.count(Slot.id))
            .where(Slot.business_id == biz.id, Slot.start_at > now)
            .group_by(Slot.status)
        )
    ).all()
    upcoming_map = dict(upcoming)
    subs = (
        await db.execute(select(func.count(Subscription.id)).where(Subscription.business_id == biz.id))
    ).scalar_one()

    decided = len(recovered) + len(lost_slots)
    # Oxirgi e'lonlar tarixi
    booking_by_id = {b.id: b for b in bookings}
    events = []
    for o in offers[:15]:
        winner = booking_by_id.get(o.claimed_booking_id) if o.claimed_booking_id else None
        if winner is None and o.claimed_booking_id:
            winner = await db.get(Booking, o.claimed_booking_id)
        events.append(
            {
                "id": o.id,
                "status": o.status
                if not (o.status == "open" and as_utc(o.slot.start_at) <= now)
                else "expired",
                "reason": o.reason,
                "sent_count": o.sent_count,
                "created_at": as_utc(o.created_at).isoformat(),
                "claimed_at": as_utc(o.claimed_at).isoformat() if o.claimed_at else None,
                "minutes_to_claim": round((as_utc(o.claimed_at) - as_utc(o.created_at)).total_seconds() / 60, 1)
                if o.claimed_at
                else None,
                "slot": slot_out(o.slot),
                "winner": owner_booking_out(winner)["client"] if winner else None,
            }
        )

    return {
        "period_days": days,
        "bookings": len(bookings),
        "cancelled": len(cancelled),
        "released": len(offers),
        "recovered": len(recovered),
        "recovered_revenue": recovered_revenue,
        "lost": len(lost_slots),
        "lost_revenue": lost_revenue,
        "pending": len(pending),
        "recovery_rate": round(100 * len(recovered) / decided) if decided else None,
        "subscribers": subs,
        "reminded": len(reminded),
        "confirmed": len(confirmed),
        "early_cancel": len(early_cancel),
        "upcoming_free": upcoming_map.get("free", 0),
        "upcoming_booked": upcoming_map.get("booked", 0),
        "events": events,
    }
