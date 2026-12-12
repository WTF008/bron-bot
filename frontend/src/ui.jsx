import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { onSlow } from './api'
import { price, untilLabel } from './format'
import { haptic } from './tg'

// ---------------------------------------------------------------- toast
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }) {
  const [toast, setToast] = useState(null)
  const show = useCallback((text, type = 'info') => {
    if (type === 'error') haptic('error')
    if (type === 'success') haptic('success')
    setToast({ text, type, id: Date.now() })
  }, [])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), toast.type === 'error' ? 3500 : 2600)
    return () => clearTimeout(t)
  }, [toast])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {toast && <div key={toast.id} className={`toast ${toast.type}`}>{toast.text}</div>}
    </ToastCtx.Provider>
  )
}

// ---------------------------------------------------------------- server uyg'onmoqda
export function WakingBanner() {
  const [slow, setSlow] = useState(false)
  useEffect(() => onSlow(setSlow), [])
  if (!slow) return null
  return (
    <div className="waking">
      <div className="spinner" />
      <div>Server uyg‘onmoqda… Birinchi ochilishda 30–50 soniya ketishi mumkin.</div>
    </div>
  )
}

// ---------------------------------------------------------------- sheet
export function Sheet({ open, onClose, title, children }) {
  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [open])
  if (!open) return null
  return (
    <div className="overlay" onClick={onClose}>
      <div className="sheet" onClick={(e) => e.stopPropagation()}>
        <div className="grabber" />
        {title && <div className="sheet-title">{title}</div>}
        {children}
      </div>
    </div>
  )
}

export function Empty({ icon = '🗓', title, text, children }) {
  return (
    <div className="empty">
      <div className="big">{icon}</div>
      {title && <b>{title}</b>}
      {text && <div>{text}</div>}
      {children && <div style={{ marginTop: 16 }}>{children}</div>}
    </div>
  )
}

export function Skeleton({ n = 4 }) {
  return (
    <div className="list">
      {Array.from({ length: n }).map((_, i) => <div key={i} className="skel" />)}
    </div>
  )
}

export function SlotCard({ slot, onClick, showBusiness = true }) {
  const soon = untilLabel(slot.start_at)
  return (
    <button className={`slot tap ${slot.hot ? 'hot' : ''}`} onClick={onClick}>
      <div className="slot-time">
        <b>{slot.time}</b>
        <span>{slot.duration_min} daq</span>
      </div>
      <div className="slot-body">
        <div className="row" style={{ gap: 6 }}>
          {slot.hot && <span className="badge hot">🔥 Bo‘shadi</span>}
          {soon && <span className="badge accent">{soon}</span>}
        </div>
        <div className="slot-title ellipsis">
          {showBusiness ? `${slot.business_emoji} ${slot.business_name}` : slot.service_name}
        </div>
        <div className="slot-meta ellipsis">
          {showBusiness ? slot.service_name : slot.when}
          {slot.master ? ` · ${slot.master}` : ''}
        </div>
      </div>
      <div className="slot-price">{price(slot.price)}</div>
    </button>
  )
}

// ---------------------------------------------------------------- ikonkalar
const I = (d) => (props) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" {...props}>{d}</svg>
)
export const Icons = {
  flame: I(<path d="M12 22c4 0 7-2.7 7-6.8 0-3.1-1.9-5.6-3.6-7.4-.4 1.9-1.4 3.2-2.7 3.7.3-3.1-1-6.1-3.7-8.5C9 6.5 5 9.4 5 15.2 5 19.3 8 22 12 22Z" />),
  pin: I(<><path d="M12 21s-7-6.1-7-11.5A7 7 0 0 1 19 9.5C19 14.9 12 21 12 21Z" /><circle cx="12" cy="9.5" r="2.5" /></>),
  ticket: I(<><path d="M4 7.5A1.5 1.5 0 0 1 5.5 6h13A1.5 1.5 0 0 1 20 7.5V10a2 2 0 0 0 0 4v2.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 16.5V14a2 2 0 0 0 0-4Z" /><path d="M14 6v12" strokeDasharray="2 2.5" /></>),
  shield: I(<><path d="M12 3 5 6v5.5c0 4.3 3 8 7 9.5 4-1.5 7-5.2 7-9.5V6Z" /><path d="m9 12 2 2 4-4" /></>),
  store: I(<><path d="M4 9.5 5.5 4h13L20 9.5" /><path d="M4 9.5a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0 2.7 2.7 0 0 0 5.3 0" /><path d="M5.5 12v8h13v-8" /><path d="M10 20v-4.5h4V20" /></>),
}

export function TabBar({ tab, setTab, badges = {}, showAdmin = false, showBiz = false }) {
  const tabs = [
    ['feed', 'Bo‘sh vaqtlar', Icons.flame],
    ['places', 'Joylar', Icons.pin],
    ['mine', 'Bronlarim', Icons.ticket],
  ]
  if (showBiz) tabs.push(['biz', 'Biznesim', Icons.store])
  if (showAdmin) tabs.push(['admin', 'Admin', Icons.shield])
  return (
    <nav className="tabbar">
      {tabs.map(([key, label, Icon]) => (
        <button
          key={key}
          className={`tab ${tab === key ? 'on' : ''}`}
          onClick={() => { haptic('select'); setTab(key) }}
        >
          <Icon />
          {label}
          {badges[key] ? <span className="dot">{badges[key]}</span> : null}
        </button>
      ))}
    </nav>
  )
}
