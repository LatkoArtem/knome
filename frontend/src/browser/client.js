/* The demo on GitHub Pages has no server, so requests to /api and /ws go to worker.js, which runs one in this tab.
   The rest of the app does not know about it. */
import { useStore } from '../store'

const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })
const waiting = new Map()
const sockets = new Map()
let last = 0

worker.onmessage = ({ data: { id, message, error, status, type, content } }) => {
  if (sockets.has(id)) { sockets.get(id).receive(message ? JSON.parse(message) : { type: 'websocket.close', code: 1011 }); return }
  const { resolve, reject } = waiting.get(id) ?? {}
  waiting.delete(id)
  if (error) reject?.(new TypeError(error))
  else resolve?.(new Response(content.byteLength ? content : null, { status, headers: { 'Content-Type': type } }))
}

const ask = (method, path, headers = {}, body) => new Promise((resolve, reject) => {
  waiting.set(++last, { resolve, reject })
  worker.postMessage({ id: last, method, path, headers, body })
})

class Socket {
  constructor(url) {
    this.id = ++last
    this.path = new URL(url).pathname
    sockets.set(this.id, this)
    this.send()
  }

  send(body) { worker.postMessage({ id: this.id, socket: true, path: this.path, body }) }

  close() { this.send(null); sockets.delete(this.id) }

  receive({ type, text, code }) {
    if (type === 'websocket.accept') this.onopen?.()
    if (type === 'websocket.send') this.onmessage?.({ data: text })
    if (type === 'websocket.close') { sockets.delete(this.id); this.onclose?.({ code }) }
  }
}

const { fetch } = window
window.fetch = (url, options = {}) =>
  String(url).startsWith('/api/') ? ask(options.method ?? 'GET', url, options.headers, options.body) : fetch(url, options)
window.WebSocket = Socket

useStore.getState().clearSession() // the records of the last visit went away with its tab
ask('GET', '/api/health').catch(() => {}) // start the server while the first page is being read
