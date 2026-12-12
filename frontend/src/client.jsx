import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api'
import { CATEGORIES, dayLabel, groupByDate, price, shortDay, dayParts } from './format'
import { confirmDialog, haptic, openLink, requestContact, requestWriteAccess } from './tg'
import { Empty, Sheet, Skeleton, SlotCard, useToast } from './ui'

// ================================================================ bron oynasi
export function SlotSheet({ slotId, onClose, onBooked, goMine }) {
  const toast = useToast()
  const [slot, setSlot] = useState(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!slotId) return
    setSlot(null); setDone(null); setError(null)
    api(`/api/slots/${slotId}`).then(setSlot).catch((e) => setError(e.message))
  }, [slotId])

  async function book() {
    setBusy(true)
    haptic('medium')
    try {
      const b = await api(`/api/slots/${slotId}/book`, { method: 'POST' })
      haptic('success')
      setDone(b)
      onBooked?.(b)
      if (!b.bot_started) await requestWriteAccess()
    } catch (e) {
      haptic('error')
      setError(e.code === 'taken' ? '😔 Afsus, bu vaqtni boshqa mijoz birinchi bo‘lib band qildi.' : e.message)
      onBooked?.(null)
    } finally {
      setBusy(false)
    }
  }

  async function askPhone() {
    const ok = await requestContact()
    if (ok) toast('Raqamingiz yuborildi ✅', 'success')
  }

  async function toggleWaitlist() {
    setBusy(true)
    haptic('medium')
    try {
      if (slot.waitlisted) {
        await api(`/api/slots/${slotId}/waitlist`, { method: 'DELETE' })
        setSlot({ ...slot, waitlisted: false, waitlist_count: Math.max(0, slot.waitlist_count - 1) })
        toast('Navbatdan chiqdingiz')
      } else {
        const r = await api(`/api/slots/${slotId}/waitlist`, { method: 'POST' })
        setSlot({ ...slot, waitlisted: true, waitlist_count: r.waitlist_count })
        toast('🔔 Navbatga turdingiz. Vaqt bo‘shasa, darhol xabar beramiz', 'success')
        if (!r.bot_started) await requestWriteAccess()
      }
      onBooked?.(null)
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const free = slot && slot.status === 'free' && !slot.is_past
  const canWait = slot && slot.status === 'booked' && !slot.is_past && !slot.my_booking_id
  return (
    <Sheet open={!!slotId} onClose={onClose}>
      {!slot && !error && <div className="row" style={{ justifyContent: 'center', padding: 40 }}><div className="spinner" /></div>}
      {error && !slot && <Empty icon="🤷" title="Topilmadi" text={error} />}
      {slot && done && (
        <div style={{ textAlign: 'center', padding: '10px 4px 4px' }}>
          <div style={{ fontSize: 58 }} className="pulse">{done.recovered ? '🎉' : '✅'}</div>
          <div className="sheet-title" style={{ margin: '8px 0 4px' }}>
            {done.recovered ? 'Vaqt sizniki!' : 'Bron tasdiqlandi'}
          </div>
          <div className="hint" style={{ marginBottom: 16 }}>
            {slot.business_name} · {slot.when}<br />Tasdiq Telegram’dagi bot xabarida ham bor.
          </div>
          {!done.has_phone && (
            <button className="btn block" style={{ marginBottom: 10 }} onClick={askPhone}>
              📱 Raqamni yuborish (ixtiyoriy)
            </button>
          )}
          <button className="btn primary block" onClick={() => { onClose(); goMine?.() }}>Bronlarimga o‘tish</button>
        </div>
      )}
      {slot && !done && (
        <>
          {slot.hot && free && (
            <div className="notice hot" style={{ marginBottom: 12 }}>
              🔥 <b>Bu vaqt hozirgina bo‘shadi.</b> Birinchi tasdiqlagan mijoz oladi — shoshiling!
            </div>
          )}
          <div className="row" style={{ marginBottom: 14 }}>
            <div className="biz-ava lg">{slot.business_emoji}</div>
            <div className="grow">
              <div className="sheet-title" style={{ margin: 0 }}>{slot.business_name}</div>
              <div className="hint">{slot.address || 'Manzil ko‘rsatilmagan'}</div>
            </div>
          </div>
          <div className="card" style={{ padding: '2px 14px', marginBottom: 14 }}>
            <div className="kv"><span>Xizmat</span><span>{slot.service_name}</span></div>
            <div className="kv"><span>Vaqt</span><span>{slot.when} – {slot.end_time}</span></div>
            {slot.master && <div className="kv"><span>Usta</span><span>{slot.master}</span></div>}
            <div className="kv"><span>Davomiyligi</span><span>{slot.duration_min} daqiqa</span></div>
            <div className="kv"><span>Narx</span><span>{price(slot.price)}</span></div>
          </div>
          {error && <div className="notice hot" style={{ marginBottom: 12 }}>{error}</div>}
          {canWait && !error && (
            <div className="notice" style={{ marginBottom: 12 }}>
              {slot.waitlisted
                ? <>🔔 <b>Siz navbatdasiz.</b> Bu vaqt bo‘shasa, Telegram’ga birinchilardan bo‘lib xabar keladi — tezroq tasdiqlagan oladi.</>
                : <>Bu vaqt hozir band. <b>Navbatga turing</b> — mijoz bekor qilsa, sizga darhol xabar keladi.</>}
              {slot.waitlist_count > 0 && <div className="hint" style={{ marginTop: 4 }}>Navbatda: {slot.waitlist_count} kishi</div>}
            </div>
          )}
          {slot.my_booking_id ? (
            <button className="btn ok block" onClick={() => { onClose(); goMine?.() }}>✅ Bu vaqt sizniki — bronlarimda</button>
          ) : free && !error ? (
            <button className={`btn block ${slot.hot ? 'hot' : 'primary'}`} disabled={busy} onClick={book}>
              {busy ? <div className="spinner" /> : slot.hot ? '⚡ Band qilish' : 'Band qilish'}
            </button>
          ) : canWait && !error ? (
            <button className={`btn block ${slot.waitlisted ? 'danger' : 'primary'}`} disabled={busy} onClick={toggleWaitlist}>
              {busy ? <div className="spinner" /> : slot.waitlisted ? 'Navbatdan chiqish' : '🔔 Navbatga turish'}
            </button>
          ) : (
            <button className="btn block" onClick={onClose}>Boshqa vaqt tanlash</button>
          )}
        </>
      )}
    </Sheet>
  )
}

// ================================================================ lenta
export function FeedPage({ openSlot, refreshKey }) {
  const [cat, setCat] = useState('')
  const [hotOnly, setHotOnly] = useState(false)
  const [slots, setSlots] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => {
    setError(null)
    const q = new URLSearchParams({ days: '7' })
    if (cat) q.set('category', cat)
    if (hotOnly) q.set('hot', 'true')
    api(`/api/slots/free?${q}`).then(setSlots).catch((e) => setError(e.message))
  }, [cat, hotOnly])
  useEffect(() => { load() }, [load, refreshKey])

  const hot = (slots || []).filter((s) => s.hot)
  const rest = (slots || []).filter((s) => !s.hot)

  return (
    <div className="page">
      <div className="top">
        <div>
          <h1 className="h1">Bo‘sh vaqtlar</h1>
          <div className="sub">Bekor qilingan vaqtlar birinchi chiqadi</div>
        </div>
        <button className="icon-btn" onClick={() => { haptic(); setSlots(null); load() }} aria-label="Yangilash">↻</button>
      </div>
      <div className="chips">
        <button className={`chip hot-chip ${hotOnly ? 'on' : ''}`} onClick={() => { haptic('select'); setHotOnly(!hotOnly) }}>🔥 Bo‘shaganlar</button>
        <button className={`chip ${!cat ? 'on' : ''}`} onClick={() => setCat('')}>Hammasi</button>
        {CATEGORIES.map((c) => (
          <button key={c.key} className={`chip ${cat === c.key ? 'on' : ''}`} onClick={() => { haptic('select'); setCat(c.key) }}>
            {c.emoji} {c.label}
          </button>
        ))}
      </div>
      {error && <Empty icon="📡" title="Yuklab bo‘lmadi" text={error}><button className="btn" onClick={load}>Qayta urinish</button></Empty>}
      {!slots && !error && <Skeleton />}
      {slots && slots.length === 0 && (
        <Empty icon="🌤" title="Hozircha bo‘sh vaqt yo‘q" text="«Joylar» bo‘limida yoqqan joyga obuna bo‘ling — kimdir bekor qilsa, bo‘shagan vaqt darhol Telegram’ga keladi." />
      )}
      {hot.length > 0 && (
        <>
          <div className="h2">🔥 Hozirgina bo‘shadi <span className="badge hot">{hot.length}</span></div>
          <div className="list">{hot.map((s) => <SlotCard key={s.id} slot={s} onClick={() => openSlot(s.id)} />)}</div>
        </>
      )}
      {groupByDate(rest).map(([date, items]) => (
        <div key={date}>
          <div className="h2">{dayLabel(date)}</div>
          <div className="list">{items.map((s) => <SlotCard key={s.id} slot={s} onClick={() => openSlot(s.id)} />)}</div>
        </div>
      ))}
    </div>
  )
}

