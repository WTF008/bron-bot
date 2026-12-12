import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { CATEGORIES, compactPrice, dayLabel, dayParts, price, shortDay, timeAgo, todayISO } from './format'
import { BOT_USERNAME, confirmDialog, haptic, openLink } from './tg'
import { Empty, Sheet, Skeleton, useToast } from './ui'

// ================================================================ asosiy
export function OwnerPage({ me, reloadMe, refreshKey }) {
  const [view, setView] = useState('schedule')
  const biz = me?.business

  if (!me) return <div className="page"><Skeleton n={3} /></div>
  if (!biz) return <Onboarding onCreated={reloadMe} />
  if (biz.is_active === false) {
    return (
      <div className="page">
        <Empty icon="⛔" title={`${biz.name} bloklangan`} text="Tashkilotingiz administrator tomonidan vaqtincha bloklangan. Bo‘sh vaqtlaringiz mijozlarga ko‘rinmaydi. Batafsil ma’lumot uchun administratorga murojaat qiling." />
      </div>
    )
  }

  return (
    <div className="page">
      <div className="top">
        <div className="row" style={{ minWidth: 0 }}>
          <div className="biz-ava">{biz.emoji}</div>
          <div className="grow">
            <h1 className="h1 ellipsis" style={{ fontSize: 22 }}>{biz.name}</h1>
            <div className="sub" style={{ marginTop: 2 }}>{biz.category_label}</div>
          </div>
        </div>
      </div>
      <div className="seg" style={{ marginBottom: 14 }}>
        {[['schedule', 'Jadval'], ['stats', 'Natija'], ['services', 'Xizmatlar'], ['settings', 'Sozlama']].map(([k, l]) => (
          <button key={k} className={view === k ? 'on' : ''} onClick={() => { haptic('select'); setView(k) }}>{l}</button>
        ))}
      </div>
      {view === 'schedule' && <Schedule biz={biz} goServices={() => setView('services')} refreshKey={refreshKey} />}
      {view === 'stats' && <Stats />}
      {view === 'services' && <Services biz={biz} onChange={reloadMe} />}
      {view === 'settings' && <Settings biz={biz} onSaved={reloadMe} />}
    </div>
  )
}

// ================================================================ ro'yxatdan o'tish
function Onboarding({ onCreated }) {
  const [form, setForm] = useState(false)
  if (form) {
    return (
      <div className="page">
        <div className="top"><h1 className="h1">Tashkilot qo‘shish</h1></div>
        <BusinessForm submitLabel="Davom etish" onSaved={onCreated} />
      </div>
    )
  }
  return (
    <div className="page">
      <div className="top"><h1 className="h1">Biznesim</h1></div>
      <div className="hero" style={{ marginBottom: 14 }}>
        <small>Bo‘sh qolgan vaqt — yo‘qotilgan daromad</small>
        <b style={{ fontSize: 24, lineHeight: 1.2 }}>Bekor qilingan bronlarni avtomatik qayta soting</b>
        <div style={{ opacity: 0.9, fontSize: 14 }}>Salon, klinika, avtoservis va boshqa xizmatlar uchun</div>
      </div>
      <div className="group" style={{ marginBottom: 16 }}>
        {[
          ['📅', 'Ish jadvalini kiriting', 'Xizmatlar va bo‘sh vaqtlar bir necha bosishda'],
          ['❌', 'Mijoz bekor qiladi', 'Bot orqali yoki siz o‘zingiz belgilaysiz'],
          ['📣', 'Avtomatik e’lon', 'Bo‘sh vaqt obunachilarga va kanalingizga darhol yuboriladi'],
          ['⚡', 'Birinchi tasdiqlagan oladi', 'Vaqt bo‘sh qolmaydi, daromad saqlanadi'],
        ].map(([e, t, d]) => (
          <div key={t} className="group-item">
            <div style={{ fontSize: 24 }}>{e}</div>
            <div><div style={{ fontWeight: 700 }}>{t}</div><div className="hint">{d}</div></div>
          </div>
        ))}
      </div>
      <button className="btn primary block" onClick={() => setForm(true)}>Tashkilotimni qo‘shish</button>
    </div>
  )
}

