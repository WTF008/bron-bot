"""Telegram webhook: /start, /bronlarim, inline 'Band qilish' va 'Bekor qilish' tugmalari."""

import logging

from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy import select

from .. import bg, services
from .. import telegram as tg
from ..auth import can_own, is_admin, upsert_user
from ..config import FRONTEND_URL, WEBHOOK_SECRET
from ..db import SessionLocal
from ..models import Booking, Business, Mute, Slot, Subscription, User
from ..services import BookingError, booked_text, booking_keyboard, cancelled_text, slot_details, taken_text
from ..utils import as_utc, category_label, esc, fmt_when, utcnow

log = logging.getLogger("bot")
router = APIRouter(tags=["bot"])

HELP = (
    "ℹ️ <b>Bron bot qanday ishlaydi?</b>\n\n"
    "👤 <b>Mijozlar uchun</b>\n"
    "• Mini App’da salon, klinika, avtoservis va boshqa joylardan bo‘sh vaqtni tanlab bron qiling.\n"
    "• Yoqqan joyga <b>obuna</b> bo‘ling — kimdir bronni bekor qilsa, bo‘shagan vaqt sizga darhol keladi.\n"
    "• Birinchi bo‘lib <b>«✅ Band qilish»</b>ni bosgan mijoz vaqtni oladi.\n\n"
    "🏢 <b>Tashkilotlar uchun</b>\n"
    "• Mini App → «Biznesim» bo‘limida tashkilot, xizmatlar va ish jadvalini kiriting.\n"
    "• Mijoz bekor qilsa, bo‘sh vaqt avtomatik obunachilarga e’lon qilinadi — yo‘qotiladigan daromad kamayadi.\n\n"
    "Buyruqlar: /bronlarim — mening bronlarim, /biznes — tashkilot paneli"
)


def app_url(params: str = "") -> str:
    return f"{FRONTEND_URL}/{('?' + params) if params else ''}"


def open_app_kb(text: str = "📅 Bo‘sh vaqtlarni ko‘rish", params: str = "") -> dict | None:
    if not FRONTEND_URL:
        return None
    return tg.kb([tg.webapp_btn(text, app_url(params))])


