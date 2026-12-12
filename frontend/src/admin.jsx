import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { compactPrice, dayLabel, price, shortDay, timeAgo } from './format'
import { confirmDialog, haptic, openLink } from './tg'
import { Empty, Sheet, Skeleton, useToast } from './ui'

export function AdminPage() {
  const [view, setView] = useState('overview')
  return (
    <div className="page">
      <div className="top">
        <div>
          <h1 className="h1">Admin</h1>
          <div className="sub">Butun platforma nazorati</div>
        </div>
        <span className="badge accent" style={{ fontSize: 13, padding: '6px 10px' }}>🛡 Bosh admin</span>
      </div>
      <div className="chips">
        {[['overview', '📊 Umumiy'], ['biz', '🏢 Tashkilotlar'], ['users', '👥 Foydalanuvchilar'], ['bookings', '🎟 Bronlar'], ['send', '📢 Xabar']].map(([k, l]) => (
          <button key={k} className={`chip ${view === k ? 'on' : ''}`} onClick={() => { haptic('select'); setView(k) }}>{l}</button>
        ))}
      </div>
      {view === 'overview' && <Overview />}
      {view === 'biz' && <Businesses />}
      {view === 'users' && <Users />}
      {view === 'bookings' && <Bookings />}
      {view === 'send' && <Broadcast />}
    </div>
  )
}

// ================================================================ umumiy
function Overview() {
  const [d, setD] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => { api('/api/admin/overview').then(setD).catch((e) => setError(e.message)) }, [])
  if (error) return <Empty icon="📡" title="Yuklab bo‘lmadi" text={error} />
  if (!d) return <Skeleton n={4} />
  return (
    <>
      <div className="hero">
        <small>Platforma bo‘yicha saqlab qolingan daromad</small>
        <b>{price(d.recovered_revenue)}</b>
        <div style={{ fontSize: 13.5, opacity: 0.92 }}>
          {d.recovered} ta bo‘shagan vaqt qayta sotildi{d.recovery_rate != null ? ` · qutqarish ${d.recovery_rate}%` : ''}
        </div>
      </div>
      <div className="stats">
        <div className="stat"><b>{d.users}</b><span>Foydalanuvchi (+{d.users_week} hafta)</span></div>
        <div className="stat"><b>{d.businesses}</b><span>Tashkilot{d.businesses_blocked ? ` · ${d.businesses_blocked} bloklangan` : ''}</span></div>
        <div className="stat"><b>{d.bookings}</b><span>Jami bron (+{d.bookings_week} hafta)</span></div>
        <div className="stat"><b>{d.bookings_active}</b><span>Faol bron</span></div>
        <div className="stat"><b>{d.bookings_cancelled}</b><span>Bekor qilingan</span></div>
        <div className="stat"><b>{d.subscriptions}</b><span>Obunalar</span></div>
        <div className="stat"><b>{d.offers}</b><span>E’lon ({d.offers_sent} xabar)</span></div>
        <div className="stat"><b style={{ color: d.lost ? 'var(--danger)' : undefined }}>{compactPrice(d.lost_revenue)}</b><span>Yo‘qotilgan ({d.lost} ta)</span></div>
        <div className="stat"><b>{d.upcoming_booked}</b><span>Kelgusi band vaqt</span></div>
        <div className="stat"><b>{d.upcoming_free}</b><span>Kelgusi bo‘sh vaqt</span></div>
        <div className="stat"><b>{d.bookings_completed}</b><span>Tashrif bo‘ldi</span></div>
        <div className="stat"><b>{d.blocked_users}</b><span>Bloklangan foydalanuvchi</span></div>
      </div>
      <div className="h2">🏆 Eng ko‘p daromad saqlagan tashkilotlar</div>
      {d.top.length === 0 ? (
        <Empty icon="♻️" title="Hali qayta sotilgan vaqt yo‘q" />
      ) : (
        <div className="group">
          {d.top.map((t, i) => (
            <div key={t.id} className="group-item">
              <b style={{ width: 20, color: 'var(--hint)' }}>{i + 1}</b>
              <div style={{ fontSize: 22 }}>{t.emoji}</div>
              <div className="grow"><div style={{ fontWeight: 600 }} className="ellipsis">{t.name}</div><div className="hint">{t.recovered} ta qayta sotildi</div></div>
              <span className="badge ok">+{compactPrice(t.revenue)}</span>
            </div>
          ))}
        </div>
      )}
    </>
  )
}