function BusinessForm({ biz, submitLabel = 'Saqlash', onSaved }) {
  const toast = useToast()
  const [f, setF] = useState({
    name: biz?.name || '',
    category: biz?.category || 'salon',
    address: biz?.address || '',
    phone: biz?.phone || '',
    description: biz?.description || '',
    channel: biz?.channel || '',
  })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    if (f.name.trim().length < 2) return toast('Tashkilot nomini kiriting', 'error')
    setBusy(true)
    try {
      await api('/api/owner/business', { method: biz ? 'PATCH' : 'POST', body: f })
      toast(biz ? 'Saqlandi ✅' : 'Tashkilot qo‘shildi 🎉', 'success')
      onSaved?.()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }

  return (
    <form onSubmit={submit}>
      <div className="field"><label>Nomi *</label><input className="input" value={f.name} onChange={set('name')} placeholder="Masalan: Lola go‘zallik saloni" /></div>
      <div className="field">
        <label>Toifa</label>
        <select className="input" value={f.category} onChange={set('category')}>
          {CATEGORIES.map((c) => <option key={c.key} value={c.key}>{c.emoji} {c.label}</option>)}
        </select>
      </div>
      <div className="field"><label>Manzil</label><input className="input" value={f.address} onChange={set('address')} placeholder="Shahar, ko‘cha, mo‘ljal" /></div>
      <div className="field"><label>Telefon</label><input className="input" type="tel" value={f.phone} onChange={set('phone')} placeholder="+998 90 123 45 67" /></div>
      <div className="field"><label>Qisqacha tavsif</label><textarea className="input" value={f.description} onChange={set('description')} placeholder="Ish vaqti, afzalliklar…" /></div>
      <div className="field">
        <label>Telegram kanal (ixtiyoriy)</label>
        <input className="input" value={f.channel} onChange={set('channel')} placeholder="@kanalingiz" />
        <div className="hint" style={{ paddingLeft: 2 }}>Bo‘sh vaqtlar kanalga ham e’lon qilinadi. Buning uchun @{BOT_USERNAME} ni kanalga admin qiling.</div>
      </div>
      <button className="btn primary block" disabled={busy}>{busy ? <div className="spinner" /> : submitLabel}</button>
    </form>
  )
}

// ================================================================ jadval
const STATUS = {
  free: ['Bo‘sh', ''],
  booked: ['Band', 'accent'],
  completed: ['Keldi', 'ok'],
  no_show: ['Kelmadi', 'danger'],
  closed: ['Yopilgan', ''],
}

