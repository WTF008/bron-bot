"""Asosiy biznes mantiq: bron qilish, bekor qilish, bo'sh vaqtni e'lon qilish."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from . import telegram as tg
from .config import BOT_USERNAME, FRONTEND_URL
from .db import SessionLocal
from .models import Booking, Business, Mute, Offer, OfferMessage, Slot, SlotWaitlist, Subscription, User
from .utils import as_utc, category_label, esc, fmt_price, fmt_when, utcnow

log = logging.getLogger("services")


class BookingError(Exception):
    def __init__(self, message: str, code: str = "error", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


# ------------------------------------------------------------------ matnlar

def slot_details(slot: Slot, with_address: bool = True) -> str:
    biz, svc = slot.business, slot.service
    lines = [
        f"🏢 <b>{esc(biz.name)}</b> · {category_label(biz.category)}",
        f"🔹 {esc(svc.name)}" + (f" · usta: {esc(slot.master)}" if slot.master else ""),
        f"🕒 <b>{fmt_when(slot.start_at)}</b> ({svc.duration_min} daqiqa)",
        f"💰 {fmt_price(slot.price)}",
    ]
    if with_address and biz.address:
        lines.append(f"📍 {esc(biz.address)}")
    return "\n".join(lines)


def booking_contact(booking: Booking) -> str:
    if booking.is_guest:
        parts = [esc(booking.guest_name)]
        if booking.guest_phone:
            parts.append(esc(booking.guest_phone))
        return " · ".join(parts) + " (telefon orqali)"
    return client_contact(booking.client)


def client_contact(user: User) -> str:
    parts = [esc(user.display_name)]
    if user.username:
        parts.append(f"@{esc(user.username)}")
    if user.phone:
        parts.append(esc(user.phone))
    return " · ".join(parts)


def offer_text(slot: Slot) -> str:
    return (
        "🔥 <b>Bo‘sh vaqt chiqdi!</b>\n\n"
        f"{slot_details(slot)}\n\n"
        "⚡ Birinchi tasdiqlagan mijoz oladi — shoshiling!"
    )


def waitlist_offer_text(slot: Slot) -> str:
    return (
        "🔔 <b>Siz navbatda turgan vaqt bo‘shadi!</b>\n\n"
        f"{slot_details(slot)}\n\n"
        "⚡ Birinchi tasdiqlagan mijoz oladi — shoshiling!"
    )


def taken_text(slot: Slot) -> str:
    return (
        "⛔ <b>Bu vaqt allaqachon band qilindi</b>\n\n"
        f"{slot_details(slot, with_address=False)}\n\n"
        "Keyingi bo‘sh vaqtlar haqida ham darhol xabar beramiz."
    )


def expired_text(slot: Slot) -> str:
    return (
        "⌛ <b>Bu taklif muddati o‘tdi</b>\n\n"
        f"{slot_details(slot, with_address=False)}"
    )


def booked_text(slot: Slot, recovered: bool) -> str:
    head = "🎉 <b>Siz band qildingiz!</b>" if recovered else "✅ <b>Bron tasdiqlandi!</b>"
    return (
        f"{head}\n\n{slot_details(slot)}\n\n"
        "Rejangiz o‘zgarsa, iltimos bekor qiling — vaqt navbatdagi mijozga o‘tadi."
    )


def cancelled_text(biz_name: str, details: str) -> str:
    return (
        f"🗑 <b>Bron bekor qilindi</b>\n\n🏢 {biz_name}\n{details}\n\n"
        "Oldindan xabar berganingiz uchun rahmat — bu vaqt navbatdagi mijozlarga taklif qilindi."
    )


def booking_keyboard(booking_id: int) -> dict:
    return tg.kb([tg.btn("❌ Bronni bekor qilish", f"cancel:{booking_id}")])


def offer_keyboard(slot_id: int, private: bool = True, mute_business_id: int | None = None) -> dict:
    if private:
        rows = [[tg.btn("✅ Band qilish", f"claim:{slot_id}")]]
        if FRONTEND_URL:
            rows.append([tg.webapp_btn("📱 Ilovada ko‘rish", f"{FRONTEND_URL}/?slot={slot_id}")])
        if mute_business_id:
            rows.append([tg.btn("🔕 Bu joydan xabar kelmasin", f"mute:{mute_business_id}")])
        return tg.kb(*rows)
    # Kanal postlarida — botga deep-link (foydalanuvchi bot bilan suhbat boshlaydi)
    return tg.kb([tg.url_btn("✅ Band qilish", f"https://t.me/{BOT_USERNAME}?start=slot_{slot_id}")])


# ------------------------------------------------------------------ bron qilish

async def claim_slot(
    db: AsyncSession,
    slot_id: int,
    user: User,
    guest_name: str | None = None,
    guest_phone: str | None = None,
) -> tuple[Booking, list[int]]:
    """Slotni atomik tarzda band qiladi. Birinchi kelgan oladi.

    Qaytaradi: (bron, yopilgan e'lonlar ID ro'yxati)
    """
    now = utcnow()
    user_id = user.id  # rollback'dan keyin obyekt "expire" bo'ladi
    # Shartli UPDATE — Postgres qatorni qulflaydi, ikkinchi so'rov 0 qator qaytaradi
    res = await db.execute(
        update(Slot)
        .where(
            Slot.id == slot_id,
            Slot.status == "free",
            Slot.start_at > now,
            Slot.business_id.in_(select(Business.id).where(Business.is_active.is_(True))),
        )
        .values(status="booked")
        .returning(Slot.id)
        .execution_options(synchronize_session=False)
    )
    if res.scalar_one_or_none() is None:
        await db.rollback()
        slot = await db.get(Slot, slot_id)
        if slot is None:
            raise BookingError("Bunday vaqt topilmadi", "not_found", 404)
        if as_utc(slot.start_at) <= now:
            raise BookingError("Bu vaqt o‘tib ketdi", "expired", 410)
        if not slot.business.is_active:
            raise BookingError("Bu tashkilot vaqtincha faol emas", "biz_inactive", 409)
        mine = (
            await db.execute(
                select(Booking.id).where(
                    Booking.slot_id == slot_id,
                    Booking.client_id == user_id,
                    Booking.status == "active",
                )
            )
        ).scalar_one_or_none()
        if mine:
            raise BookingError("Bu vaqt allaqachon sizniki", "already_yours", 409)
        raise BookingError("Afsus, bu vaqtni boshqa mijoz birinchi bo‘lib band qildi", "taken", 409)

    open_offers = (
        await db.execute(
            select(Offer).where(Offer.slot_id == slot_id, Offer.status == "open").order_by(Offer.id.desc())
        )
    ).scalars().all()

    booking = Booking(
        slot_id=slot_id,
        client_id=user_id,
        via_offer_id=open_offers[0].id if open_offers else None,
        guest_name=guest_name or None,
        guest_phone=guest_phone or None,
    )
    db.add(booking)
    await db.flush()
    await db.execute(
        SlotWaitlist.__table__.delete().where(
            SlotWaitlist.slot_id == slot_id, SlotWaitlist.client_id == user_id
        )
    )
    for i, offer in enumerate(open_offers):
        if i == 0:
            offer.status = "claimed"
            offer.claimed_booking_id = booking.id
            offer.claimed_at = now
        else:
            offer.status = "withdrawn"
    await db.commit()
    await db.refresh(booking)
    return booking, [o.id for o in open_offers]


async def cancel_booking(db: AsyncSession, booking: Booking, by: str) -> Offer:
    """Bronni bekor qiladi, slotni bo'shatadi va e'lon (Offer) yaratadi."""
    if booking.status != "active":
        raise BookingError("Bu bron faol emas", "not_active", 409)
    slot = booking.slot
    now = utcnow()
    if as_utc(slot.start_at) <= now:
        raise BookingError("Boshlanib bo‘lgan bronni bekor qilib bo‘lmaydi", "started", 409)

    booking.status = "cancelled"
    booking.cancelled_by = by
    booking.cancelled_at = now
    slot.status = "free"
    slot.release_count = (slot.release_count or 0) + 1
    offer = Offer(slot_id=slot.id, reason="client_cancel" if by == "client" else "business_cancel")
    db.add(offer)
    await db.commit()
    await db.refresh(offer)
    return offer


async def create_manual_offer(db: AsyncSession, slot: Slot) -> Offer:
    if slot.status != "free":
        raise BookingError("Faqat bo‘sh vaqtni e’lon qilish mumkin", "not_free")
    if as_utc(slot.start_at) <= utcnow():
        raise BookingError("Bu vaqt o‘tib ketgan", "expired")
    # Avvalgi ochiq e'lonlarni yopamiz — yangisi yuboriladi
    await db.execute(
        update(Offer)
        .where(Offer.slot_id == slot.id, Offer.status == "open")
        .values(status="withdrawn")
        .execution_options(synchronize_session=False)
    )
    offer = Offer(slot_id=slot.id, reason="manual")
    db.add(offer)
    await db.commit()
    await db.refresh(offer)
    return offer


# ------------------------------------------------------------------ fon vazifalari

async def broadcast_offer(offer_id: int, exclude_user_id: int | None = None, notify_owner: str | None = None) -> int:
    """Bo'shagan vaqtni obunachilarga va kanalga avtomatik e'lon qiladi."""
    async with SessionLocal() as db:
        offer = await db.get(Offer, offer_id)
        if offer is None or offer.status != "open":
            return 0
        slot = offer.slot
        biz = slot.business
        if not biz.is_active:
            return 0

        recipients = await offer_audience(db, slot, exclude_user_id)
        text_default = offer_text(slot)
        text_waitlist = waitlist_offer_text(slot)

        async def send(chat_id: int, kind: str) -> tuple[int, dict | None]:
            if kind == "waitlist":
                return chat_id, await tg.send_message(chat_id, text_waitlist, offer_keyboard(slot.id))
            return chat_id, await tg.send_message(
                chat_id, text_default, offer_keyboard(slot.id, mute_business_id=biz.id)
            )

        results = await asyncio.gather(*(send(cid, kind) for cid, kind in recipients.items()))
        sent = 0
        for chat_id, msg in results:
            if msg and isinstance(msg, dict):
                db.add(OfferMessage(offer_id=offer.id, chat_id=str(chat_id), message_id=msg["message_id"]))
                sent += 1
        text = text_default

        if biz.channel:
            msg = await tg.send_message(biz.channel, text, offer_keyboard(slot.id, private=False))
            if msg and isinstance(msg, dict):
                db.add(
                    OfferMessage(
                        offer_id=offer.id, chat_id=biz.channel, message_id=msg["message_id"], is_channel=True
                    )
                )

        offer.sent_count = sent
        await db.commit()

        # Agar e'lon yuborilayotgan paytda kimdir band qilib bo'lgan bo'lsa — xabarlarni darhol yangilaymiz
        await db.refresh(offer)
        if offer.status != "open":
            await _close_offer_messages(db, [offer.id], winner_booking_id=offer.claimed_booking_id)

        if notify_owner:
            channel_note = f" va {esc(biz.channel)} kanaliga" if biz.channel else ""
            await tg.send_message(
                biz.owner.tg_id,
                f"{notify_owner}\n\n📣 Bo‘sh vaqt avtomatik e’lon qilindi: "
                f"<b>{sent}</b> ta mijozga{channel_note} yuborildi "
                "(navbatdagilar, obunachilar va avvalgi mijozlaringiz).",
            )
        return sent


PAST_CLIENT_DAYS = 180


async def offer_audience(db: AsyncSession, slot: Slot, exclude_user_id: int | None) -> dict[int, str]:
    """E'lon kimga borishi: {tg_id: 'waitlist' | 'subscriber' | 'past'}.

    1) shu vaqtga navbatga turganlar, 2) tashkilot obunachilari (xizmat mos bo'lsa),
    3) oxirgi 180 kunda shu joyda bron qilgan mijozlar — 🔕 bosganlardan tashqari.
    """
    biz = slot.business
    skip = {biz.owner_id}
    if exclude_user_id:
        skip.add(exclude_user_id)
    muted = set(
        (await db.execute(select(Mute.client_id).where(Mute.business_id == biz.id))).scalars()
    )
    audience: dict[int, str] = {}

    def add(user: User, kind: str) -> None:
        if user.id in skip or user.is_blocked or user.tg_id in audience:
            return
        if kind != "waitlist" and user.id in muted:
            return
        audience[user.tg_id] = kind

    for w in (await db.execute(select(SlotWaitlist).where(SlotWaitlist.slot_id == slot.id))).scalars():
        add(w.client, "waitlist")
    subs = (
        await db.execute(
            select(Subscription).where(
                Subscription.business_id == biz.id,
                or_(Subscription.service_id.is_(None), Subscription.service_id == slot.service_id),
            )
        )
    ).scalars().all()
    for sub in subs:
        add(sub.client, "subscriber")
    since = utcnow() - timedelta(days=PAST_CLIENT_DAYS)
    past = (
        await db.execute(
            select(User)
            .join(Booking, Booking.client_id == User.id)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(Slot.business_id == biz.id, Booking.guest_name.is_(None), Booking.created_at >= since)
            .distinct()
        )
    ).scalars().all()
    for u in past:
        add(u, "past")
    return audience


async def _close_offer_messages(db: AsyncSession, offer_ids: list[int], winner_booking_id: int | None) -> None:
    if not offer_ids:
        return
    msgs = (
        await db.execute(select(OfferMessage).where(OfferMessage.offer_id.in_(offer_ids)))
    ).scalars().all()
    if not msgs:
        return
    slot = None
    winner_chat = None
    if winner_booking_id:
        b = await db.get(Booking, winner_booking_id)
        if b:
            winner_chat = str(b.client.tg_id)
            slot = b.slot
    if slot is None:
        offer = await db.get(Offer, offer_ids[0])
        slot = offer.slot

    async def edit(m: OfferMessage):
        if winner_chat and m.chat_id == winner_chat and not m.is_channel:
            await tg.edit_message_text(
                m.chat_id, m.message_id, booked_text(slot, recovered=True), booking_keyboard(winner_booking_id)
            )
        else:
            await tg.edit_message_text(m.chat_id, m.message_id, taken_text(slot))

    await asyncio.gather(*(edit(m) for m in msgs))


async def after_claim(booking_id: int, closed_offer_ids: list[int], notify_client: bool = True) -> None:
    """Band qilingandan keyin: boshqa e'lonlarni yopish, mijoz va egaga xabar."""
    async with SessionLocal() as db:
        booking = await db.get(Booking, booking_id)
        if booking is None:
            return
        slot = booking.slot
        biz = slot.business
        recovered = booking.via_offer_id is not None

        winner_got_offer_msg = False
        if closed_offer_ids:
            winner_got_offer_msg = (
                await db.execute(
                    select(OfferMessage.id).where(
                        OfferMessage.offer_id.in_(closed_offer_ids),
                        OfferMessage.chat_id == str(booking.client.tg_id),
                        OfferMessage.is_channel.is_(False),
                    )
                )
            ).first() is not None
            await _close_offer_messages(db, closed_offer_ids, winner_booking_id=booking.id)

        if booking.is_guest:
            return  # Tashkilot o'zi yozib qo'ydi — xabar shart emas

        if notify_client and not winner_got_offer_msg:
            await tg.send_message(
                booking.client.tg_id, booked_text(slot, recovered), booking_keyboard(booking.id)
            )

        if biz.owner_id != booking.client_id:
            if recovered:
                text = (
                    "♻️ <b>Bo‘sh vaqt qayta band qilindi!</b>\n\n"
                    f"👤 {client_contact(booking.client)}\n"
                    f"🔹 {esc(slot.service.name)} · {fmt_when(slot.start_at)}\n\n"
                    f"💰 Saqlab qolingan daromad: <b>{fmt_price(slot.price)}</b>"
                )
            else:
                text = (
                    "🆕 <b>Yangi bron</b>\n\n"
                    f"👤 {client_contact(booking.client)}\n"
                    f"🔹 {esc(slot.service.name)} · {fmt_when(slot.start_at)}\n"
                    f"💰 {fmt_price(slot.price)}"
                )
            await tg.send_message(biz.owner.tg_id, text)