// ================================================================ joylar
export function PlacesPage({ openBusiness }) {
  const [cat, setCat] = useState('')
  const [q, setQ] = useState('')
  const [list, setList] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    const t = setTimeout(() => {
      const p = new URLSearchParams()
      if (cat) p.set('category', cat)
      if (q.trim()) p.set('q', q.trim())
      api(`/api/businesses?${p}`).then(setList).catch((e) => setError(e.message))
    }, q ? 300 : 0)
    return () => clearTimeout(t)
  }, [cat, q])

  return (
    <div className="page">
      <div className="top"><h1 className="h1">Joylar</h1></div>
      <input className="input" placeholder="🔎  Nomi yoki manzil bo‘yicha qidirish" value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 12 }} />
      <div className="chips">
        <button className={`chip ${!cat ? 'on' : ''}`} onClick={() => setCat('')}>Hammasi</button>
        {CATEGORIES.map((c) => (
          <button key={c.key} className={`chip ${cat === c.key ? 'on' : ''}`} onClick={() => setCat(c.key)}>{c.emoji} {c.label}</button>
        ))}
      </div>
      {error && <Empty icon="📡" title="Yuklab bo‘lmadi" text={error} />}
      {!list && !error && <Skeleton n={5} />}
      {list && list.length === 0 && <Empty icon="🏙" title="Hech narsa topilmadi" text="Boshqa toifa yoki so‘z bilan qidirib ko‘ring." />}
      <div className="list">
        {(list || []).map((b) => (
          <button key={b.id} className="card biz-card tap" onClick={() => openBusiness(b.id)}>
            <div className="biz-ava">{b.emoji}</div>
            <div className="grow">
              <div className="biz-name ellipsis">{b.name}</div>
              <div className="hint ellipsis">{b.category_label}{b.address ? ` · ${b.address}` : ''}</div>
              <div className="row" style={{ gap: 6, marginTop: 5 }}>
                {b.free_count > 0 ? <span className="badge ok">{b.free_count} ta bo‘sh vaqt</span> : <span className="badge">Bo‘sh vaqt yo‘q</span>}
                {b.subscribed && <span className="badge accent">🔔 Obunasiz</span>}
              </div>
            </div>
            <span className="muted" style={{ fontSize: 22 }}>›</span>
          </button>
        ))}
      </div>
    </div>
  )
}

