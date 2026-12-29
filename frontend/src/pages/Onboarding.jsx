import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { SendHorizontal } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { languageHeader, openChatSocket } from '../api'
import Language from '../components/Language'
import Logo from '../components/Logo'

export default function Onboarding() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const setAuth = useStore((s) => s.setAuth)

  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [connected, setConnected] = useState(false)
  const [failed, setFailed] = useState(false)
  const [done, setDone] = useState(false)
  const [streaming, setStreaming] = useState('')

  const ws = useRef(null)
  const guest = useRef(null)
  const bottomRef = useRef(null)
  const streamingRef = useRef('')
  const inputRef = useRef(null)

  useEffect(() => {
    let stopped = false
    // The ref keeps StrictMode, which runs effects twice, from opening two guest sessions
    guest.current ??= fetch('/api/auth/guest', { method: 'POST', headers: languageHeader() }).then(res => {
      if (!res.ok) throw new Error(`Guest session failed: ${res.status}`)
      return res.json()
    })
    guest.current.then(({ user_id, token }) => {
      if (stopped) return
      const socket = ws.current = openChatSocket(user_id)
      socket.onopen = () => socket.send(JSON.stringify({ auth: token, lang: useStore.getState().language }))
      socket.onclose = () => { if (!stopped) setConnected(false) }
      socket.onmessage = (e) => {
        const data = JSON.parse(e.data)
        if (data.ready) {
          setConnected(true)
        } else if (data.token !== undefined) {
          streamingRef.current += data.token
          setStreaming(streamingRef.current)
        } else if (data.done) {
          const content = streamingRef.current
          streamingRef.current = ''; setStreaming('')
          if (content) setMessages(prev => [...prev, { role: 'assistant', content }])
          if (data.onboarding_complete) {
            setDone(true)
            setTimeout(() => { setAuth({ user_id, token, name: data.name }); navigate('/') }, 1800)
          }
        }
      }
    }).catch(() => { if (!stopped) setFailed(true) })
    return () => { stopped = true; ws.current?.close() }
  }, [navigate, setAuth])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streaming])

  const handleSend = () => {
    if (!input.trim() || !connected || done) return
    const text = input.trim()
    setMessages(prev => [...prev, { role: 'user', content: text }])
    ws.current?.send(JSON.stringify({ text, lang: useStore.getState().language }))
    setInput('')
    inputRef.current?.focus()
  }

  return (
    <div className="h-dvh flex flex-col max-w-2xl mx-auto px-4">
      <header className="flex items-center gap-3 h-16 shrink-0"><Logo className="mr-auto" /><Language /></header>
      <h1 className="text-xl font-bold tracking-tight">{t('onboarding.title')}</h1>
      <p role="status" className="text-sm text-zinc-400">{failed ? t('login.error_connection') : connected || done ? t('onboarding.subtitle') : t('chat.connecting')}</p>

      <div role="log" className="flex-1 min-h-0 overflow-y-auto py-4 space-y-3">
        {[...messages, ...(streaming ? [{ role: 'assistant', content: streaming }] : [])].map((msg, i) => (
          <p key={i} className={`w-fit max-w-[85%] px-4 py-2.5 rounded-2xl whitespace-pre-wrap ${
            msg.role === 'user' ? 'ml-auto bg-blue-600 text-white rounded-br-md' : 'bg-zinc-900 border border-zinc-700 rounded-bl-md'}`}>{msg.content}</p>
        ))}
        {done && <p className="text-center text-sm text-zinc-400">{t('onboarding.done')}</p>}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); handleSend() }} className="flex gap-2 pb-4">
        <input ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)} disabled={!connected || done} autoFocus
          aria-label={t('onboarding.answer')} placeholder={t('onboarding.answer')} className="input" />
        <button type="submit" aria-label={t('chat.send')} disabled={!connected || !input.trim() || done} className="btn-primary"><SendHorizontal className="w-5 h-5" /></button>
      </form>
    </div>
  )
}