async def after_cancel(booking_id: int, offer_id: int, by: str, notify_client: bool = True) -> None:
    """Bekor qilingandan keyin: tegishli tomonga xabar + bo'sh vaqtni e'lon qilish."""
    async with SessionLocal() as db:
        booking = await db.get(Booking, booking_id)
        if booking is None:
            return
        slot = booking.slot
        biz = slot.business
        client_tg = booking.client.tg_id
        details = f"🔹 {esc(slot.service.name)} · {fmt_when(slot.start_at)}"
        client_line = booking_contact(booking)
        biz_name = esc(biz.name)
        same_person = biz.owner_id == booking.client_id
        is_guest = booking.is_guest

    if is_guest:
        owner_note = f"✔️ Bron bekor qilindi\n\n👤 {client_line}\n{details}"
    elif by == "client":
        if notify_client:
            await tg.send_message(
                client_tg,
                cancelled_text(biz_name, details),
            )
        owner_note = None if same_person else (
            f"❌ <b>Mijoz bronni bekor qildi</b>\n\n👤 {client_line}\n{details}"
        )
    else:
        await tg.send_message(
            client_tg,
            f"⚠️ <b>{biz_name}</b> bronningizni bekor qildi.\n\n{details}\n\n"
            "Noqulaylik uchun uzr. Boshqa bo‘sh vaqtni Mini App’da tanlashingiz mumkin.",
        )
        owner_note = f"✔️ Bron bekor qilindi\n\n👤 {client_line}\n{details}"

    # Egaga xabar (e'lon nechta odamga ketgani bilan) broadcast_offer ichida yuboriladi
    await broadcast_offer(offer_id, exclude_user_id=booking.client_id, notify_owner=owner_note)


