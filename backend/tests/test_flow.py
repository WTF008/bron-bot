"""To'liq oqim testi: bron → bekor → avtomatik e'lon → birinchi tasdiqlagan oladi.

Ishga tushirish:  cd backend && python -m pytest -q
"""

import asyncio
import hashlib
import hmac
import json
import os
import time
from datetime import timedelta
from urllib.parse import urlencode

# Postgres'da sinash: TEST_DATABASE_URL=postgresql://user:pass@localhost/db python -m pytest
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///./test_bron.db")
os.environ["DEV_MODE"] = "1"
os.environ["TELEGRAM_DRY_RUN"] = "1"
os.environ["BOT_TOKEN"] = "123456:TEST_TOKEN"
os.environ["FRONTEND_URL"] = "https://bron-app.netlify.app"

if os.path.exists("test_bron.db"):
    os.remove("test_bron.db")

import httpx  # noqa: E402
import pytest  # noqa: E402

from app import bg  # noqa: E402
from app import telegram as tg  # noqa: E402
from app.config import WEBHOOK_SECRET  # noqa: E402
from app.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.utils import today_local  # noqa: E402

OWNER, A, B, C = "1:Salon egasi", "2:Aziza", "3:Bekzod", "4:Charos"
ADMIN = "5491229635:Admin"


async def grant_owner(api, dev_user: str) -> None:
    """Admin foydalanuvchiga «tashkilot egasi» huquqini beradi."""
    tg_id = int(dev_user.split(":")[0])
    await api.get("/api/me", headers=h(dev_user))
    users = (await api.get(f"/api/admin/users?q={tg_id}", headers=h(ADMIN))).json()
    uid = next(u["id"] for u in users if u["tg_id"] == tg_id)
    r = await api.post(f"/api/admin/users/{uid}/grant-owner", headers=h(ADMIN))
    assert r.json()["can_own"] is True


def h(user: str) -> dict:
    return {"X-Dev-User": user}


def sent(method: str, chat_id=None) -> list[dict]:
    return [
        m for m in tg.SENT
        if m["method"] == method and (chat_id is None or str(m.get("chat_id")) == str(chat_id))
    ]


