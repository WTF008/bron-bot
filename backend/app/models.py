from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bot_started: Mapped[bool] = mapped_column(default=False)
    is_blocked: Mapped[bool] = mapped_column(default=False)
    # Admin bergan «tashkilot egasi» huquqi — faqat shunda «Biznesim» paneli ochiladi
    can_own: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    @property
    def display_name(self) -> str:
        name = " ".join(p for p in [self.first_name, self.last_name] if p).strip()
        return name or (f"@{self.username}" if self.username else f"Mijoz #{self.id}")


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32), default="salon")
    address: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # Ixtiyoriy: bo'sh vaqtlar e'lon qilinadigan kanal (@kanal), bot kanalga admin bo'lishi kerak
    channel: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship(lazy="joined")
    services: Mapped[list["Service"]] = relationship(
        back_populates="business", lazy="selectin", order_by="Service.id"
    )


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    duration_min: Mapped[int] = mapped_column(Integer, default=60)
    price: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(default=True)

    business: Mapped[Business] = relationship(back_populates="services")


class Slot(Base):
    """Tashkilotdagi bitta vaqt oralig'i (masalan, 15:00–16:00 soch olish)."""

    __tablename__ = "slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    master: Mapped[str | None] = mapped_column(String(80), nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[int] = mapped_column(Integer, default=0)
    # free | booked | completed | no_show | closed
    status: Mapped[str] = mapped_column(String(16), default="free", index=True)
    # Necha marta bekor qilinib, qayta e'lon qilingan
    release_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    business: Mapped[Business] = relationship(lazy="joined")
    service: Mapped[Service] = relationship(lazy="joined")


class Offer(Base):
    """Bekor qilingan (bo'shagan) vaqtni e'lon qilish raundi."""

    __tablename__ = "offers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), index=True)
    # open | claimed | expired | withdrawn
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    # client_cancel | business_cancel | manual
    reason: Mapped[str] = mapped_column(String(24), default="client_cancel")
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    claimed_booking_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    slot: Mapped[Slot] = relationship(lazy="joined")


class OfferMessage(Base):
    """E'lon yuborilgan har bir Telegram xabari — band bo'lgach tahrirlash uchun."""

    __tablename__ = "offer_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), index=True)
    chat_id: Mapped[str] = mapped_column(String(64))
    message_id: Mapped[int] = mapped_column(BigInteger)
    is_channel: Mapped[bool] = mapped_column(default=False)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # Bitta slotda faqat bitta faol bron bo'lishi mumkin (DB darajasidagi kafolat)
        Index(
            "uq_active_booking_per_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # active | cancelled | completed | no_show
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    # Bo'shagan vaqt e'loni orqali olingan bo'lsa — "qutqarilgan" bron
    via_offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id"), nullable=True)
    cancelled_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Tashkilot o'zi telefon orqali yozib qo'ygan mijoz (Telegram'siz)
    guest_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    guest_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Bron oldidan eslatma yuborilgan va mijoz «Kelaman» deb tasdiqlagan vaqt
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    slot: Mapped[Slot] = relationship(lazy="joined")
    client: Mapped[User] = relationship(lazy="joined")

    @property
    def is_guest(self) -> bool:
        return bool(self.guest_name)


class Subscription(Base):
    """Mijoz: 'shu joyda bo'sh vaqt chiqsa menga xabar ber'."""

    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("client_id", "business_id", name="uq_sub_client_business"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    # None = istalgan xizmat
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[User] = relationship(lazy="joined")


class SlotWaitlist(Base):
    """Mijoz band vaqtga navbatga turgan: shu vaqt bo'shasa, unga xabar boradi."""

    __tablename__ = "slot_waitlist"
    __table_args__ = (UniqueConstraint("slot_id", "client_id", name="uq_waitlist_slot_client"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    client: Mapped[User] = relationship(lazy="joined")
    slot: Mapped[Slot] = relationship(lazy="joined")


class Mute(Base):
    """Mijoz 🔕 bosgan: bu tashkilotdan bo'sh vaqt e'lonlari kelmasin."""

    __tablename__ = "mutes"
    __table_args__ = (UniqueConstraint("client_id", "business_id", name="uq_mute_client_business"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
