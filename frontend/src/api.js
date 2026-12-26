/* Every call to the backend goes through here.
   The access token lives 15 minutes and stays in memory. The refresh token is an httpOnly cookie,
   so scripts on the page cannot read it. */
import { useStore } from './store/index.js'

let refreshing = null

const endSession = () => useStore.getState().clearSession()

/* A new access token, or null when the session is over. Calls made at the same time share one request. */
export function refreshToken() {
  refreshing ??= (async () => {
    const res = await fetch('/api/auth/refresh', { method: 'POST' })
    if (!res.ok && res.status !== 401) throw new Error(`Refresh failed: ${res.status}`)
    const session = res.ok ? await res.json() : null
    // Another account may have signed in from a second tab: this tab must not continue with its cookie
    if (session?.user_id !== useStore.getState().userId) {
      endSession()
      return null
    }
    useStore.setState({ token: session.token })
    return session.token
  })().finally(() => { refreshing = null })
  return refreshing
}

/* Like fetch, for paths under /api. */
export async function api(path, options = {}) {
  const send = (token) =>
    fetch(`/api${path}`, { ...options, headers: { ...options.headers, Authorization: `Bearer ${token}` } })

  const token = useStore.getState().token ?? await refreshToken()
  if (!token) return new Response(null, { status: 401 })
  const res = await send(token)
  if (res.status !== 401) return res
  const fresh = await refreshToken()
  return fresh ? send(fresh) : res
}

export async function logout() {
  await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
  endSession()
}

export function openChatSocket(userId) {
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return new WebSocket(`${scheme}://${window.location.host}/ws/chat/${userId}`)
}