function Schedule({ biz, goServices, refreshKey }) {
  const toast = useToast()
  const [days, setDays] = useState([])
  const [date, setDate] = useState(todayISO())
  const [slots, setSlots] = useState(null)
  const [active, setActive] = useState(null)
  const [addOpen, setAddOpen] = useState(false)

  const loadDays = useCallback(() => api('/api/owner/slots/days?days=21').then(setDays).catch(() => {}), [])
  const loadSlots = useCallback(() => {
    api(`/api/owner/slots?date=${date}`).then((r) => setSlots(r.slots)).catch((e) => toast(e.message, 'error'))
  }, [date, toast])
  useEffect(() => { loadDays() }, [loadDays, refreshKey])
  useEffect(() => { setSlots(null); loadSlots() }, [loadSlots, refreshKey])

  const reload = () => { loadDays(); loadSlots() }
  const free = (slots || []).filter((s) => s.status === 'free' && !s.is_past).length
  const booked = (slots || []).filter((s) => s.status === 'booked').length

  return (
    <>
      <div className="days">
        {days.map((d) => {
          const { day } = dayParts(d.date)
          return (
            <button key={d.date} className={`day ${d.date === date ? 'on' : ''}`} onClick={() => { haptic('select'); setDate(d.date) }}>
              <small>{shortDay(d.date)}</small><b>{day}</b>
              <i>
                {d.booked > 0 && <span style={{ background: 'var(--accent)' }} />}
                {d.free > 0 && <span style={{ background: 'var(--ok)' }} />}
              </i>
            </button>
          )
        })}
      </div>
      <div className="row between" style={{ margin: '4px 2px 10px' }}>
        <b>{dayLabel(date)}</b>
        <span className="hint">{booked} band · {free} bo‘sh</span>
      </div>

      {biz.services.length === 0 ? (
        <Empty icon="🧾" title="Avval xizmat qo‘shing" text="Masalan: «Soch olish — 60 daqiqa — 80 000 so‘m». Keyin jadvalga vaqtlar qo‘shasiz.">
          <button className="btn primary" onClick={goServices}>Xizmat qo‘shish</button>
        </Empty>
      ) : !slots ? <Skeleton n={4} /> : slots.length === 0 ? (
        <Empty icon="🗓" title="Bu kunga vaqt qo‘shilmagan" text="Pastdagi «+ Vaqt qo‘shish» tugmasi bilan ish jadvalini kiriting." />
      ) : (
        <div className="group">
          {slots.map((s) => {
            const [label, tone] = STATUS[s.status] || ['—', '']
            const past = s.is_past && s.status === 'free'
            return (
              <button key={s.id} className="group-item tap" style={{ width: '100%', textAlign: 'left', opacity: past || s.status === 'closed' ? 0.5 : 1 }} onClick={() => { haptic(); setActive(s) }}>
                <div className="tnum" style={{ width: 50, fontWeight: 800, fontSize: 16 }}>{s.time}</div>
                <div className="grow">
                  <div style={{ fontWeight: 600 }} className="ellipsis">
                    {s.booking ? s.booking.client.name : s.service_name}
                  </div>
                  <div className="hint ellipsis">
                    {s.booking ? s.service_name : `${s.end_time} gacha`}{s.master ? ` · ${s.master}` : ''}
                  </div>
                </div>
                <div className="row" style={{ gap: 5 }}>
                  {s.booking?.confirmed && <span className="badge ok">✅</span>}
                  {s.waitlist_count > 0 && <span className="badge accent">👥 {s.waitlist_count}</span>}
                  {s.booking?.recovered && <span className="badge hot">♻️</span>}
                  {s.status === 'free' && s.announced && !past && <span className="badge hot">📣 E’lon</span>}
                  <span className={`badge ${tone}`}>{past ? 'O‘tdi' : label}</span>
                </div>
              </button>
            )
          })}
        </div>
      )}

      {biz.services.length > 0 && (
        <button className="fab" onClick={() => { haptic(); setAddOpen(true) }}>＋ Vaqt qo‘shish</button>
      )}

      <AddSlots open={addOpen} onClose={() => setAddOpen(false)} biz={biz} date={date} onDone={(d) => { setAddOpen(false); setDate(d); reload() }} />
      <SlotActions slot={active} onClose={() => setActive(null)} onChanged={() => { setActive(null); reload() }} />
    </>
  )
}