def make_init_data(user: dict, token: str = "123456:TEST_TOKEN") -> str:
    fields = {"auth_date": str(int(time.time())), "query_id": "AAE", "user": json.dumps(user)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def callback(user_id: int, data: str, message_id: int) -> dict:
    return {
        "update_id": message_id,
        "callback_query": {
            "id": f"cq{user_id}{message_id}",
            "from": {"id": user_id, "first_name": f"U{user_id}"},
            "data": data,
            "message": {"message_id": message_id, "chat": {"id": user_id, "type": "private"}},
        },
    }


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_full_flow():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as api:
        # --- initData imzosi tekshiruvi
        good = make_init_data({"id": 99, "first_name": "Imzo"})
        r = await api.get("/api/me", headers={"Authorization": f"tma {good}"})
        assert r.status_code == 200 and r.json()["user"]["tg_id"] == 99
        bad = make_init_data({"id": 99, "first_name": "Imzo"}, token="1:WRONG")
        r = await api.get("/api/me", headers={"Authorization": f"tma {bad}"})
        assert r.status_code == 401

        # --- Ruxsatsiz foydalanuvchi «Biznesim»ga kira olmaydi
        r = await api.post("/api/owner/business", json={"name": "Begona"}, headers=h(OWNER))
        assert r.status_code == 403 and r.json()["detail"]["code"] == "no_owner_access"
        assert (await api.get("/api/owner/business", headers=h(OWNER))).status_code == 403
        assert (await api.get("/api/me", headers=h(OWNER))).json()["user"]["can_own"] is False
        await grant_owner(api, OWNER)
        assert (await api.get("/api/me", headers=h(OWNER))).json()["user"]["can_own"] is True
        await bg.drain()
        assert any("tashkilot egasi huquqi" in m["text"] for m in sent("sendMessage", 1))

        # --- Tashkilot, xizmat, jadval
        r = await api.post(
            "/api/owner/business",
            json={"name": "Lola go‘zallik saloni", "category": "salon", "address": "Buxoro, Navoiy ko‘chasi 5",
                  "channel": "lola_salon"},
            headers=h(OWNER),
        )
        assert r.status_code == 200, r.text
        biz = r.json()["business"]
        assert biz["channel"] == "@lola_salon"

        r = await api.post("/api/owner/services", json={"name": "Soch olish", "duration_min": 60, "price": 80000},
                           headers=h(OWNER))
        svc = r.json()
        tomorrow = (today_local() + timedelta(days=1)).isoformat()
        r = await api.post(
            "/api/owner/slots/bulk",
            json={"service_id": svc["id"], "date": tomorrow, "start": "09:00", "end": "12:00", "master": "Dilnoza"},
            headers=h(OWNER),
        )
        assert r.json() == {"created": 3, "skipped": 0}
        # Takroriy yaratish dublikat qilmaydi
        r = await api.post(
            "/api/owner/slots/bulk",
            json={"service_id": svc["id"], "date": tomorrow, "start": "09:00", "end": "12:00", "master": "Dilnoza"},
            headers=h(OWNER),
        )
        assert r.json()["created"] == 0

        r = await api.get(f"/api/businesses/{biz['id']}/slots", headers=h(A))
        slots = r.json()
        assert len(slots) == 3 and slots[0]["time"] == "09:00"
        slot_id = slots[0]["id"]

        # --- B va C obuna bo'ladi (bo'sh vaqt chiqsa xabar ber)
        for u in (B, C):
            r = await api.post(f"/api/businesses/{biz['id']}/subscribe", json={}, headers=h(u))
            assert r.json()["subscribed"] is True

        # --- A bron qiladi
        r = await api.post(f"/api/slots/{slot_id}/book", headers=h(A))
        assert r.status_code == 200, r.text
        booking_a = r.json()
        assert booking_a["recovered"] is False
        await bg.drain()
        assert any("Yangi bron" in m["text"] for m in sent("sendMessage", 1))

        # Band vaqtni boshqasi ololmaydi
        r = await api.post(f"/api/slots/{slot_id}/book", headers=h(B))
        assert r.status_code == 409 and r.json()["detail"]["code"] == "taken"

        # --- A bekor qiladi → avtomatik e'lon
        tg.SENT.clear()
        r = await api.post(f"/api/bookings/{booking_a['id']}/cancel", headers=h(A))
        assert r.status_code == 200, r.text
        await bg.drain()
        offers_b = [m for m in sent("sendMessage", 3) if "Bo‘sh vaqt chiqdi" in m["text"]]
        offers_c = [m for m in sent("sendMessage", 4) if "Bo‘sh vaqt chiqdi" in m["text"]]
        assert len(offers_b) == 1 and len(offers_c) == 1
        assert not [m for m in sent("sendMessage", 2) if "Bo‘sh vaqt chiqdi" in m["text"]]  # bekor qilganga emas
        assert json.loads(offers_b[0]["reply_markup"])["inline_keyboard"][0][0]["callback_data"] == f"claim:{slot_id}"
        assert sent("sendMessage", "@lola_salon"), "kanalga ham e'lon qilinishi kerak"
        owner_msgs = [m["text"] for m in sent("sendMessage", 1)]
        assert any("Mijoz bronni bekor qildi" in t and "<b>2</b> ta mijozga" in t for t in owner_msgs)

        # Lentada "hot" bo'lib turadi
        r = await api.get("/api/slots/free", headers=h(A))
        feed = r.json()
        assert feed[0]["id"] == slot_id and feed[0]["hot"] is True

        # --- B va C bir vaqtda "Band qilish"ni bosadi — faqat bittasi oladi
        tg.SENT.clear()
        hdr = {"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET}
        r1, r2 = await asyncio.gather(
            api.post("/tg/webhook", json=callback(3, f"claim:{slot_id}", 5001), headers=hdr),
            api.post("/tg/webhook", json=callback(4, f"claim:{slot_id}", 5002), headers=hdr),
        )
        assert r1.status_code == r2.status_code == 200
        await bg.drain()
        answers = sent("answerCallbackQuery")
        wins = [a for a in answers if "sizniki" in a["text"]]
        losses = [a for a in answers if "birinchi bo‘lib" in a["text"]]
        assert len(wins) == 1 and len(losses) == 1, answers

        r = await api.get(f"/api/owner/slots?date={tomorrow}", headers=h(OWNER))
        s0 = next(s for s in r.json()["slots"] if s["id"] == slot_id)
        assert s0["status"] == "booked" and s0["booking"]["recovered"] is True
        owner_msgs = [m["text"] for m in sent("sendMessage", 1)]
        assert any("qayta band qilindi" in t and "80 000 so‘m" in t for t in owner_msgs)
        # Kanal posti "band qilindi" ga o'zgaradi
        assert any(m["chat_id"] == "@lola_salon" and "allaqachon band" in m["text"]
                   for m in sent("editMessageText"))

        # Webhook maxfiy kalitsiz rad etiladi
        r = await api.post("/tg/webhook", json=callback(3, "claim:1", 1))
        assert r.status_code == 403

        # --- Telefon orqali yozilgan mijoz, keyin ega bo'shatadi → e'lon
        slot2 = slots[1]["id"]
        r = await api.post(f"/api/owner/slots/{slot2}/manual-book", json={"name": "Gulnora opa", "phone": "+998901234567"},
                           headers=h(OWNER))
        assert r.status_code == 200, r.text
        tg.SENT.clear()
        r = await api.post(f"/api/owner/slots/{slot2}/release", headers=h(OWNER))
        assert r.status_code == 200, r.text
        await bg.drain()
        assert [m for m in sent("sendMessage", 3) if "Bo‘sh vaqt chiqdi" in m["text"]]

        # Mini App orqali A egallaydi
        r = await api.post(f"/api/slots/{slot2}/book", headers=h(A))
        assert r.status_code == 200 and r.json()["recovered"] is True
        await bg.drain()

        # --- Statistika
        r = await api.get("/api/owner/stats", headers=h(OWNER))
        st = r.json()
        assert st["recovered"] == 2 and st["recovered_revenue"] == 160000, st
        assert st["cancelled"] == 2 and st["released"] == 2 and st["subscribers"] == 2
        assert st["events"][0]["winner"] is not None

        r = await api.get("/api/my/bookings", headers=h(A))
        assert len(r.json()["upcoming"]) == 1

        r = await api.get("/api/owner/slots/days", headers=h(OWNER))
        day = next(d for d in r.json() if d["date"] == tomorrow)
        assert day == {"date": tomorrow, "free": 1, "booked": 2}

        # Bot: /start va /bronlarim
        tg.SENT.clear()
        r = await api.post("/tg/webhook", headers=hdr, json={
            "update_id": 1, "message": {"message_id": 1, "from": {"id": 2, "first_name": "Aziza"},
                                        "chat": {"id": 2, "type": "private"}, "text": "/bronlarim"}})
        assert r.status_code == 200
        texts = [m["text"] for m in sent("sendMessage", 2)]
        assert any("Faol bronlaringiz: 1" in t for t in texts)

        r = await api.post("/tg/webhook", headers=hdr, json={
            "update_id": 2, "message": {"message_id": 2, "from": {"id": 7, "first_name": "Yangi"},
                                        "chat": {"id": 7, "type": "private"}, "text": f"/start slot_{slots[2]['id']}"}})
        assert any(f"claim:{slots[2]['id']}" in m.get("reply_markup", "") for m in sent("sendMessage", 7))


@pytest.mark.anyio
async def test_race_ten_clients():
    """10 ta mijoz bir vaqtda bitta bo'shagan vaqtni olishga urinadi — faqat 1 tasi oladi."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as api:
        r = await api.get("/api/owner/business", headers=h(OWNER))
        biz = r.json()["business"]
        svc = biz["services"][0]
        day = (today_local() + timedelta(days=2)).isoformat()
        r = await api.post("/api/owner/slots/bulk", headers=h(OWNER),
                           json={"service_id": svc["id"], "date": day, "start": "15:00", "end": "16:00"})
        assert r.json()["created"] == 1
        r = await api.get(f"/api/owner/slots?date={day}", headers=h(OWNER))
        sid = r.json()["slots"][0]["id"]
        results = await asyncio.gather(
            *(api.post(f"/api/slots/{sid}/book", headers=h(f"{100 + i}:Mijoz{i}")) for i in range(10))
        )
        codes = sorted(r.status_code for r in results)
        assert codes.count(200) == 1 and codes.count(409) == 9, codes
        await bg.drain()


@pytest.mark.anyio
async def test_new_user_parallel_requests():
    """Yangi foydalanuvchining bir vaqtdagi birinchi so'rovlari 500 bermasligi kerak."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as api:
        rs = await asyncio.gather(*(api.get("/api/me", headers=h("555:Parallel")) for _ in range(6)),
                                  api.get("/api/slots/free", headers=h("555:Parallel")))
        assert all(r.status_code == 200 for r in rs), [r.status_code for r in rs]


@pytest.mark.anyio
async def test_admin_panel():
    from sqlalchemy import inspect, text

    # Avto-migratsiya: yangi ustun eski bazaga qo'shiladi
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE users DROP COLUMN is_blocked"))
    await init_db()
    async with engine.connect() as conn:
        cols = await conn.run_sync(lambda c: {x["name"] for x in inspect(c).get_columns("users")})
    assert "is_blocked" in cols

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as api:
        assert (await api.get("/api/admin/overview", headers=h(A))).status_code == 403
        # Eski ID endi admin emas
        assert (await api.get("/api/admin/overview", headers=h("6862946049:Eski"))).status_code == 403
        r = await api.get("/api/me", headers=h(ADMIN))
        assert r.json()["user"]["is_admin"] is True

        r = await api.get("/api/admin/overview", headers=h(ADMIN))
        assert r.status_code == 200, r.text
        ov = r.json()
        assert ov["recovered"] >= 2 and ov["recovered_revenue"] >= 160000 and ov["businesses"] == 1
        assert ov["top"][0]["revenue"] >= 160000

        r = await api.get("/api/admin/businesses", headers=h(ADMIN))
        biz = r.json()[0]
        assert biz["stats"]["recovered"] >= 2 and biz["owner"]["tg_id"] == 1

        # Tashkilotni bloklash
        tg.SENT.clear()
        r = await api.post(f"/api/admin/businesses/{biz['id']}/block", headers=h(ADMIN))
        assert r.json()["is_active"] is False
        await bg.drain()
        assert any("bloklandi" in m["text"] for m in sent("sendMessage", 1))
        assert (await api.get("/api/slots/free", headers=h(A))).json() == []
        assert (await api.get("/api/owner/stats", headers=h(OWNER))).status_code == 403
        assert (await api.get("/api/owner/business", headers=h(OWNER))).json()["business"]["is_active"] is False
        # Bloklangan tashkilotda bron qilib bo'lmaydi
        free_id = None
        r = await api.get(f"/api/owner/slots/days", headers=h(OWNER))
        assert r.status_code == 403
        await api.post(f"/api/admin/businesses/{biz['id']}/unblock", headers=h(ADMIN))
        feed = (await api.get("/api/slots/free", headers=h(A))).json()
        free_id = feed[0]["id"]
        await api.post(f"/api/admin/businesses/{biz['id']}/block", headers=h(ADMIN))
        r = await api.post(f"/api/slots/{free_id}/book", headers=h(A))
        assert r.status_code == 409 and r.json()["detail"]["code"] == "biz_inactive"
        await api.post(f"/api/admin/businesses/{biz['id']}/unblock", headers=h(ADMIN))

        # Egalik huquqini olib qo'yish → «Biznesim» yopiladi, qayta berish → ochiladi
        owner_row = next(u for u in (await api.get("/api/admin/users?q=1", headers=h(ADMIN))).json() if u["tg_id"] == 1)
        assert owner_row["can_own"] is True and owner_row["business"]
        await api.post(f"/api/admin/users/{owner_row['id']}/revoke-owner", headers=h(ADMIN))
        assert (await api.get("/api/owner/stats", headers=h(OWNER))).status_code == 403
        await api.post(f"/api/admin/users/{owner_row['id']}/grant-owner", headers=h(ADMIN))
        assert (await api.get("/api/owner/stats", headers=h(OWNER))).status_code == 200

        # Foydalanuvchini bloklash
        users = (await api.get("/api/admin/users?q=Aziza", headers=h(ADMIN))).json()
        aziza = users[0]
        assert aziza["stats"]["bookings"] >= 2
        await api.post(f"/api/admin/users/{aziza['id']}/block", headers=h(ADMIN))
        r = await api.get("/api/me", headers=h(A))
        assert r.status_code == 403 and r.json()["detail"]["code"] == "blocked"
        await api.post(f"/api/admin/users/{aziza['id']}/unblock", headers=h(ADMIN))
        assert (await api.get("/api/me", headers=h(A))).status_code == 200
        me_admin = next(u for u in (await api.get("/api/admin/users?q=5491229635", headers=h(ADMIN))).json()
                        if u["tg_id"] == 5491229635)
        assert (await api.post(f"/api/admin/users/{me_admin['id']}/block", headers=h(ADMIN))).status_code == 400

        # Bronlar va xabar yuborish
        rec = (await api.get("/api/admin/bookings?status=recovered", headers=h(ADMIN))).json()
        assert len(rec) >= 2 and all(b["recovered"] for b in rec)
        tg.SENT.clear()
        r = await api.post("/api/admin/broadcast", json={"text": "Yangi tashkilotlar qo‘shildi!", "target": "all"},
                           headers=h(ADMIN))
        n = r.json()["queued"]
        await bg.drain()
        assert len([m for m in sent("sendMessage") if "Yangi tashkilotlar" in m["text"]]) == n
        assert any("Xabar yuborildi" in m["text"] for m in sent("sendMessage", 5491229635))


@pytest.mark.anyio
async def test_waitlist_past_clients_reminders():
    """Navbat, avvalgi mijozlarga e'lon, 🔕 o'chirish va bron oldidan eslatma."""
    from datetime import datetime, timezone

    from sqlalchemy import update as sa_update

    from app import services
    from app.db import SessionLocal
    from app.models import Booking

    hdr = {"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as api:
        # Yangi tashkilot — obunachisi yo'q
        O2, P, Q, W = "40:Avto egasi", "41:Pulat", "42:Qodir", "43:Vali"
        await grant_owner(api, O2)
        await api.post("/api/owner/business", json={"name": "Turbo Avto", "category": "avtoservis"}, headers=h(O2))
        svc = (await api.post("/api/owner/services", json={"name": "Moy almashtirish", "duration_min": 60,
                                                             "price": 150000}, headers=h(O2))).json()
        d = (today_local() + timedelta(days=3)).isoformat()
        await api.post("/api/owner/slots/bulk", headers=h(O2),
                       json={"service_id": svc["id"], "date": d, "start": "10:00", "end": "13:00"})
        slots = (await api.get(f"/api/owner/slots?date={d}", headers=h(O2))).json()["slots"]
        s1, s2, s3 = (x["id"] for x in slots)

        # Pulat oldin shu yerda bron qilgan (avvalgi mijoz), so'ng Qodir 10:00 ni oladi
        r = await api.post(f"/api/slots/{s2}/book", headers=h(P))
        assert r.status_code == 200
        r = await api.post(f"/api/slots/{s1}/book", headers=h(Q))
        qb = r.json()["id"]

        # Vali band 10:00 ga navbatga turadi
        biz_id = slots[0]["business_id"]
        lst = (await api.get(f"/api/businesses/{biz_id}/slots?include_booked=true", headers=h(W))).json()
        booked = next(x for x in lst if x["id"] == s1)
        assert booked["status"] == "booked" and booked["waitlisted"] is False
        r = await api.post(f"/api/slots/{s1}/waitlist", headers=h(W))
        assert r.json()["waitlisted"] is True and r.json()["waitlist_count"] == 1
        assert (await api.post(f"/api/slots/{s3}/waitlist", headers=h(W))).json()["detail"]["code"] == "free"
        assert (await api.post(f"/api/slots/{s1}/waitlist", headers=h(Q))).json()["detail"]["code"] == "already_yours"
        assert len((await api.get("/api/my/waitlist", headers=h(W))).json()) == 1
        day = (await api.get(f"/api/owner/slots?date={d}", headers=h(O2))).json()["slots"]
        assert next(x for x in day if x["id"] == s1)["waitlist_count"] == 1

        # Qodir bekor qiladi → navbatdagi Vali + avvalgi mijoz Pulat xabar oladi (obunachi yo'q bo'lsa ham)
        tg.SENT.clear()
        await api.post(f"/api/bookings/{qb}/cancel", headers=h(Q))
        await bg.drain()
        vali = [m for m in sent("sendMessage", 43) if "navbatda turgan vaqt" in m["text"]]
        pulat = [m for m in sent("sendMessage", 41) if "Bo‘sh vaqt chiqdi" in m["text"]]
        assert len(vali) == 1 and len(pulat) == 1
        assert "mute:" in pulat[0]["reply_markup"] and "mute:" not in vali[0]["reply_markup"]
        assert not [m for m in sent("sendMessage", 42) if "Bo‘sh vaqt chiqdi" in m["text"]]

        # Pulat 🔕 bosadi → keyingi safar unga kelmaydi
        r = await api.post("/tg/webhook", headers=hdr, json=callback(41, f"mute:{biz_id}", 7001))
        assert any("kelmaydi" in a["text"] for a in sent("answerCallbackQuery"))

        # Vali tugmani bosib oladi va navbatdan chiqariladi
        await api.post("/tg/webhook", headers=hdr, json=callback(43, f"claim:{s1}", 7002))
        await bg.drain()
        assert (await api.get("/api/my/waitlist", headers=h(W))).json() == []

        # Vali bekor qilsa — Pulat (🔕) ga xabar bormaydi, Qodir (avvalgi mijoz) ga boradi
        vb = (await api.get("/api/my/bookings", headers=h(W))).json()["upcoming"][0]["id"]
        tg.SENT.clear()
        await api.post(f"/api/bookings/{vb}/cancel", headers=h(W))
        await bg.drain()
        assert not [m for m in sent("sendMessage", 41) if "Bo‘sh vaqt" in m["text"]]
        assert [m for m in sent("sendMessage", 42) if "Bo‘sh vaqt chiqdi" in m["text"]]

        # Pulat Mini App'da qayta obuna bo'lsa — 🔕 bekor bo'ladi
        await api.post(f"/api/businesses/{biz_id}/subscribe", json={}, headers=h(P))

        # --- Eslatma: Pulatning broni 20 soatdan keyin boshlanadi deb surib qo'yamiz
        async with SessionLocal() as db:
            pb = (await db.execute(select_booking(P))).scalar_one()
            start = datetime.now(timezone.utc) + timedelta(hours=20)
            await db.execute(sa_update(Booking).where(Booking.id == pb.id).values(
                created_at=datetime.now(timezone.utc) - timedelta(hours=3)))
            from app.models import Slot
            await db.execute(sa_update(Slot).where(Slot.id == pb.slot_id).values(
                start_at=start, end_at=start + timedelta(hours=1)))
            await db.commit()
            pb_id = pb.id
        tg.SENT.clear()
        r = await api.get("/api/cron/tick")
        assert r.json()["reminders"] >= 1
        rem = [m for m in sent("sendMessage", 41) if "Bron eslatmasi" in m["text"]]
        assert len(rem) == 1 and f"confirm:{pb_id}" in rem[0]["reply_markup"]
        assert (await api.get("/api/cron/tick")).json()["reminders"] == 0  # ikkinchi marta yuborilmaydi

        await api.post("/tg/webhook", headers=hdr, json=callback(41, f"confirm:{pb_id}", 7003))
        st = (await api.get("/api/owner/stats", headers=h(O2))).json()
        assert st["reminded"] == 1 and st["confirmed"] == 1
        assert services.REMIND_BEFORE == timedelta(hours=24)


def select_booking(dev_user: str):
    from sqlalchemy import select

    from app.models import Booking, User

    tg_id = int(dev_user.split(":")[0])
    return (
        select(Booking)
        .join(User, User.id == Booking.client_id)
        .where(User.tg_id == tg_id, Booking.status == "active")
    )
