import { Fragment, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { SendHorizontal } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { useChat } from '../hooks/useChat'
import { shortDate } from '../format'
import { isoDay } from '../dates'

const MARKDOWN = {
  p: ({ children }) => <p className="mb-2 last:mb-0 whitespace-pre-line">{children}</p>,
  ul: ({ children }) => <ul className="mb-2 last:mb-0 pl-4 space-y-0.5 list-disc marker:text-zinc-500">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2 last:mb-0 pl-4 space-y-0.5 list-decimal marker:text-zinc-500">{children}</ol>,
  a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer" className="text-blue-400 underline underline-offset-2">{children}</a>,
}

function Bubble({ mine, note, time, children }) {
  return (
    <div className={`flex flex-col animate-fade-in ${mine ? 'items-end' : 'items-start'}`}>
      {note && <span className="mb-1 text-xs text-zinc-400">{note}</span>}
      <div className={`max-w-[88%] sm:max-w-[80%] px-4 py-2.5 rounded-2xl leading-relaxed break-words ${
        mine ? 'bg-blue-600 text-white rounded-br-md whitespace-pre-wrap' : 'bg-zinc-900 border border-zinc-700 text-zinc-100 rounded-bl-md'
      }`}>
        {children}
      </div>
      {time && <span className="mt-1 text-xs text-zinc-500 tabular-nums">{new Date(time).toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit' })}</span>}
    </div>
  )
}

export default function Chat() {
  const { t } = useTranslation()
  const { messages, streamingContent, isLoading, isConnected, isDemo } = useStore()
  const { send } = useChat()
  const [input, setInput] = useState('')
  const [model, setModel] = useState() // undefined: not known yet, null: no language model
  const list = useRef(null)
  const field = useRef(null)

  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }) }, [messages, streamingContent, isLoading])
  useEffect(() => {
    fetch('/api/health').then((r) => r.json()).then((d) => setModel(d.model)).catch(() => {})
  }, [])

  const submit = (text = input) => {
    if (!text.trim() || !isConnected || isLoading) return
    send(text.trim())
    setInput('')
    if (field.current) field.current.style.height = 'auto'
  }

  const today = isoDay()
  const day = (ts) => isoDay(new Date(ts))
  const written = messages.filter((m) => m.role === 'user').length
  const examples = ['spent', 'slept', 'studied', 'task']

  return (
    <section aria-label={t('chat.title')} className="flex flex-col min-h-0 flex-1">
      <header className="hidden lg:flex items-baseline gap-3 shrink-0 px-6 pt-5 pb-3">
        <h1 className="text-xl font-bold tracking-tight">{t('nav.today')}</h1>
        <span className="text-zinc-400">{shortDate(today, { weekday: 'long', day: 'numeric', month: 'long' })}</span>
      </header>

      <div ref={list} role="log" aria-label={t('chat.title')} tabIndex={0} className="flex-1 min-h-0 overflow-y-auto px-4 lg:px-6">
        <div className="max-w-3xl mx-auto py-4 space-y-4 min-h-full flex flex-col justify-end">
          {!messages.length && !streamingContent && (
            <div className="my-auto text-center">
              <h2 className="text-2xl font-bold tracking-tight">{t('chat.empty_title')}</h2>
              <p className="mt-2 max-w-md mx-auto text-zinc-400">{t('chat.empty_sub')}</p>
            </div>
          )}
          {messages.map((message, i) => (
            <Fragment key={i}>
              {message.ts && (i ? day(messages[i - 1].ts) !== day(message.ts) : day(message.ts) !== today) && (
                <p className="text-center text-xs text-zinc-400">{day(message.ts) === today ? t('nav.today') : shortDate(day(message.ts))}</p>
              )}
              <Bubble mine={message.role === 'user'} time={message.ts}
                note={message.trigger_type && t([`chat.trigger_${message.trigger_type}`, 'chat.trigger_other'])}>
                {message.role === 'user' ? message.content : <ReactMarkdown components={MARKDOWN}>{message.content}</ReactMarkdown>}
              </Bubble>
            </Fragment>
          ))}
          {streamingContent && <Bubble><span className="whitespace-pre-wrap">{streamingContent}</span></Bubble>}
          {isLoading && !streamingContent && (
            <div role="status" aria-label={t('chat.writing')} className="self-start flex gap-1.5 px-4 py-4 rounded-2xl rounded-bl-md bg-zinc-900 border border-zinc-700">
              {[0, 150, 300].map((d) => <span key={d} className="w-1.5 h-1.5 rounded-full bg-zinc-400 animate-bounce3" style={{ animationDelay: `${d}ms` }} />)}
            </div>
          )}
        </div>
      </div>

      <div className="shrink-0 px-4 lg:px-6 pb-3 pt-2">
        <div className="max-w-3xl mx-auto">
          {written < 3 && (
            <div className="flex gap-2 pb-2 overflow-x-auto lg:flex-wrap" role="group" aria-label={t('chat.examples')}>
              {examples.map((key) => (
                <button key={key} onClick={() => submit(t(`chat.example_${key}`))} disabled={!isConnected || isLoading}
                  className="btn-outline whitespace-nowrap shrink-0 !px-3">{t(`chat.example_${key}`)}</button>
              ))}
            </div>
          )}
          <form onSubmit={(e) => { e.preventDefault(); submit() }}
            className="flex items-end gap-2 rounded-xl border border-zinc-500 bg-zinc-900 p-1.5 focus-within:border-blue-400">
            <textarea ref={field} rows={1} value={input} aria-label={t('chat.placeholder')} placeholder={t('chat.placeholder')}
              className="flex-1 min-w-0 bg-transparent px-2.5 py-2 leading-6 max-h-32 resize-none text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
              onChange={(e) => {
                setInput(e.target.value)
                e.target.style.height = 'auto'
                e.target.style.height = `${Math.min(e.target.scrollHeight, 128)}px`
              }}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }} />
            <button type="submit" aria-label={t('chat.send')} disabled={!input.trim() || isLoading || !isConnected} className="btn-primary !px-3">
              <SendHorizontal className="w-5 h-5" />
            </button>
          </form>
          <p className="mt-1.5 text-xs text-zinc-500">
            {!isConnected ? t('chat.connecting') : model ? t('chat.mode_model', { model }) : model === null && t('chat.mode_rules')}
            {isDemo && <> {t('chat.demo')} <Link to="/settings" className="text-blue-400 underline underline-offset-2">{t('chat.demo_leave')}</Link></>}
          </p>
        </div>
      </div>
    </section>
  )
}