// ================================================================ tashkilotlar
function Businesses() {
  const toast = useToast()
  const [q, setQ] = useState('')
  const [list, setList] = useState(null)
  const [active, setActive] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api(`/api/admin/businesses?q=${encodeURIComponent(q)}`).then(setList).catch((e) => toast(e.message, 'error'))
  }, [q, toast])
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t) }, [load, q])

  async function toggle(b) {
    const block = b.is_active
    if (!(await confirmDialog(block
      ? `«${b.name}» bloklansinmi? Uning bo‘sh vaqtlari mijozlarga ko‘rinmaydi va egasiga xabar boradi.`
      : `«${b.name}» qayta faollashtirilsinmi?`))) return
    setBusy(true)
    try {
      await api(`/api/admin/businesses/${b.id}/${block ? 'block' : 'unblock'}`, { method: 'POST' })
      toast(block ? 'Tashkilot bloklandi' : 'Tashkilot faollashtirildi', 'success')
      setActive(null); load()
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }

  return (
    <>
      <input className="input" placeholder="🔎  Nomi, manzil yoki egasi" value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 12 }} />
      {!list ? <Skeleton n={4} /> : list.length === 0 ? <Empty icon="🏢" title="Tashkilot topilmadi" /> : (
        <div className="list">
          {list.map((b) => (
            <button key={b.id} className="card biz-card tap" style={{ opacity: b.is_active ? 1 : 0.6 }} onClick={() => setActive(b)}>
              <div className="biz-ava">{b.emoji}</div>
              <div className="grow">
                <div className="row" style={{ gap: 6 }}>
                  <div className="biz-name ellipsis">{b.name}</div>
                  {!b.is_active && <span className="badge danger">Bloklangan</span>}
                </div>
                <div className="hint ellipsis">{b.owner.name}{b.owner.username ? ` · @${b.owner.username}` : ''}</div>
                <div className="row wrap" style={{ gap: 5, marginTop: 5 }}>
                  <span className="badge">{b.stats.bookings} bron</span>
                  <span className="badge hot">♻️ {b.stats.recovered}</span>
                  <span className="badge ok">+{compactPrice(b.stats.recovered_revenue)}</span>
                  <span className="badge accent">🔔 {b.stats.subscribers}</span>
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
      <Sheet open={!!active} onClose={() => setActive(null)} title={active ? `${active.emoji} ${active.name}` : ''}>
        {active && (
          <>
            <div className="card" style={{ padding: '2px 14px', marginBottom: 12 }}>
              <div className="kv"><span>Toifa</span><span>{active.category_label}</span></div>
              {active.address && <div className="kv"><span>Manzil</span><span>{active.address}</span></div>}
              {active.phone && <div className="kv"><span>Telefon</span><a href={`tel:${active.phone}`}>{active.phone}</a></div>}
              <div className="kv"><span>Egasi</span><span>{active.owner.name}</span></div>
              <div className="kv"><span>Telegram ID</span><span className="tnum">{active.owner.tg_id}</span></div>
              {active.channel && <div className="kv"><span>Kanal</span><span>{active.channel}</span></div>}
              <div className="kv"><span>Qo‘shilgan</span><span>{timeAgo(active.created_at)}</span></div>
              <div className="kv"><span>Xizmatlar</span><span>{active.services.length} ta</span></div>
              <div className="kv"><span>Kelgusi vaqtlar</span><span>{active.stats.upcoming_slots} ta</span></div>
              <div className="kv"><span>Bron / bekor</span><span>{active.stats.bookings} / {active.stats.cancelled}</span></div>
              <div className="kv"><span>Saqlangan daromad</span><span>{price(active.stats.recovered_revenue)}</span></div>
            </div>
            {active.owner.username && (
              <button className="btn block" style={{ marginBottom: 10 }} onClick={() => openLink(`https://t.me/${active.owner.username}`)}>✈️ Egasiga yozish (@{active.owner.username})</button>
            )}
            <button className={`btn block ${active.is_active ? 'danger' : 'ok'}`} disabled={busy} onClick={() => toggle(active)}>
              {active.is_active ? '⛔ Bloklash' : '✅ Faollashtirish'}
            </button>
          </>
        )}
      </Sheet>
    </>
  )
}

// ================================================================ foydalanuvchilar
function Users() {
  const toast = useToast()
  const [q, setQ] = useState('')
  const [list, setList] = useState(null)

  const load = useCallback(() => {
    api(`/api/admin/users?q=${encodeURIComponent(q)}`).then(setList).catch((e) => toast(e.message, 'error'))
  }, [q, toast])
  useEffect(() => { const t = setTimeout(load, q ? 300 : 0); return () => clearTimeout(t) }, [load, q])

  async function toggleOwner(u) {
    const grant = !u.can_own
    if (!(await confirmDialog(grant
      ? `${u.name} ga tashkilot egasi huquqi berilsinmi? Unda «Biznesim» bo‘limi ochiladi va botdan xabar boradi.`
      : `${u.name} dan tashkilot egasi huquqi olinsinmi? «Biznesim» bo‘limi yopiladi (tashkiloti o‘chmaydi).`))) return
    try {
      await api(`/api/admin/users/${u.id}/${grant ? 'grant-owner' : 'revoke-owner'}`, { method: 'POST' })
      toast(grant ? '🏢 Tashkilot egasi huquqi berildi' : 'Huquq olib qo‘yildi', 'success'); load()
    } catch (e) { toast(e.message, 'error') }
  }

  async function toggle(u) {
    const block = !u.is_blocked
    if (!(await confirmDialog(block ? `${u.name} bloklansinmi? U bron qila olmaydi va botdan foydalana olmaydi.` : `${u.name} blokdan chiqarilsinmi?`))) return
    try {
      await api(`/api/admin/users/${u.id}/${block ? 'block' : 'unblock'}`, { method: 'POST' })
      toast(block ? 'Bloklandi' : 'Blokdan chiqarildi', 'success'); load()
    } catch (e) { toast(e.message, 'error') }
  }

  return (
    <>
      <div className="notice" style={{ marginBottom: 12 }}>
        «Biznesim» bo‘limi faqat <b>🏢 Ega qilish</b> bosilgan foydalanuvchilarga ochiladi. Foydalanuvchi ro‘yxatda chiqishi uchun botga kamida bir marta <code>/start</code> bosgan bo‘lishi kerak — ID bo‘yicha qidiring.
      </div>
      <input className="input" placeholder="🔎  Ism, @username, telefon yoki Telegram ID" value={q} onChange={(e) => setQ(e.target.value)} style={{ marginBottom: 12 }} />
      {!list ? <Skeleton n={5} /> : list.length === 0 ? <Empty icon="👥" title="Topilmadi" /> : (
        <div className="group">
          {list.map((u) => (
            <div key={u.id} className="group-item" style={{ alignItems: 'flex-start', opacity: u.is_blocked ? 0.6 : 1 }}>
              <div className="biz-ava" style={{ width: 40, height: 40, flexBasis: 40, fontSize: 18, borderRadius: 12 }}>{u.is_admin ? '🛡' : u.business ? '🏢' : '👤'}</div>
              <div className="grow">
                <div className="row" style={{ gap: 6 }}>
                  <b className="ellipsis">{u.name}</b>
                  {u.is_blocked && <span className="badge danger">Bloklangan</span>}
                </div>
                <div className="hint ellipsis">
                  {u.username ? `@${u.username} · ` : ''}{u.phone ? `${u.phone} · ` : ''}ID {u.tg_id}
                </div>
                {u.business && <div className="hint ellipsis">🏢 {u.business}</div>}
                {u.can_own && !u.is_admin && <span className="badge ok" style={{ marginTop: 4 }}>🏢 Tashkilot egasi huquqi</span>}
                <div className="row wrap" style={{ gap: 5, marginTop: 5 }}>
                  <span className="badge">{u.stats.bookings} bron</span>
                  {u.stats.cancelled > 0 && <span className="badge">{u.stats.cancelled} bekor</span>}
                  {u.stats.no_show > 0 && <span className="badge danger">{u.stats.no_show} kelmagan</span>}
                  {u.stats.recovered > 0 && <span className="badge hot">♻️ {u.stats.recovered}</span>}
                  {!u.bot_started && <span className="badge">bot ochilmagan</span>}
                </div>
              </div>
              {!u.is_admin && (
                <div className="row" style={{ flexDirection: 'column', gap: 6, alignItems: 'stretch' }}>
                  <button className={`btn sm ${u.can_own ? '' : 'primary'}`} onClick={() => toggleOwner(u)}>{u.can_own ? 'Egalikni olish' : '🏢 Ega qilish'}</button>
                  <button className={`btn sm ${u.is_blocked ? 'ok' : 'danger'}`} onClick={() => toggle(u)}>{u.is_blocked ? 'Ochish' : 'Bloklash'}</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  )
}

// ================================================================ bronlar
const B_STATUS = {
  active: ['Faol', 'ok'],
  cancelled: ['Bekor', 'danger'],
  completed: ['Keldi', 'accent'],
  no_show: ['Kelmadi', ''],
}

function Bookings() {
  const toast = useToast()
  const [status, setStatus] = useState('')
  const [list, setList] = useState(null)
  useEffect(() => {
    setList(null)
    api(`/api/admin/bookings${status ? `?status=${status}` : ''}`).then(setList).catch((e) => toast(e.message, 'error'))
  }, [status, toast])

  return (
    <>
      <div className="seg" style={{ marginBottom: 12 }}>
        {[['', 'Hammasi'], ['active', 'Faol'], ['cancelled', 'Bekor'], ['recovered', '♻️ Qayta']].map(([k, l]) => (
          <button key={k} className={status === k ? 'on' : ''} onClick={() => setStatus(k)}>{l}</button>
        ))}
      </div>
      {!list ? <Skeleton n={5} /> : list.length === 0 ? <Empty icon="🎟" title="Bron yo‘q" /> : (
        <div className="group">
          {list.map((b) => {
            const [label, tone] = B_STATUS[b.status] || ['—', '']
            return (
              <div key={b.id} className="group-item" style={{ alignItems: 'flex-start' }}>
                <div className="tnum" style={{ width: 48, textAlign: 'center' }}>
                  <b style={{ fontSize: 15 }}>{b.slot.time}</b>
                  <div className="hint" style={{ fontSize: 11 }}>{shortDay(b.slot.date)}</div>
                </div>
                <div className="grow">
                  <div style={{ fontWeight: 600 }} className="ellipsis">{b.slot.business_emoji} {b.slot.business_name}</div>
                  <div className="hint ellipsis">{b.client.name}{b.client.guest ? ' (telefon)' : ''} · {b.slot.service_name}</div>
                  <div className="hint">{dayLabel(b.slot.date)} · {price(b.slot.price)} · {timeAgo(b.created_at)}</div>
                </div>
                <div className="row" style={{ flexDirection: 'column', gap: 4, alignItems: 'flex-end' }}>
                  <span className={`badge ${tone}`}>{label}</span>
                  {b.recovered && <span className="badge hot">♻️</span>}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </>
  )
}

// ================================================================ xabar yuborish
function Broadcast() {
  const toast = useToast()
  const [text, setText] = useState('')
  const [target, setTarget] = useState('all')
  const [busy, setBusy] = useState(false)
  const labels = { all: 'barcha foydalanuvchilarga', owners: 'tashkilot egalariga', clients: 'mijozlarga' }

  async function send() {
    if (text.trim().length < 2) return toast('Xabar matnini yozing', 'error')
    if (!(await confirmDialog(`Xabar ${labels[target]} yuborilsinmi?`))) return
    setBusy(true)
    try {
      const r = await api('/api/admin/broadcast', { method: 'POST', body: { text: text.trim(), target } })
      toast(`📢 ${r.queued} kishiga yuborilmoqda. Natija botga keladi.`, 'success')
      setText('')
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }

  return (
    <>
      <div className="field">
        <label>Kimga</label>
        <div className="seg">
          {[['all', 'Hammaga'], ['clients', 'Mijozlarga'], ['owners', 'Tashkilotlarga']].map(([k, l]) => (
            <button key={k} className={target === k ? 'on' : ''} onClick={() => setTarget(k)}>{l}</button>
          ))}
        </div>
      </div>
      <div className="field">
        <label>Xabar matni</label>
        <textarea className="input" style={{ minHeight: 140 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Masalan: Botga yangi klinikalar qo‘shildi — bo‘sh vaqtlarni ko‘ring!" />
        <div className="hint" style={{ paddingLeft: 2 }}>{text.length} / 3500 · Xabar bot nomidan yuboriladi</div>
      </div>
      <button className="btn primary block" disabled={busy} onClick={send}>{busy ? <div className="spinner" /> : '📢 Yuborish'}</button>
    </>
  )
}
