// Telegram WebApp yordamchilari (brauzerda ham xatosiz ishlaydi)
export const WebApp = window.Telegram?.WebApp
export const initData = WebApp?.initData || ''
export const inTelegram = Boolean(initData)
export const startParam = WebApp?.initDataUnsafe?.start_param || ''
export const BOT_USERNAME = import.meta.env.VITE_BOT_USERNAME || 'bron1ar_bot'

export function setupTelegram() {
  if (!WebApp) return
  try {
    WebApp.ready()
    WebApp.expand()
    WebApp.disableVerticalSwipes?.()
    if (WebApp.isVersionAtLeast?.('6.1')) {
      WebApp.setHeaderColor('secondary_bg_color')
      WebApp.setBackgroundColor('secondary_bg_color')
    }
  } catch (e) {
    /* eski Telegram versiyalari */
  }
}

export function haptic(type = 'light') {
  try {
    const h = WebApp?.HapticFeedback
    if (!h) return
    if (type === 'success' || type === 'error' || type === 'warning') h.notificationOccurred(type)
    else if (type === 'select') h.selectionChanged()
    else h.impactOccurred(type)
  } catch (e) { /* */ }
}

export function confirmDialog(message) {
  return new Promise((resolve) => {
    if (WebApp?.showConfirm && WebApp.isVersionAtLeast?.('6.2')) {
      WebApp.showConfirm(message, (ok) => resolve(ok))
    } else {
      resolve(window.confirm(message))
    }
  })
}

export function requestWriteAccess() {
  return new Promise((resolve) => {
    if (WebApp?.requestWriteAccess && WebApp.isVersionAtLeast?.('6.9')) {
      WebApp.requestWriteAccess((ok) => resolve(ok))
    } else resolve(false)
  })
}

export function requestContact() {
  return new Promise((resolve) => {
    if (WebApp?.requestContact && WebApp.isVersionAtLeast?.('6.9')) {
      WebApp.requestContact((ok) => resolve(ok))
    } else resolve(false)
  })
}

export function openLink(url) {
  if (url.startsWith('https://t.me/') && WebApp?.openTelegramLink) WebApp.openTelegramLink(url)
  else if (WebApp?.openLink) WebApp.openLink(url)
  else window.open(url, '_blank')
}

export function onBackButton(handler) {
  const bb = WebApp?.BackButton
  if (!bb) return () => {}
  if (handler) {
    bb.show()
    bb.onClick(handler)
    return () => {
      bb.offClick(handler)
    }
  }
  bb.hide()
  return () => {}
}
