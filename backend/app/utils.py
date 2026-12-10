import html
from datetime import date, datetime, time, timedelta, timezone

from .config import TZ

WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
MONTHS = [
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
]

CATEGORIES = {
    "salon": ("💇", "Go‘zallik saloni"),
    "barber": ("💈", "Barbershop"),
    "klinika": ("🩺", "Klinika"),
    "stomatologiya": ("🦷", "Stomatologiya"),
    "avtoservis": ("🚗", "Avtoservis"),
    "fitness": ("🏋️", "Fitnes / sport"),
    "boshqa": ("📍", "Boshqa xizmat"),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """SQLite naive datetime qaytaradi — uni UTC deb belgilaymiz."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local(dt: datetime) -> datetime:
    return as_utc(dt).astimezone(TZ)


def local_to_utc(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=TZ).astimezone(timezone.utc)


def local_day_bounds(d: date) -> tuple[datetime, datetime]:
    start = local_to_utc(d, time(0, 0))
    return start, start + timedelta(days=1)


def today_local() -> date:
    return utcnow().astimezone(TZ).date()


def fmt_price(amount: int) -> str:
    return f"{amount:,}".replace(",", " ") + " so‘m"


def fmt_when(dt: datetime) -> str:
    """'Bugun, 15:00' / 'Ertaga, 09:30' / 'Shanba, 14-dekabr, 11:00'."""
    loc = to_local(dt)
    today = today_local()
    hm = loc.strftime("%H:%M")
    if loc.date() == today:
        return f"Bugun, {hm}"
    if loc.date() == today + timedelta(days=1):
        return f"Ertaga, {hm}"
    return f"{WEEKDAYS[loc.weekday()]}, {loc.day}-{MONTHS[loc.month - 1]}, {hm}"


def esc(s: str | None) -> str:
    return html.escape(s or "", quote=False)


def category_label(key: str) -> str:
    emoji, label = CATEGORIES.get(key, CATEGORIES["boshqa"])
    return f"{emoji} {label}"
