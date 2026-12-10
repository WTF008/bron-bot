// Vaqt Toshkent bo'yicha (UTC+5, yozgi vaqt yo'q)
const OFFSET_MS = 5 * 3600 * 1000
export const WEEKDAYS = ['Yakshanba', 'Dushanba', 'Seshanba', 'Chorshanba', 'Payshanba', 'Juma', 'Shanba']
export const WEEKDAYS_SHORT = ['Yak', 'Du', 'Se', 'Cho', 'Pa', 'Ju', 'Sha']
export const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr']

export function todayISO() {
  return new Date(Date.now() + OFFSET_MS).toISOString().slice(0, 10)
}

export function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

export function dayParts(iso) {
  const d = new Date(iso + 'T00:00:00Z')
  return { day: d.getUTCDate(), weekday: d.getUTCDay(), month: d.getUTCMonth() }
}

export function dayLabel(iso) {
  const today = todayISO()
  const { day, weekday, month } = dayParts(iso)
  if (iso === today) return `Bugun, ${day}-${MONTHS[month]}`
  if (iso === addDays(today, 1)) return `Ertaga, ${day}-${MONTHS[month]}`
  return `${WEEKDAYS[weekday]}, ${day}-${MONTHS[month]}`
}

export function shortDay(iso) {
  const today = todayISO()
  if (iso === today) return 'Bugun'
  if (iso === addDays(today, 1)) return 'Ertaga'
  return WEEKDAYS_SHORT[dayParts(iso).weekday]
}

export function price(n) {
  return `${(n || 0).toLocaleString('ru-RU').replace(/,/g, ' ')} so‘m`
}

export function compactPrice(n) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n % 1_000_000 ? 1 : 0)} mln`
  if (n >= 1000) return `${Math.round(n / 1000)} ming`
  return String(n)
}

export function timeAgo(isoUtc) {
  const diff = (Date.now() - new Date(isoUtc).getTime()) / 60000
  if (diff < 1) return 'hozirgina'
  if (diff < 60) return `${Math.round(diff)} daqiqa oldin`
  if (diff < 1440) return `${Math.round(diff / 60)} soat oldin`
  return `${Math.round(diff / 1440)} kun oldin`
}

export function minutesUntil(isoUtc) {
  return Math.round((new Date(isoUtc).getTime() - Date.now()) / 60000)
}

export function untilLabel(isoUtc) {
  const m = minutesUntil(isoUtc)
  if (m <= 0) return 'boshlandi'
  if (m < 60) return `${m} daqiqadan keyin`
  if (m < 24 * 60) return `${Math.floor(m / 60)} soat ${m % 60 ? (m % 60) + ' daq' : ''} keyin`.replace('  ', ' ')
  return null
}

export function groupByDate(slots) {
  const map = new Map()
  for (const s of slots) {
    if (!map.has(s.date)) map.set(s.date, [])
    map.get(s.date).push(s)
  }
  return [...map.entries()]
}

export const CATEGORIES = [
  { key: 'salon', emoji: '💇', label: 'Go‘zallik saloni' },
  { key: 'barber', emoji: '💈', label: 'Barbershop' },
  { key: 'klinika', emoji: '🩺', label: 'Klinika' },
  { key: 'stomatologiya', emoji: '🦷', label: 'Stomatologiya' },
  { key: 'avtoservis', emoji: '🚗', label: 'Avtoservis' },
  { key: 'fitness', emoji: '🏋️', label: 'Fitnes / sport' },
  { key: 'boshqa', emoji: '📍', label: 'Boshqa' },
]