// ================================================================ tashkilot sahifasi
export function BusinessPage({ id, openSlot, refreshKey }) {
  const toast = useToast()
  const [biz, setBiz] = useState(null)
  const [slots, setSlots] = useState(null)
  const [service, setService] = useState(null)
  const [date, setDate] = useState(null)
  const [subSheet, setSubSheet] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(() => {
    api(`/api/businesses/${id}`).then(setBiz).catch((e) => setError(e.message))
    api(`/api/businesses/${id}/slots?days=14&include_booked=true`).then(setSlots).catch(() => setSlots([]))
  }, [id])
  useEffect(() => { load() }, [load, refreshKey])

  const filtered = useMemo(() => (slots || []).filter((s) => !service || s.service_id === service), [slots, service])
  const byDate = useMemo(() => groupByDate(filtered), [filtered])
  const activeDate = date && byDate.some(([d]) => d === date) ? date : byDate[0]?.[0]
  const daySlots = byDate.find(([d]) => d === activeDate)?.[1] || []
  const dayFree = daySlots.filter((s) => s.status === 'free').length

  async function subscribe(serviceId) {
    try {
      const r = await api(`/api/businesses/${id}/subscribe`, { method: 'POST', body: { service_id: serviceId } })
      setBiz({ ...biz, subscribed: true, subscribed_service_id: r.service_id, subscribers: biz.subscribed ? biz.subscribers : biz.subscribers + 1 })
      setSubSheet(false)
      toast('🔔 Obuna bo‘ldingiz. Bo‘sh vaqt chiqsa, darhol xabar beramiz', 'success')
      if (!r.bot_started) await requestWriteAccess()
    } catch (e) { toast(e.message, 'error') }
  }
  async function unsubscribe() {
    if (!(await confirmDialog('Obunani bekor qilasizmi? Bo‘sh vaqtlar haqida xabar kelmaydi.'))) return
    try {
      await api(`/api/businesses/${id}/subscribe`, { method: 'DELETE' })
      setBiz({ ...biz, subscribed: false, subscribers: Math.max(0, biz.subscribers - 1) })
      setSubSheet(false)
    } catch (e) { toast(e.message, 'error') }
  }

  if (error) return <div className="page"><Empty icon="🤷" title="Topilmadi" text={error} /></div>
  if (!biz) return <div className="page"><Skeleton n={3} /></div>

  return (
    <div className="page">
      <div className="card" style={{ marginBottom: 12 }}>
        <div className="row" style={{ alignItems: 'flex-start' }}>
          <div className="biz-ava lg">{biz.emoji}</div>
          <div className="grow">
            <div className="h1" style={{ fontSize: 22 }}>{biz.name}</div>
            <div className="hint">{biz.category_label}</div>
            {biz.address && <div style={{ marginTop: 4, fontSize: 14 }}>📍 {biz.address}</div>}
            {biz.phone && <a href={`tel:${biz.phone}`} style={{ display: 'block', marginTop: 2, fontSize: 14 }}>📞 {biz.phone}</a>}
          </div>
        </div>
        {biz.description && <div style={{ marginTop: 10, fontSize: 14 }}>{biz.description}</div>}
        <div className="row between" style={{ marginTop: 12 }}>
          <span className="hint">🔔 {biz.subscribers} obunachi</span>
          {!biz.is_owner && (
            <button className={`bell ${biz.subscribed ? 'on' : ''}`} onClick={() => { haptic(); setSubSheet(true) }}>
              {biz.subscribed ? '🔔 Obunasiz' : '🔔 Bo‘sh vaqtni kutaman'}
            </button>
          )}
        </div>
      </div>

      {!biz.subscribed && !biz.is_owner && (
        <div className="notice" style={{ marginBottom: 12 }}>
          Mos vaqt yo‘qmi? <b>Obuna bo‘ling</b> — kimdir bronni bekor qilsa, bo‘shagan vaqt sizga Telegram’da darhol keladi.
        </div>
      )}

      {biz.services.length > 1 && (
        <div className="chips">
          <button className={`chip ${!service ? 'on' : ''}`} onClick={() => setService(null)}>Barcha xizmatlar</button>
          {biz.services.map((s) => (
            <button key={s.id} className={`chip ${service === s.id ? 'on' : ''}`} onClick={() => setService(s.id)}>{s.name}</button>
          ))}
        </div>
      )}

      <div className="h2">Bo‘sh vaqtlar</div>
      {!slots && <Skeleton n={2} />}
      {slots && byDate.length === 0 && <Empty icon="🗓" title="Yaqin kunlarda vaqt yo‘q" text="Obuna bo‘lsangiz, vaqt bo‘shashi bilan xabar beramiz." />}
      {byDate.length > 0 && (
        <>
          <div className="days">
            {byDate.map(([d, items]) => {
              const { day } = dayParts(d)
              return (
                <button key={d} className={`day ${d === activeDate ? 'on' : ''}`} onClick={() => { haptic('select'); setDate(d) }}>
                  <small>{shortDay(d)}</small><b>{day}</b>
                  <i>{items.some((s) => s.hot) && <span style={{ background: 'var(--hot)' }} />}<span style={{ background: 'var(--ok)' }} /></i>
                </button>
              )
            })}
          </div>
          <div className="hint" style={{ margin: '4px 2px 10px' }}>
            {dayLabel(activeDate)} · {dayFree} ta bo‘sh{daySlots.length > dayFree ? ` · ${daySlots.length - dayFree} ta band (navbatga turish mumkin)` : ''}
          </div>
          <div className="times">
            {daySlots.map((s) => {
              const booked = s.status !== 'free'
              const cls = s.mine ? 'mine' : booked ? (s.waitlisted ? 'booked wait' : 'booked') : s.hot ? 'hot' : ''
              return (
                <button key={s.id} className={`time-btn ${cls}`} onClick={() => { haptic(); openSlot(s.id) }}>
                  {s.time}
                  {booked && <small>{s.mine ? 'sizniki' : s.waitlisted ? '🔔 navbatda' : 'band'}</small>}
                </button>
              )
            })}
          </div>
        </>
      )}

      {biz.services.length > 0 && (
        <>
          <div className="h2">Xizmatlar va narxlar</div>
          <div className="group">
            {biz.services.map((s) => (
              <div key={s.id} className="group-item">
                <div className="grow"><div style={{ fontWeight: 600 }}>{s.name}</div><div className="hint">{s.duration_min} daqiqa</div></div>
                <b>{price(s.price)}</b>
              </div>
            ))}
          </div>
        </>
      )}

      <Sheet open={subSheet} onClose={() => setSubSheet(false)} title="Bo‘sh vaqt chiqsa xabar beraylikmi?">
        <div className="hint" style={{ marginBottom: 12 }}>
          Kimdir bronni bekor qilsa, Telegram’ga xabar keladi. Birinchi bo‘lib «Band qilish»ni bosgan mijoz vaqtni oladi.
        </div>
        <div className="group" style={{ marginBottom: 12 }}>
          <button className="group-item tap" style={{ width: '100%', textAlign: 'left' }} onClick={() => subscribe(null)}>
            <div className="grow" style={{ fontWeight: 600 }}>Istalgan xizmat</div>
            {biz.subscribed && !biz.subscribed_service_id && <span className="badge accent">✓</span>}
          </button>
          {biz.services.map((s) => (
            <button key={s.id} className="group-item tap" style={{ width: '100%', textAlign: 'left' }} onClick={() => subscribe(s.id)}>
              <div className="grow" style={{ fontWeight: 600 }}>Faqat: {s.name}</div>
              {biz.subscribed_service_id === s.id && <span className="badge accent">✓</span>}
            </button>
          ))}
        </div>
        {biz.subscribed && <button className="btn danger block" onClick={unsubscribe}>Obunani bekor qilish</button>}
      </Sheet>
    </div>
  )
}