async def expire_old_offers() -> int:
    """Vaqti o'tgan ochiq e'lonlarni yopadi va xabarlardagi tugmani olib tashlaydi."""
    async with SessionLocal() as db:
        now = utcnow()
        offers = (
            await db.execute(
                select(Offer).join(Slot, Slot.id == Offer.slot_id).where(
                    Offer.status == "open", Slot.start_at <= now
                )
            )
        ).scalars().all()
        for offer in offers:
            offer.status = "expired"
        await db.commit()
        for offer in offers:
            msgs = (
                await db.execute(select(OfferMessage).where(OfferMessage.offer_id == offer.id))
            ).scalars().all()
            for m in msgs:
                await tg.edit_message_text(m.chat_id, m.message_id, expired_text(offer.slot))
        return len(offers)


# ------------------------------------------------------------------ eslatmalar

REMIND_BEFORE = timedelta(hours=24)   # shu oraliqqa kirgan bronlarga eslatma
REMIND_MIN_LEFT = timedelta(minutes=90)  # bundan kam qolgan bo'lsa eslatma ma'nosiz
REMIND_MIN_AGE = timedelta(minutes=60)  # yaqinda qilingan bronga eslatma yubormaymiz


def reminder_text(slot: Slot) -> str:
    return (
        "⏰ <b>Bron eslatmasi</b>\n\n"
        f"{slot_details(slot)}\n\n"
        "Kelasizmi? Rejangiz o‘zgargan bo‘lsa, iltimos hozir bekor qiling — "
        "vaqt navbatdagi mijozga o‘tadi."
    )