function AddSlots({ open, onClose, biz, date, onDone }) {
  const toast = useToast()
  const [f, setF] = useState({ service_id: '', date, start: '09:00', end: '18:00', step_min: '', days: 1, master: '' })
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) setF((p) => ({ ...p, date, service_id: p.service_id || biz.services[0]?.id || '' })) }, [open, date, biz.services])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const svc = biz.services.find((s) => s.id === Number(f.service_id))

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await api('/api/owner/slots/bulk', {
        method: 'POST',
        body: {
          service_id: Number(f.service_id), date: f.date, start: f.start, end: f.end,
          step_min: f.step_min ? Number(f.step_min) : null, days: Number(f.days) || 1, master: f.master || null,
        },
      })
      toast(r.created ? `✅ ${r.created} ta vaqt qo‘shildi` : 'Yangi vaqt qo‘shilmadi (o‘tgan yoki takroriy)', r.created ? 'success' : 'info')
      if (r.created) onDone(f.date)
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }

  return (
    <Sheet open={open} onClose={onClose} title="Ish vaqtini qo‘shish">
      <form onSubmit={submit}>
        <div className="field">
          <label>Xizmat</label>
          <select className="input" value={f.service_id} onChange={set('service_id')}>
            {biz.services.map((s) => <option key={s.id} value={s.id}>{s.name} · {s.duration_min} daq · {compactPrice(s.price)}</option>)}
          </select>
        </div>
        <div className="grid2">
          <div className="field"><label>Sana</label><input className="input" type="date" min={todayISO()} value={f.date} onChange={set('date')} /></div>
          <div className="field">
            <label>Necha kun</label>
            <select className="input" value={f.days} onChange={set('days')}>
              {[1, 2, 3, 5, 6, 7, 14].map((n) => <option key={n} value={n}>{n === 1 ? 'Faqat shu kun' : `${n} kun ketma-ket`}</option>)}
            </select>
          </div>
        </div>
        <div className="grid2">
          <div className="field"><label>Boshlanish</label><input className="input" type="time" value={f.start} onChange={set('start')} /></div>
          <div className="field"><label>Tugash</label><input className="input" type="time" value={f.end} onChange={set('end')} /></div>
        </div>
        <div className="grid2">
          <div className="field">
            <label>Oraliq (daq)</label>
            <input className="input" type="number" inputMode="numeric" placeholder={String(svc?.duration_min || 60)} value={f.step_min} onChange={set('step_min')} />
          </div>
          <div className="field"><label>Usta (ixtiyoriy)</label><input className="input" value={f.master} onChange={set('master')} placeholder="Ism" /></div>
        </div>
        <div className="hint" style={{ margin: '-2px 2px 14px' }}>
          Masalan 09:00–18:00, {svc?.duration_min || 60} daqiqadan — kun bo‘yi alohida bron qilinadigan vaqtlar yaratiladi.
        </div>
        <button className="btn primary block" disabled={busy || !f.service_id}>{busy ? <div className="spinner" /> : 'Vaqtlarni yaratish'}</button>
      </form>
    </Sheet>
  )
}

