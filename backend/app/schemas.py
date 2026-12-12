"""So'rov modellari va javob serializatorlari."""

from datetime import date

from pydantic import BaseModel, Field, field_validator

from .models import Booking, Business, Service, Slot, User
from .utils import CATEGORIES, as_utc, fmt_when, to_local, utcnow


# ------------------------------------------------------------------ so'rovlar

def normalize_channel(v: str | None) -> str | None:
    if not v or not v.strip():
        return None
    v = v.strip()
    if v.startswith("https://t.me/"):
        v = "@" + v.removeprefix("https://t.me/").strip("/")
    if not v.startswith("@") and not v.lstrip("-").isdigit():
        v = "@" + v
    return v


class BusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: str = "salon"
    address: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=32)
    description: str = Field(default="", max_length=1000)
    channel: str | None = Field(default=None, max_length=64)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        return v if v in CATEGORIES else "boshqa"

    @field_validator("channel")
    @classmethod
    def _channel(cls, v: str | None) -> str | None:
        return normalize_channel(v)


class BusinessPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    category: str | None = None
    address: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    channel: str | None = Field(default=None, max_length=64)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str | None) -> str | None:
        return v if v is None or v in CATEGORIES else "boshqa"

    @field_validator("channel")
    @classmethod
    def _channel(cls, v: str | None) -> str | None:
        return normalize_channel(v)


class ServiceIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    duration_min: int = Field(default=60, ge=5, le=600)
    price: int = Field(default=0, ge=0, le=100_000_000)


class ServicePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    duration_min: int | None = Field(default=None, ge=5, le=600)
    price: int | None = Field(default=None, ge=0, le=100_000_000)


class BulkSlotsIn(BaseModel):
    service_id: int
    date: date
    start: str = Field(pattern=r"^\d{2}:\d{2}$", default="09:00")
    end: str = Field(pattern=r"^\d{2}:\d{2}$", default="18:00")
    step_min: int | None = Field(default=None, ge=5, le=600)
    days: int = Field(default=1, ge=1, le=14)
    master: str | None = Field(default=None, max_length=80)
    price: int | None = Field(default=None, ge=0)


class ManualBookIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(default="", max_length=32)


class BroadcastIn(BaseModel):
    text: str = Field(min_length=2, max_length=3500)
    target: str = Field(default="all", pattern="^(all|owners|clients)$")


class SubscribeIn(BaseModel):
    service_id: int | None = None


# ------------------------------------------------------------------ javoblar

def user_out(u: User) -> dict:
    from .config import ADMIN_TG_IDS

    return {
        "id": u.id,
        "tg_id": u.tg_id,
        "name": u.display_name,
        "username": u.username,
        "phone": u.phone,
        "is_admin": u.tg_id in ADMIN_TG_IDS,
        "can_own": u.tg_id in ADMIN_TG_IDS or bool(u.can_own),
        "is_blocked": bool(u.is_blocked),
    }


def service_out(s: Service) -> dict:
    return {"id": s.id, "name": s.name, "duration_min": s.duration_min, "price": s.price}


def business_out(b: Business, **extra) -> dict:
    emoji, label = CATEGORIES.get(b.category, CATEGORIES["boshqa"])
    return {
        "id": b.id,
        "name": b.name,
        "category": b.category,
        "category_label": label,
        "emoji": emoji,
        "address": b.address,
        "phone": b.phone,
        "description": b.description,
        "channel": b.channel,
        "is_active": b.is_active,
        "services": [service_out(s) for s in b.services if s.is_active],
        **extra,
    }


def slot_out(s: Slot, **extra) -> dict:
    start = to_local(s.start_at)
    end = to_local(s.end_at)
    return {
        "id": s.id,
        "business_id": s.business_id,
        "business_name": s.business.name,
        "business_emoji": CATEGORIES.get(s.business.category, CATEGORIES["boshqa"])[0],
        "category": s.business.category,
        "address": s.business.address,
        "service_id": s.service_id,
        "service_name": s.service.name,
        "duration_min": s.service.duration_min,
        "master": s.master,
        "start_at": as_utc(s.start_at).isoformat(),
        "date": start.date().isoformat(),
        "time": start.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "when": fmt_when(s.start_at),
        "price": s.price,
        "status": s.status,
        "hot": s.status == "free" and (s.release_count or 0) > 0,
        "release_count": s.release_count or 0,
        "is_past": as_utc(s.start_at) <= utcnow(),
        **extra,
    }


def booking_out(b: Booking) -> dict:
    return {
        "id": b.id,
        "status": b.status,
        "recovered": b.via_offer_id is not None,
        "created_at": as_utc(b.created_at).isoformat(),
        "can_cancel": b.status == "active" and as_utc(b.slot.start_at) > utcnow(),
        "confirmed": b.confirmed_at is not None,
        "slot": slot_out(b.slot),
        "business_phone": b.slot.business.phone,
    }


def owner_booking_out(b: Booking) -> dict:
    if b.is_guest:
        client = {"name": b.guest_name, "phone": b.guest_phone, "username": None, "guest": True}
    else:
        client = {
            "name": b.client.display_name,
            "phone": b.client.phone,
            "username": b.client.username,
            "guest": False,
        }
    return {
        "id": b.id,
        "status": b.status,
        "recovered": b.via_offer_id is not None,
        "reminded": b.reminded_at is not None,
        "confirmed": b.confirmed_at is not None,
        "client": client,
    }
