import { initData } from './tg'

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
// Faqat lokal ishlab chiqish uchun: ?dev=111:Ali yoki VITE_DEV_USER
const DEV_USER = new URLSearchParams(location.search).get('dev') || import.meta.env.VITE_DEV_USER || ''

export const hasAuth = Boolean(initData || DEV_USER)

let slowListeners = []
export function onSlow(fn) {
  slowListeners.push(fn)
  return () => { slowListeners = slowListeners.filter((f) => f !== fn) }
}

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (initData) headers.Authorization = `tma ${initData}`
  else if (DEV_USER) headers['X-Dev-User'] = DEV_USER

  // Render bepul serveri uxlab qolgan bo'lsa birinchi so'rov ~30-50 soniya olishi mumkin
  const slowTimer = setTimeout(() => slowListeners.forEach((f) => f(true)), 3500)
  const ctrl = new AbortController()
  const killTimer = setTimeout(() => ctrl.abort(), 75000)
  try {
    const res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      const d = data?.detail
      const message =
        typeof d === 'string' ? d
          : d?.message || (Array.isArray(d) ? 'Maydonlarni to‘g‘ri to‘ldiring' : 'Xatolik yuz berdi')
      throw new ApiError(message, res.status, d?.code)
    }
    return data
  } catch (e) {
    if (e instanceof ApiError) throw e
    if (e.name === 'AbortError') throw new ApiError('Server javob bermadi. Qayta urinib ko‘ring', 0)
    throw new ApiError('Internet yoki server bilan aloqa yo‘q', 0)
  } finally {
    clearTimeout(slowTimer)
    clearTimeout(killTimer)
    slowListeners.forEach((f) => f(false))
  }
}