@router.post("/tg/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    if x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(403, "forbidden")
    update = await request.json()
    try:
        if "callback_query" in update:
            await handle_callback(update["callback_query"])
        elif "message" in update:
            await handle_message(update["message"])
    except Exception:
        log.exception("Update xatosi: %s", update.get("update_id"))
    return {"ok": True}


# ------------------------------------------------------------------ xabarlar

async def handle_message(msg: dict) -> None:
    chat = msg.get("chat", {})
    if chat.get("type") != "private" or "from" not in msg:
        return
    chat_id = chat["id"]
    text = (msg.get("text") or "").strip()

    async with SessionLocal() as db:
        user = await upsert_user(db, msg["from"])
        user.bot_started = True
        if user.is_blocked and not is_admin(user):
            await db.commit()
            await tg.send_message(chat_id, "⛔ Hisobingiz administrator tomonidan bloklangan.")
            return

        contact = msg.get("contact")
        if contact and contact.get("user_id") == msg["from"]["id"]:
            user.phone = contact.get("phone_number")
            await db.commit()
            await tg.send_message(
                chat_id,
                "✅ Raqamingiz saqlandi. Endi tashkilotlar siz bilan bog‘lana oladi.",
                {"remove_keyboard": True},
            )
            return
        await db.commit()

        if text.startswith("/start"):
            payload = text.split(maxsplit=1)[1] if " " in text else ""
            await cmd_start(db, user, chat_id, payload)
        elif text.startswith("/bronlarim"):
            await cmd_my_bookings(db, user, chat_id)
        elif text.startswith("/admin") and is_admin(user):
            await tg.send_message(
                chat_id,
                "🛡 <b>Admin panel</b>\n\nTashkilotlar, foydalanuvchilar, bronlar, umumiy statistika va xabar yuborish.",
                open_app_kb("🛡 Admin panelni ochish", "tab=admin"),
            )
        elif text.startswith("/biznes") and not can_own(user):
            await tg.send_message(
                chat_id,
                "🏢 «Biznesim» paneli faqat administrator ruxsat bergan tashkilotlar uchun.\n\n"
                "Tashkilotingizni qo‘shmoqchi bo‘lsangiz, administratorga murojaat qiling. "
                f"Sizning Telegram ID: <code>{user.tg_id}</code>",
            )
        elif text.startswith("/biznes"):
            await tg.send_message(
                chat_id,
                "🏢 <b>Tashkilot paneli</b>\n\nXizmatlar, ish jadvali, bronlar va "
                "«qutqarilgan daromad» statistikasi — hammasi Mini App ichida.",
                open_app_kb("🏢 Biznesim panelini ochish", "tab=biz"),
            )
        else:
            await tg.send_message(chat_id, HELP, open_app_kb())


async def cmd_start(db, user: User, chat_id: int, payload: str) -> None:
    if payload.startswith("slot_") and payload[5:].isdigit():
        slot = await db.get(Slot, int(payload[5:]))
        if slot and slot.status == "free" and as_utc(slot.start_at) > utcnow():
            await tg.send_message(
                chat_id,
                f"🔥 <b>Bo‘sh vaqt</b>\n\n{slot_details(slot)}\n\n⚡ Birinchi tasdiqlagan mijoz oladi.",
                services.offer_keyboard(slot.id, private=True),
            )
        elif slot:
            await tg.send_message(chat_id, taken_text(slot), open_app_kb("📅 Boshqa bo‘sh vaqtlar"))
        else:
            await tg.send_message(chat_id, "Bu vaqt topilmadi.", open_app_kb())
        return

    if payload.startswith("b_") and payload[2:].isdigit():
        biz = await db.get(Business, int(payload[2:]))
        if biz:
            await tg.send_message(
                chat_id,
                f"🏢 <b>{esc(biz.name)}</b>\n{category_label(biz.category)}"
                + (f"\n📍 {esc(biz.address)}" if biz.address else ""),
                open_app_kb("📅 Bo‘sh vaqtlarni ko‘rish", f"business={biz.id}"),
            )
            return

    name = esc(user.first_name) or "do‘stim"
    await tg.send_message(
        chat_id,
        f"Assalomu alaykum, {name}! 👋\n\n"
        "<b>Bron bot</b> — salon, klinika, avtoservis va boshqa xizmatlarga navbat olish uchun.\n\n"
        "🔥 Kimdir bronni bekor qilsa, bo‘shagan vaqt obunachilarga darhol e’lon qilinadi — "
        "birinchi tasdiqlagan mijoz oladi.\n\n"
        "Pastdagi tugma orqali bo‘sh vaqtlarni ko‘ring 👇",
        open_app_kb(),
    )
    if not user.phone:
        await tg.send_message(
            chat_id,
            "📱 Tashkilot siz bilan bog‘lana olishi uchun raqamingizni yuborishingiz mumkin (ixtiyoriy):",
            {
                "keyboard": [[{"text": "📱 Raqamni yuborish", "request_contact": True}]],
                "resize_keyboard": True,
                "one_time_keyboard": True,
            },
        )


async def cmd_my_bookings(db, user: User, chat_id: int) -> None:
    rows = (
        await db.execute(
            select(Booking)
            .join(Slot, Slot.id == Booking.slot_id)
            .where(
                Booking.client_id == user.id,
                Booking.status == "active",
                Booking.guest_name.is_(None),
                Slot.start_at > utcnow(),
            )
            .order_by(Slot.start_at)
            .limit(10)
        )
    ).scalars().all()
    if not rows:
        await tg.send_message(chat_id, "Sizda faol bron yo‘q.", open_app_kb())
        return
    await tg.send_message(chat_id, f"📋 <b>Faol bronlaringiz: {len(rows)} ta</b>")
    for b in rows:
        await tg.send_message(chat_id, slot_details(b.slot), booking_keyboard(b.id))


# ------------------------------------------------------------------ tugmalar

async def handle_callback(cq: dict) -> None:
    data = cq.get("data") or ""
    cq_id = cq["id"]
    msg = cq.get("message") or {}
    chat_id = msg.get("chat", {}).get("id")
    message_id = msg.get("message_id")
    is_private = msg.get("chat", {}).get("type") == "private"
    action, _, arg = data.partition(":")

    async with SessionLocal() as db:
        user = await upsert_user(db, cq["from"])
        if is_private:
            user.bot_started = True
        await db.commit()
        if user.is_blocked and not is_admin(user):
            await tg.answer_callback(cq_id, "⛔ Hisobingiz bloklangan", show_alert=True)
            return

        if action == "claim" and arg.isdigit():
            try:
                booking, closed = await services.claim_slot(db, int(arg), user)
            except BookingError as e:
                await tg.answer_callback(cq_id, e.message, show_alert=True)
                if e.code in ("taken", "expired") and chat_id and message_id:
                    slot = await db.get(Slot, int(arg))
                    if slot:
                        await tg.edit_message_text(chat_id, message_id, taken_text(slot)
                                                   if e.code == "taken" else services.expired_text(slot))
                return
            await tg.answer_callback(cq_id, "🎉 Vaqt sizniki!")
            if chat_id and message_id and is_private:
                await tg.edit_message_text(
                    chat_id, message_id, booked_text(booking.slot, booking.via_offer_id is not None),
                    booking_keyboard(booking.id),
                )
            bg.spawn(services.after_claim(booking.id, closed, notify_client=not is_private))
            return

        if action == "cancel" and arg.isdigit():
            booking = await db.get(Booking, int(arg))
            if booking is None or booking.client_id != user.id or booking.status != "active":
                await tg.answer_callback(cq_id, "Bu bron faol emas", show_alert=True)
                return
            await tg.answer_callback(cq_id)
            await tg.send_message(
                chat_id,
                f"❓ <b>Bronni bekor qilasizmi?</b>\n\n{slot_details(booking.slot, with_address=False)}",
                tg.kb(
                    [
                        tg.btn("Ha, bekor qilaman", f"cancelok:{booking.id}"),
                        tg.btn("Yo‘q", "keep:0"),
                    ]
                ),
            )
            return

        if action == "cancelok" and arg.isdigit():
            booking = await db.get(Booking, int(arg))
            if booking is None or booking.client_id != user.id:
                await tg.answer_callback(cq_id, "Bron topilmadi", show_alert=True)
                return
            try:
                offer = await services.cancel_booking(db, booking, by="client")
            except BookingError as e:
                await tg.answer_callback(cq_id, e.message, show_alert=True)
                return
            await tg.answer_callback(cq_id, "Bron bekor qilindi")
            details = f"🔹 {esc(booking.slot.service.name)} · {fmt_when(booking.slot.start_at)}"
            await tg.edit_message_text(
                chat_id, message_id, cancelled_text(esc(booking.slot.business.name), details)
            )
            bg.spawn(services.after_cancel(booking.id, offer.id, by="client", notify_client=False))
            return

        if action == "confirm" and arg.isdigit():
            booking = await db.get(Booking, int(arg))
            if booking is None or booking.client_id != user.id or booking.status != "active":
                await tg.answer_callback(cq_id, "Bu bron faol emas", show_alert=True)
                return
            booking.confirmed_at = utcnow()
            await db.commit()
            await tg.answer_callback(cq_id, "Rahmat! Sizni kutamiz 🙌")
            if chat_id and message_id:
                await tg.edit_message_text(
                    chat_id,
                    message_id,
                    f"✅ <b>Tashrifingiz tasdiqlandi</b>\n\n{slot_details(booking.slot)}\n\n"
                    "Rejangiz o‘zgarsa, bekor qilishni unutmang.",
                    booking_keyboard(booking.id),
                )
            return

        if action == "mute" and arg.isdigit():
            biz_id = int(arg)
            exists = (
                await db.execute(select(Mute.id).where(Mute.client_id == user.id, Mute.business_id == biz_id))
            ).scalar_one_or_none()
            if not exists:
                db.add(Mute(client_id=user.id, business_id=biz_id))
            await db.execute(
                Subscription.__table__.delete().where(
                    Subscription.client_id == user.id, Subscription.business_id == biz_id
                )
            )
            await db.commit()
            await tg.answer_callback(
                cq_id, "🔕 Bu joydan bo‘sh vaqt e’lonlari endi kelmaydi. Mini App’da qayta obuna bo‘lish mumkin.",
                show_alert=True,
            )
            return

        if action == "keep":
            await tg.answer_callback(cq_id, "Bron saqlab qolindi 👍")
            if chat_id and message_id:
                await tg.edit_message_text(chat_id, message_id, "👍 Bron saqlab qolindi.")
            return

        await tg.answer_callback(cq_id)
