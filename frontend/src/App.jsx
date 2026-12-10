import { useCallback, useEffect, useState } from 'react'
import { api, hasAuth } from './api'
import { BusinessPage, FeedPage, MyBookingsPage, OutsideTelegram, PlacesPage, SlotSheet } from './client'
import { OwnerPage } from './owner'
import { AdminPage } from './admin'
import { BOT_USERNAME, onBackButton, startParam } from './tg'
import { TabBar, WakingBanner } from './ui'

function initialRoute() {
  const p = new URLSearchParams(location.search)
  const route = { tab: 'feed', stack: [], slot: null }
  const tab = p.get('tab')
  if (['feed', 'places', 'mine', 'biz', 'admin'].includes(tab)) route.tab = tab
  const slot = p.get('slot') || (startParam.startsWith('slot_') ? startParam.slice(5) : null)
  const biz = p.get('business') || (startParam.startsWith('b_') ? startParam.slice(2) : null)
  if (biz && /^\d+$/.test(biz)) { route.tab = 'places'; route.stack = [{ type: 'business', id: Number(biz) }] }
  if (slot && /^\d+$/.test(slot)) route.slot = Number(slot)
  return route
}

export default function App() {
  const [route] = useState(initialRoute)
  const [tab, setTabState] = useState(route.tab)
  const [stack, setStack] = useState(route.stack)
  const [slotId, setSlotId] = useState(route.slot)
  const [me, setMe] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [blocked, setBlocked] = useState(false)

  const reloadMe = useCallback(() => api('/api/me').then(setMe).catch((e) => {
    if (e.code === 'blocked') setBlocked(true)
    setMe({ user: null, business: null })
  }), [])
  useEffect(() => { if (hasAuth) reloadMe() }, [reloadMe])

  const setTab = (t) => { setStack([]); setTabState(t); window.scrollTo(0, 0) }
  const openBusiness = (id) => { setStack((s) => [...s, { type: 'business', id }]); window.scrollTo(0, 0) }
  const openSlot = (id) => setSlotId(id)
  const bump = () => setRefreshKey((k) => k + 1)

  // Telegram "Orqaga" tugmasi
  useEffect(() => {
    if (slotId) return onBackButton(() => setSlotId(null))
    if (stack.length) return onBackButton(() => setStack((s) => s.slice(0, -1)))
    return onBackButton(null)
  }, [slotId, stack.length])

  if (!hasAuth) return <OutsideTelegram bot={BOT_USERNAME} />
  if (blocked) {
    return (
      <div className="center-screen">
        <div style={{ fontSize: 60 }}>⛔</div>
        <h1 className="h1">Hisob bloklangan</h1>
        <div className="sub">Hisobingiz administrator tomonidan bloklangan.</div>
      </div>
    )
  }
  const isAdmin = Boolean(me?.user?.is_admin)

  const top = stack[stack.length - 1]
  let page
  if (top?.type === 'business') page = <BusinessPage key={top.id} id={top.id} openSlot={openSlot} refreshKey={refreshKey} />
  else if (tab === 'feed') page = <FeedPage openSlot={openSlot} refreshKey={refreshKey} />
  else if (tab === 'places') page = <PlacesPage openBusiness={openBusiness} />
  else if (tab === 'mine') page = <MyBookingsPage openSlot={openSlot} openBusiness={openBusiness} refreshKey={refreshKey} onChanged={bump} />
  else if (tab === 'admin' && isAdmin) page = <AdminPage />
  else page = <OwnerPage me={me} reloadMe={reloadMe} refreshKey={refreshKey} />

  return (
    <div className="app">
      {page}
      <TabBar tab={tab} setTab={setTab} showAdmin={isAdmin} />
      <WakingBanner />
      <SlotSheet
        slotId={slotId}
        onClose={() => setSlotId(null)}
        onBooked={bump}
        goMine={() => setTab('mine')}
      />
    </div>
  )
}