function SlotActions({ slot, onClose, onChanged }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [guest, setGuest] = useState(null)
  useEffect(() => { setGuest(null) }, [slot])
  if (!slot) return null

  async function act(path, body, okText, confirmText) {
    if (confirmText && !(await confirmDialog(confirmText))) return
    setBusy(true)
    try {
      await api(`/api/owner/slots/${slot.id}/${path}`, { method: 'POST', body })
      toast(okText, 'success')
      onChanged()
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  async function remove() {
    if (!(await confirmDialog('Bu vaqtni jadvaldan o‘chirasizmi?'))) return
    setBusy(true)
    try {
      await api(`/api/owner/slots/${slot.id}`, { method: 'DELETE' })
      toast('O‘chirildi', 'success'); onChanged()
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }

  const c = slot.booking?.client
  const upcoming = !slot.is_past
  return (
    <Sheet open={!!slot} onClose={onClose} title={`${slot.time}–${slot.end_time} · ${slot.service_name}`}>
      <div className="hint" style={{ margin: '-6px 2px 12px' }}>{dayLabel(slot.date)}{slot.master ? ` · usta: ${slot.master}` : ''} · {price(slot.price)}</div>

      {slot.status === 'booked' && c && (
        <>
          {slot.waitlist_count > 0 && (
            <div className="notice" style={{ marginBottom: 12 }}>👥 Bu vaqtga <b>{slot.waitlist_count} kishi</b> navbatda. Mijoz bekor qilsa, ularga birinchi bo‘lib xabar boradi.</div>
          )}
          <div className="card" style={{ marginBottom: 12 }}>
            <div className="row">
              <div className="biz-ava" style={{ fontSize: 22 }}>{c.guest ? '📞' : '👤'}</div>
              <div className="grow">
                <div style={{ fontWeight: 700 }}>{c.name}</div>
                <div className="hint">{c.guest ? 'Telefon orqali yozilgan' : 'Telegram orqali'}{slot.booking.recovered ? ' · ♻️ bo‘shagan vaqtdan' : ''}</div>
                {!c.guest && (
                  <div className="hint">
                    {slot.booking.confirmed ? '✅ Eslatmadan keyin kelishini tasdiqladi'
                      : slot.booking.reminded ? '⏰ Eslatma yuborildi, javob kutilmoqda'
                        : '⏰ Bron vaqtidan ~24 soat oldin eslatma boradi'}
                  </div>
                )}
              </div>
            </div>
            <div className="row wrap" style={{ marginTop: 10 }}>
              {c.phone && <a className="btn sm" href={`tel:${c.phone}`}>📞 {c.phone}</a>}
              {c.username && <button className="btn sm" onClick={() => openLink(`https://t.me/${c.username}`)}>✈️ @{c.username}</button>}
            </div>
          </div>
          {upcoming && (
            <button className="btn hot block" style={{ marginBottom: 10 }} disabled={busy}
              onClick={() => act('release', undefined, '📣 Vaqt bo‘shatildi va obunachilarga e’lon qilindi',
                'Mijoz kelmaydimi? Bron bekor qilinadi va bo‘sh vaqt obunachilarga avtomatik e’lon qilinadi.')}>
              ❌ Mijoz bekor qildi — vaqtni e’lon qilish
            </button>
          )}
          <div className="grid2">
            <button className="btn ok" disabled={busy} onClick={() => act('complete', undefined, 'Belgilandi ✅')}>✅ Keldi</button>
            <button className="btn" disabled={busy} onClick={() => act('no-show', undefined, 'Belgilandi')}>🚫 Kelmadi</button>
          </div>
        </>
      )}

      {slot.status === 'free' && upcoming && !guest && (
        <div className="list">
          <button className="btn hot block" disabled={busy}
            onClick={() => act('announce', undefined, '📣 Obunachilarga e’lon qilindi')}>
            📣 Obunachilarga e’lon qilish
          </button>
          <button className="btn block" onClick={() => setGuest({ name: '', phone: '' })}>✍️ Telefon orqali mijozni yozish</button>
          <button className="btn danger block" disabled={busy} onClick={remove}>🗑 Vaqtni o‘chirish</button>
        </div>
      )}

      {guest && (
        <form onSubmit={(e) => { e.preventDefault(); act('manual-book', guest, 'Mijoz jadvalga yozildi ✅') }}>
          <div className="field"><label>Mijoz ismi</label><input className="input" autoFocus value={guest.name} onChange={(e) => setGuest({ ...guest, name: e.target.value })} /></div>
          <div className="field"><label>Telefon</label><input className="input" type="tel" value={guest.phone} onChange={(e) => setGuest({ ...guest, phone: e.target.value })} placeholder="+998" /></div>
          <button className="btn primary block" disabled={busy || !guest.name.trim()}>Yozib qo‘yish</button>
        </form>
      )}

      {(slot.status === 'free' && !upcoming) && <div className="notice">Bu vaqt o‘tib ketdi va bo‘sh qoldi.</div>}
      {['completed', 'no_show', 'closed'].includes(slot.status) && <div className="notice">Holat: {STATUS[slot.status][0]}</div>}
    </Sheet>
  )
}

// ================================================================ statistika
function Stats() {
  const [days, setDays] = useState(30)
  const [st, setSt] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => {
    setSt(null)
    api(`/api/owner/stats?days=${days}`).then(setSt).catch((e) => setError(e.message))
  }, [days])

  if (error) return <Empty icon="📡" title="Yuklab bo‘lmadi" text={error} />
  return (
    <>
      <div className="seg" style={{ marginBottom: 12 }}>
        {[[7, '7 kun'], [30, '30 kun'], [90, '90 kun']].map(([d, l]) => (
          <button key={d} className={days === d ? 'on' : ''} onClick={() => setDays(d)}>{l}</button>
        ))}
      </div>
      {!st ? <Skeleton n={3} /> : (
        <>
          <div className="hero">
            <small>Saqlab qolingan daromad</small>
            <b>{price(st.recovered_revenue)}</b>
            <div style={{ fontSize: 13.5, opacity: 0.92 }}>
              {st.recovered} ta bekor qilingan vaqt qayta sotildi
              {st.recovery_rate != null ? ` · qutqarish darajasi ${st.recovery_rate}%` : ''}
            </div>
          </div>
          <div className="stats">
            <div className="stat"><b>{st.cancelled}</b><span>Bekor qilingan bron</span></div>
            <div className="stat"><b>{st.recovered}</b><span>Qayta band qilingan</span></div>
            <div className="stat"><b style={{ color: st.lost ? 'var(--danger)' : undefined }}>{compactPrice(st.lost_revenue)}</b><span>Yo‘qotilgan ({st.lost} ta vaqt)</span></div>
            <div className="stat"><b>{st.subscribers}</b><span>Obunachilar</span></div>
            <div className="stat"><b>{st.upcoming_booked}</b><span>Kelgusi bronlar</span></div>
            <div className="stat"><b>{st.upcoming_free}</b><span>Kelgusi bo‘sh vaqtlar</span></div>
          </div>
          <div className="card" style={{ marginTop: 10 }}>
            <b>⏰ Bron oldidan eslatmalar</b>
            <div className="grid3" style={{ marginTop: 10, textAlign: 'center' }}>
              <div><b style={{ fontSize: 20 }}>{st.reminded}</b><div className="hint">yuborildi</div></div>
              <div><b style={{ fontSize: 20, color: 'var(--ok)' }}>{st.confirmed}</b><div className="hint">«Kelaman»</div></div>
              <div><b style={{ fontSize: 20, color: 'var(--hot)' }}>{st.early_cancel}</b><div className="hint">oldindan bekor</div></div>
            </div>
            <div className="hint" style={{ marginTop: 8 }}>Mijoz oldindan bekor qilsa, vaqt avtomatik e’lon qilinadi va qayta sotiladi — kelmay qolish o‘rniga.</div>
          </div>
          {st.recovery_rate != null && (
            <div className="card" style={{ marginTop: 10 }}>
              <div className="row between"><b>Qutqarish darajasi</b><b>{st.recovery_rate}%</b></div>
              <div className="bar"><div style={{ width: `${st.recovery_rate}%` }} /></div>
              <div className="hint" style={{ marginTop: 6 }}>Bo‘shagan vaqtlarning qanchasi boshqa mijozga sotildi</div>
            </div>
          )}
          {st.subscribers === 0 && (
            <div className="notice" style={{ marginTop: 12 }}>
              💡 Obunachilar ko‘p bo‘lsa, bo‘sh vaqt tezroq sotiladi. «Sozlama» bo‘limidagi havolani mijozlaringizga yuboring.
            </div>
          )}
          <div className="h2">So‘nggi e’lonlar</div>
          {st.events.length === 0 ? (
            <Empty icon="📣" title="Hali e’lon bo‘lmagan" text="Mijoz bekor qilganda bo‘sh vaqt shu yerda paydo bo‘ladi." />
          ) : (
            <div className="group">
              {st.events.map((e) => (
                <div key={e.id} className="group-item">
                  <div style={{ fontSize: 22 }}>{e.status === 'claimed' ? '♻️' : e.status === 'open' ? '📣' : '⌛'}</div>
                  <div className="grow">
                    <div style={{ fontWeight: 600 }} className="ellipsis">{e.slot.service_name} · {shortDay(e.slot.date)} {e.slot.time}</div>
                    <div className="hint">
                      {e.status === 'claimed'
                        ? `${e.winner?.name || 'Mijoz'} ${e.minutes_to_claim < 1 ? '1 daqiqa ichida' : `${Math.round(e.minutes_to_claim)} daqiqada`} oldi`
                        : e.status === 'open' ? `${e.sent_count} kishiga yuborildi · kutilmoqda`
                          : e.status === 'withdrawn' ? 'Qayta e’lon qilindi' : 'Hech kim olmadi'}
                      {' · '}{timeAgo(e.created_at)}
                    </div>
                  </div>
                  {e.status === 'claimed' && <span className="badge ok">+{compactPrice(e.slot.price)}</span>}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </>
  )
}

// ================================================================ xizmatlar
function Services({ biz, onChange }) {
  const toast = useToast()
  const [f, setF] = useState({ name: '', duration_min: 60, price: '' })
  const [busy, setBusy] = useState(false)

  async function add(e) {
    e.preventDefault()
    if (f.name.trim().length < 2) return toast('Xizmat nomini kiriting', 'error')
    setBusy(true)
    try {
      await api('/api/owner/services', { method: 'POST', body: { name: f.name.trim(), duration_min: Number(f.duration_min) || 60, price: Number(String(f.price).replace(/\D/g, '')) || 0 } })
      setF({ name: '', duration_min: f.duration_min, price: '' })
      toast('Xizmat qo‘shildi ✅', 'success'); onChange()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  async function remove(s) {
    if (!(await confirmDialog(`«${s.name}» xizmatini o‘chirasizmi? Mavjud bronlar saqlanadi.`))) return
    try { await api(`/api/owner/services/${s.id}`, { method: 'DELETE' }); onChange() } catch (e) { toast(e.message, 'error') }
  }

  return (
    <>
      {biz.services.length > 0 && (
        <div className="group" style={{ marginBottom: 16 }}>
          {biz.services.map((s) => (
            <div key={s.id} className="group-item">
              <div className="grow"><div style={{ fontWeight: 600 }}>{s.name}</div><div className="hint">{s.duration_min} daqiqa · {price(s.price)}</div></div>
              <button className="btn sm danger" onClick={() => remove(s)}>O‘chirish</button>
            </div>
          ))}
        </div>
      )}
      <div className="h2" style={{ marginTop: 4 }}>Yangi xizmat</div>
      <form onSubmit={add}>
        <div className="field"><label>Nomi</label><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Masalan: Soch olish, Moy almashtirish, Konsultatsiya" /></div>
        <div className="grid2">
          <div className="field">
            <label>Davomiyligi</label>
            <select className="input" value={f.duration_min} onChange={(e) => setF({ ...f, duration_min: e.target.value })}>
              {[15, 20, 30, 40, 45, 60, 75, 90, 120, 150, 180, 240].map((m) => <option key={m} value={m}>{m} daqiqa</option>)}
            </select>
          </div>
          <div className="field"><label>Narx (so‘m)</label><input className="input" inputMode="numeric" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} placeholder="80 000" /></div>
        </div>
        <button className="btn primary block" disabled={busy}>{busy ? <div className="spinner" /> : 'Qo‘shish'}</button>
      </form>
    </>
  )
}

// ================================================================ sozlamalar
function Settings({ biz, onSaved }) {
  const toast = useToast()
  const link = `https://t.me/${BOT_USERNAME}?start=b_${biz.id}`
  async function copy() {
    try { await navigator.clipboard.writeText(link); toast('Havola nusxalandi ✅', 'success') } catch { toast(link) }
  }
  return (
    <>
      <div className="card" style={{ marginBottom: 16 }}>
        <b>Mijozlar uchun havola</b>
        <div className="hint" style={{ margin: '4px 0 10px' }}>
          Instagram, kanal yoki SMS’da ulashing. Mijoz ochib, obuna bo‘ladi — bo‘sh vaqt chiqsa, unga darhol xabar ketadi.
        </div>
        <div className="input row" style={{ fontSize: 14, height: 44, overflow: 'hidden' }}><span className="ellipsis">{link}</span></div>
        <div className="grid2" style={{ marginTop: 10 }}>
          <button className="btn" onClick={copy}>📋 Nusxalash</button>
          <button className="btn primary" onClick={() => openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(`${biz.name} — onlayn navbat va bo‘sh vaqtlar`)}`)}>↗️ Ulashish</button>
        </div>
      </div>
      <div className="h2" style={{ marginTop: 4 }}>Tashkilot ma’lumotlari</div>
      <BusinessForm biz={biz} onSaved={onSaved} />
    </>
  )
}