// ================================================================ bronlarim
export function MyBookingsPage({ openSlot, openBusiness, refreshKey, onChanged }) {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [subs, setSubs] = useState([])
  const [waits, setWaits] = useState([])
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)

  const load = useCallback(() => {
    api('/api/my/bookings').then(setData).catch((e) => setError(e.message))
    api('/api/my/subscriptions').then(setSubs).catch(() => {})
    api('/api/my/waitlist').then(setWaits).catch(() => {})
  }, [])
  useEffect(() => { load() }, [load, refreshKey])

  async function cancel(b) {
    const ok = await confirmDialog(`${b.slot.business_name}\n${b.slot.when}\n\nBronni bekor qilasizmi? Vaqt navbatdagi mijozlarga taklif qilinadi.`)
    if (!ok) return
    setBusy(b.id)
    try {
      await api(`/api/bookings/${b.id}/cancel`, { method: 'POST' })
      toast('Bron bekor qilindi. Oldindan xabar berganingiz uchun rahmat!', 'success')
      load(); onChanged?.()
    } catch (e) { toast(e.message, 'error') } finally { setBusy(null) }
  }

  const statusBadge = (b) => {
    if (b.status === 'cancelled') return <span className="badge danger">Bekor qilingan</span>
    if (b.status === 'completed') return <span className="badge ok">Tashrif bo‘ldi</span>
    if (b.status === 'no_show') return <span className="badge">Kelinmadi</span>
    return <span className="badge">O‘tgan</span>
  }

  return (
    <div className="page">
      <div className="top"><h1 className="h1">Bronlarim</h1></div>
      {error && <Empty icon="📡" title="Yuklab bo‘lmadi" text={error} />}
      {!data && !error && <Skeleton n={2} />}
      {data && data.upcoming.length === 0 && (
        <Empty icon="🎟" title="Faol bron yo‘q" text="«Bo‘sh vaqtlar» bo‘limidan qulay vaqtni tanlang." />
      )}
      <div className="list">
        {data?.upcoming.map((b) => (
          <div key={b.id} className="card">
            <div className="row" style={{ alignItems: 'flex-start' }}>
              <div className="slot-time" style={{ flex: '0 0 66px', minHeight: 64 }}>
                <b>{b.slot.time}</b><span>{shortDay(b.slot.date)}</span>
              </div>
              <div className="grow">
                <div className="row" style={{ gap: 6, marginBottom: 2 }}>
                  {b.recovered && <span className="badge hot">🔥 Bo‘shagan vaqt</span>}
                  <span className="badge ok">{b.confirmed ? '✅ Kelishingiz tasdiqlangan' : 'Tasdiqlangan'}</span>
                </div>
                <div className="slot-title">{b.slot.business_emoji} {b.slot.business_name}</div>
                <div className="slot-meta">{b.slot.service_name}{b.slot.master ? ` · ${b.slot.master}` : ''}</div>
                <div className="slot-meta">{dayLabel(b.slot.date)} · {b.slot.time}–{b.slot.end_time} · {price(b.slot.price)}</div>
                {b.slot.address && <div className="slot-meta">📍 {b.slot.address}</div>}
              </div>
            </div>
            <div className="row" style={{ marginTop: 12 }}>
              {b.business_phone && <a className="btn sm" href={`tel:${b.business_phone}`}>📞 Qo‘ng‘iroq</a>}
              <button className="btn sm" onClick={() => openBusiness(b.slot.business_id)}>Joy haqida</button>
              <div className="grow" />
              {b.can_cancel && <button className="btn sm danger" disabled={busy === b.id} onClick={() => cancel(b)}>Bekor qilish</button>}
            </div>
          </div>
        ))}
      </div>

      {waits.length > 0 && (
        <>
          <div className="h2">⏳ Navbatdagi vaqtlarim</div>
          <div className="hint" style={{ margin: '-4px 2px 10px' }}>Bu vaqtlar band. Bo‘shasa, sizga birinchilardan bo‘lib xabar keladi.</div>
          <div className="list">
            {waits.map((s) => <SlotCard key={s.id} slot={s} onClick={() => openSlot(s.id)} />)}
          </div>
        </>
      )}

      {subs.length > 0 && (
        <>
          <div className="h2">🔔 Kutayotgan joylarim</div>
          <div className="group">
            {subs.map((s) => (
              <button key={s.business.id} className="group-item tap" style={{ width: '100%', textAlign: 'left' }} onClick={() => openBusiness(s.business.id)}>
                <div className="biz-ava" style={{ width: 40, height: 40, flexBasis: 40, fontSize: 20, borderRadius: 12 }}>{s.business.emoji}</div>
                <div className="grow">
                  <div style={{ fontWeight: 600 }} className="ellipsis">{s.business.name}</div>
                  <div className="hint">{s.service_id ? s.business.services.find((x) => x.id === s.service_id)?.name || 'Bitta xizmat' : 'Istalgan xizmat'}</div>
                </div>
                <span className="muted">›</span>
              </button>
            ))}
          </div>
        </>
      )}

      {data?.history.length > 0 && (
        <>
          <div className="h2">Tarix</div>
          <div className="group">
            {data.history.map((b) => (
              <div key={b.id} className="group-item">
                <div className="grow">
                  <div style={{ fontWeight: 600 }} className="ellipsis">{b.slot.business_name} · {b.slot.service_name}</div>
                  <div className="hint">{dayLabel(b.slot.date)}, {b.slot.time}</div>
                </div>
                {statusBadge(b)}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

export function OutsideTelegram({ bot }) {
  return (
    <div className="center-screen">
      <div style={{ fontSize: 64 }}>📅</div>
      <h1 className="h1">Bron</h1>
      <div className="sub" style={{ maxWidth: 320 }}>
        Salon, klinika, avtoservisga navbat. Kimdir bekor qilsa — bo‘shagan vaqt darhol sizga.<br /><br />
        Ilova Telegram ichida ishlaydi.
      </div>
      <button className="btn primary block" style={{ maxWidth: 320, marginTop: 10 }} onClick={() => openLink(`https://t.me/${bot}`)}>
        Telegram’da ochish
      </button>
    </div>
  )
}
