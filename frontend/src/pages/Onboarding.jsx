import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUp } from 'lucide-react'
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
            setTimeout(() => { setAuth({ user_id, token, name: data.name }); navigate('/', { replace: true }) }, 1800)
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
      <header className="flex items-center h-14 shrink-0"><Logo className="mr-auto" /><Language /></header>
      <h1 className="mt-2 text-3xl font-bold">{t('onboarding.title')}</h1>
      <p role="status" className="mt-0.5 text-dim">{failed ? t('login.error_connection') : connected || done ? t('onboarding.subtitle') : t('chat.connecting')}</p>

      <div role="log" tabIndex={0} aria-label={t('chat.title')} className="flex-1 min-h-0 overflow-y-auto py-4 space-y-2">
        {[...messages, ...(streaming ? [{ role: 'assistant', content: streaming }] : [])].map((msg, i) => (
          <p key={i} className={`w-fit max-w-[85%] px-4 py-2.5 rounded-[1.25rem] whitespace-pre-wrap break-words ${msg.role === 'user' ? 'ml-auto bg-topic-solid text-white rounded-br-md' : 'bg-card rounded-bl-md'}`}>{msg.content}</p>
        ))}
        {done && <p className="pt-2 text-center text-sm text-dim">{t('onboarding.done')}</p>}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); handleSend() }} className="pb-4">
        <div className="flex items-center gap-1 rounded-full bg-card p-1 pl-4 focus-within:shadow-[0_0_0_2px_var(--topic)]">
          <input ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)} disabled={!connected || done} autoFocus
            aria-label={t('onboarding.answer')} placeholder={t('onboarding.answer')} className="flex-1 min-w-0 focus:outline-none" />
          <button type="submit" aria-label={t('chat.send')} disabled={!connected || !input.trim() || done} className="btn-solid w-10 h-10 px-0"><ArrowUp className="w-5 h-5" strokeWidth={2.75} /></button>
        </div>
      </form>
    </div>
  )
}