def reminder_keyboard(booking_id: int) -> dict:
    return tg.kb(
        [tg.btn("✅ Kelaman", f"confirm:{booking_id}"), tg.btn("❌ Bekor qilish", f"cancel:{booking_id}")]
    )


async def send_due_reminders() -> int:
    """Bron boshlanishidan ~24 soat oldin «Kelasizmi?» eslatmasini yuboradi (har bronga bir marta)."""
    now = utcnow()
    async with SessionLocal() as db:
        due = (
            await db.execute(
                select(Booking)
                .join(Slot, Slot.id == Booking.slot_id)
                .join(Business, Business.id == Slot.business_id)
                .where(
                    Booking.status == "active",
                    Booking.guest_name.is_(None),
                    Booking.reminded_at.is_(None),
                    Booking.created_at <= now - REMIND_MIN_AGE,
                    Slot.start_at > now + REMIND_MIN_LEFT,
                    Slot.start_at <= now + REMIND_BEFORE,
                    Business.is_active.is_(True),
                )
                .limit(200)
            )
        ).scalars().all()
        for b in due:
            b.reminded_at = now  # avval belgilaymiz — ikki marta yuborilmasin
        await db.commit()
        jobs = [
            tg.send_message(b.client.tg_id, reminder_text(b.slot), reminder_keyboard(b.id))
            for b in due
            if not b.client.is_blocked
        ]
        await asyncio.gather(*jobs)
        return len(due)


_tick_lock = asyncio.Lock()


async def run_tick() -> dict:
    """Davriy vazifalar: eslatmalar va vaqti o'tgan e'lonlarni yopish."""
    if _tick_lock.locked():
        return {"skipped": True}
    async with _tick_lock:
        return {"reminders": await send_due_reminders(), "expired_offers": await expire_old_offers()}
