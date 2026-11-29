const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export function getToken() {
  return localStorage.getItem('shipops_token')
}

export function setToken(token) {
  if (token) localStorage.setItem('shipops_token', token)
  else localStorage.removeItem('shipops_token')
}

export function getUser() {
  try {
    return JSON.parse(localStorage.getItem('shipops_user') || 'null')
  } catch {
    return null
  }
}

export function setUser(user) {
  if (user) localStorage.setItem('shipops_user', JSON.stringify(user))
  else localStorage.removeItem('shipops_user')
}

export async function api(path, { method = 'GET', body, auth = true } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth) {
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 204) return null
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`)
  return data
}

export async function login(email, password) {
  const data = await api('/api/auth/login', { method: 'POST', body: { email, password }, auth: false })
  setToken(data.access_token)
  setUser(data.user)
  return data.user
}

export function logout() {
  setToken(null)
  setUser(null)
}

export { API_URL }
