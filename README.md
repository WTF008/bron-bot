# Bron bot — bo‘shagan vaqtni avtomatik qayta sotish

Salon, klinika, avtoservis va boshqa xizmat ko‘rsatuvchi tashkilotlar uchun Telegram bot + Mini App.

**Asosiy g‘oya:** mijoz bronni bekor qilsa, bo‘shagan vaqt shu joyga obuna bo‘lgan mijozlarga
(va tashkilot kanaliga) **avtomatik e’lon qilinadi**. Birinchi bo‘lib **«✅ Band qilish»**ni bosgan
mijoz vaqtni oladi. Tashkilot bo‘sh vaqt sababli yo‘qotiladigan daromadni kamaytiradi.

- Bot: [@bron1ar_bot](https://t.me/bron1ar_bot)
- Mini App (Netlify): https://bron1ar-app.netlify.app
- API (Render): https://bron1ar-api.onrender.com

## Imkoniyatlar

**Mijoz**
- 🔥 «Bo‘sh vaqtlar» lentasi — bekor qilinib bo‘shagan vaqtlar birinchi chiqadi
- Joylar ro‘yxati, toifa va qidiruv, tashkilot sahifasi (xizmatlar, narxlar, kunlik vaqt jadvali)
- Bir bosishda bron, bot orqali tasdiq va «Bekor qilish» tugmasi
- 🔔 Obuna: «shu joyda bo‘sh vaqt chiqsa xabar ber» (istalgan yoki bitta xizmat bo‘yicha)
- `/bronlarim` — bot ichida faol bronlar

**Navbat va e’lon auditoriyasi**
- Band vaqtga **«🔔 Navbatga turish»** — o‘sha vaqt bo‘shasa, navbatdagilarga birinchi bo‘lib «Siz kutgan vaqt bo‘shadi» xabari boradi
- Bo‘shagan vaqt e’loni: navbatdagilar + obunachilar + oxirgi 180 kunda shu joyda bron qilgan mijozlar (yangi tashkilotda obunachi bo‘lmasa ham e’lon kimgadir yetadi)
- Har e’londa **«🔕 Bu joydan xabar kelmasin»** tugmasi; qayta obuna bo‘lsa, o‘chirish bekor bo‘ladi

**Bron oldidan eslatma**
- Bron boshlanishidan ~24 soat oldin: «⏰ Kelasizmi? [✅ Kelaman] [❌ Bekor qilish]»
- Bekor qilsa — vaqt darhol avtomatik e’lon qilinadi (kelmay qolish o‘rniga qayta sotiladi)
- Egada: «✅ tasdiqladi» belgisi va «Natija»da eslatmalar statistikasi
- Rejalashtiruvchi: `.github/workflows/tick.yml` har soatda `GET /api/cron/tick` ni chaqiradi (server uyg‘oq bo‘lsa, har 5 daqiqada ham ishlaydi)

**Tashkilot (Biznesim)**
- Tashkilot profili, xizmatlar (davomiylik, narx)
- Jadval: kun bo‘yi vaqtlarni bir bosishda yaratish (masalan 09:00–18:00, 60 daqiqadan, 7 kun)
- Bron qilingan vaqt: mijoz kontakti, «Mijoz bekor qildi — e’lon qilish», «Keldi», «Kelmadi»
- Telefon orqali yozilgan mijozni jadvalga kiritish
- Bo‘sh vaqtni qo‘lda obunachilarga e’lon qilish
- **Natija**: saqlab qolingan daromad, qayta band qilinganlar, yo‘qotilgan daromad, qutqarish darajasi, e’lonlar tarixi
- Ixtiyoriy: e’lonlarni Telegram kanalga ham yuborish (bot kanalga admin bo‘lishi kerak)
- Mijozlar uchun havola: `https://t.me/bron1ar_bot?start=b_<id>`

**Rollar**
- **Mijoz** — har bir foydalanuvchi: bron, navbat, obuna
- **Tashkilot egasi** — faqat admin «🏢 Ega qilish» bosgan foydalanuvchi; boshqalarda «Biznesim» bo‘limi ko‘rinmaydi
- **Bosh admin** — `ADMIN_TG_IDS` (standart: 5491229635)

**Bosh admin** (`ADMIN_TG_IDS`, standart: 5491229635)
- Mini App’da 5-bo‘lim «Admin» faqat adminga ko‘rinadi; botda `/admin` buyrug‘i
- Umumiy statistika: foydalanuvchilar, tashkilotlar, bronlar, platforma bo‘yicha saqlab qolingan daromad, TOP tashkilotlar
- Tashkilotlar: qidiruv, har biri bo‘yicha statistika, bloklash / faollashtirish (egasiga xabar boradi)
- Foydalanuvchilar: qidiruv (ism, @username, telefon, ID), bron/bekor/kelmagan soni, **🏢 Ega qilish / Egalikni olish**, bloklash
- Bronlar: barcha bronlar, holat bo‘yicha filtr (faol, bekor, qayta sotilgan)
- Xabar: hammaga / mijozlarga / tashkilotlarga bot orqali e’lon

## «Birinchi tasdiqlagan oladi» qanday kafolatlanadi

```sql
UPDATE slots SET status = 'booked'
WHERE id = :id AND status = 'free' AND start_at > now()
RETURNING id
```

Postgres qatorni qulflaydi: bir vaqtda bosgan ikkinchi mijozning so‘rovi 0 qator qaytaradi va
unga «Afsus, bu vaqtni boshqa mijoz birinchi bo‘lib band qildi» deyiladi. Qo‘shimcha himoya —
`bookings(slot_id) WHERE status='active'` bo‘yicha unique indeks. Band bo‘lgach, boshqa
obunachilardagi e’lon xabarlari «⛔ allaqachon band qilindi» ga tahrirlanadi.

## Tuzilma

```
backend/   FastAPI + SQLAlchemy (async) + Telegram webhook   → Render
frontend/  React (Vite) Telegram Mini App                    → Netlify
```

## Muhit o‘zgaruvchilari

Backend (Render): `BOT_TOKEN`, `BOT_USERNAME`, `DATABASE_URL` (Neon Postgres), `FRONTEND_URL`, `PYTHON_VERSION=3.12.8`.
Webhook, buyruqlar va Mini App menyu tugmasi server ishga tushganda avtomatik sozlanadi.

Frontend (Netlify build): `VITE_API_URL`, `VITE_BOT_USERNAME`.

## Lokal ishga tushirish

```bash
# backend
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
DEV_MODE=1 uvicorn app.main:app --reload      # SQLite, Telegram'ga so'rov yubormaydi
python -m pytest -q                            # oqim va parallel band qilish testlari

# frontend
cd frontend && npm install
VITE_API_URL=http://localhost:8000 npm run dev
# brauzerda: http://localhost:5173/?dev=1:Ali  (Telegram'siz test foydalanuvchi)
```

## Eslatma

Render bepul serveri 15 daqiqa so‘rov bo‘lmasa uxlaydi; birinchi so‘rov 30–50 soniya olishi mumkin
(Telegram webhook’ni o‘zi qayta yuboradi, Mini App «Server uyg‘onmoqda» deb ko‘rsatadi).
