import { Fragment, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { ArrowUp, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { useChat } from '../hooks/useChat'
import { clock, dayName, unbroken } from '../format'
import { isoDay } from '../dates'
import { useSignOut } from '../hooks/useSignOut'
import Sheet from './Sheet'
import Toast from './Toast'

const MARKDOWN = {
  p: ({ children }) => <p className="mb-2 last:mb-0 whitespace-pre-line">{children}</p>,
  ul: ({ children }) => <ul className="mb-2 last:mb-0 pl-5 space-y-0.5 list-disc marker:text-dim">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2 last:mb-0 pl-5 space-y-0.5 list-decimal marker:text-dim">{children}</ol>,
  a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer" className="text-topic underline underline-offset-2">{children}</a>,
}
const Answer = ({ children }) => <ReactMarkdown components={MARKDOWN}>{unbroken(children)}</ReactMarkdown>
const EXAMPLES = ['spent', 'slept', 'studied', 'task']

const Dots = ({ label }) => (
  <span role="status" aria-label={label} className="inline-flex gap-1.5 py-2">
    {[0, 150, 300].map((delay) => <span key={delay} className="dot w-2 h-2 rounded-full bg-dim" style={{ animationDelay: `${delay}ms` }} />)}
  </span>
)

/* Everything that was written, by days */
function Conversation({ onClose }) {
  const { t } = useTranslation()
  const { messages, isDemo } = useStore()
  const [model, setModel] = useState() // undefined: not known yet, null: no language model
  const end = useRef(null)
  useEffect(() => { fetch('/api/health').then((r) => r.json()).then((d) => setModel(d.model)).catch(() => {}) }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages])
  const day = (message) => isoDay(new Date(message.ts))

  return (
    <Sheet wide title={t('chat.title')} onClose={onClose}>
      <div role="log" aria-label={t('chat.title')} className="space-y-2 pb-2">
        {messages.map((message, i) => {
          const mine = message.role === 'user'
          return (
            <Fragment key={i}>
              {message.ts && (!i || day(messages[i - 1]) !== day(message)) && <p className="pt-2 text-center text-xs font-medium text-dim">{dayName(day(message))}</p>}
              <div className={`flex flex-col ${mine ? 'items-end' : 'items-start'}`}>
                {message.trigger_type && <span className="mb-1 px-3 text-xs text-dim">{t([`chat.trigger_${message.trigger_type}`, 'chat.trigger_other'])}</span>}
                <div className={`max-w-[85%] px-3.5 py-2 rounded-[1.25rem] break-words ${mine ? 'bg-topic-solid text-white rounded-br-md whitespace-pre-wrap' : 'bg-card rounded-bl-md'}`}>
                  {mine ? message.content : <Answer>{message.content}</Answer>}
                </div>
                {message.ts && <span className="mt-0.5 px-3 text-xs text-dim tabular-nums">{clock(new Date(message.ts).toISOString())}</span>}
              </div>
            </Fragment>
          )
        })}
      </div>
      <p ref={end} className="pt-2 pb-1 text-center text-xs text-dim">
        {model ? t('chat.mode_model', { model }) : model === null && t('chat.mode_rules')}{isDemo && ` ${t('chat.demo')}`}
      </p>
    </Sheet>
  )
}

/* The field "What happened?" with examples and the last answer. On a phone it stands at the bottom, above the menu */
export default function Composer({ docked }) {
  const { t } = useTranslation()
  const { messages, streamingContent, isLoading, isConnected } = useStore()
  const { send } = useChat()
  const [input, setInput] = useState('')
  const [open, setOpen] = useState(false)
  const field = useRef(null)

  const submit = (text = input) => {
    if (!text.trim() || !isConnected || isLoading) return
    send(text.trim())
    setInput('')
    if (field.current) field.current.style.height = 'auto'
  }

  const last = messages.findLastIndex((m) => m.role === 'user')
  const said = messages[last]
  const answer = streamingContent || (messages.length - 1 > last ? messages.at(-1).content : '')
  const fresh = said && isoDay(new Date(said.ts)) === isoDay()

  const examples = messages.filter((m) => m.role === 'user').length < 3 && (
    <div role="group" aria-label={t('chat.examples')} className={docked ? 'flex gap-2 overflow-x-auto px-4 pb-2 [scrollbar-width:none]' : 'flex flex-wrap gap-2 px-4 pb-4'}>
      {EXAMPLES.map((key) => (
        <button key={key} type="button" onClick={() => submit(t(`chat.example_${key}`))} disabled={!isConnected || isLoading}
          className={`btn font-medium text-topic whitespace-nowrap ${docked ? 'bg-card' : 'bg-topic-soft hover:bg-fill'}`}>{t(`chat.example_${key}`)}</button>
      ))}
    </div>
  )
  const exchange = (fresh || isLoading || streamingContent) && (
    <div key={last} className={`grid grow ${docked ? 'px-4 pb-2' : 'px-4 pb-4'}`}>
      <div className="min-h-0 overflow-hidden">
        <div className={`flex items-end gap-3 rounded-2xl px-4 py-2.5 ${docked ? 'bg-card' : 'bg-fill/70'}`}>
          <div role="log" aria-label={t('chat.title')} tabIndex={0} className="flex-1 min-w-0 max-h-44 overflow-y-auto">{/* a long answer ends in the middle of a line: there is more below */}
            {said && <p className="text-sm text-dim break-words line-clamp-2">{said.content}</p>}
            {answer ? <div className="font-medium break-words"><Answer>{answer}</Answer></div> : <Dots label={t('chat.writing')} />}
          </div>
          <button type="button" onClick={() => setOpen(true)} className="btn-text -mr-2 pl-3 pr-1.5 -my-1 gap-0.5">{t('chat.all')}<ChevronRight className="w-4 h-4" aria-hidden="true" /></button>
        </div>
      </div>
    </div>
  )

  return (
    <section aria-label={t('chat.title')} className={docked ? 'relative shrink-0 pt-2 pb-2.5 bg-page shadow-[0_-.5px_0_var(--line)]' : 'card'}>
      {docked && <Toast place="absolute inset-x-4 bottom-[calc(100%+.5rem)]" />}
      {docked && exchange}
      {docked && examples}
      <form onSubmit={(e) => { e.preventDefault(); submit() }} className={docked ? 'px-4' : 'p-4'}>
        <div className={`flex items-end gap-1 rounded-[1.375rem] p-1 pl-4 transition-shadow duration-150 focus-within:shadow-[0_0_0_2px_var(--topic)] ${docked ? 'bg-card' : 'bg-fill/70'}`}>
          <textarea ref={field} rows={1} maxLength={4000} value={input} aria-label={t('chat.placeholder')} placeholder={t(isConnected ? 'chat.placeholder' : 'chat.connecting')}
            className={`flex-1 min-w-0 py-2 max-h-32 resize-none focus:outline-none ${docked ? '' : 'text-lg'}`}
            onChange={(e) => {
              setInput(e.target.value)
              e.target.style.height = 'auto'
              e.target.style.height = `${Math.min(e.target.scrollHeight, 128)}px`
            }}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }} />
          <button type="submit" aria-label={t('chat.send')} disabled={!input.trim() || isLoading || !isConnected} className="btn-solid w-10 h-10 px-0"><ArrowUp className="w-5 h-5" strokeWidth={2.75} /></button>
        </div>
      </form>
      {!docked && examples}
      {!docked && exchange}
      {open && <Conversation onClose={() => setOpen(false)} />}
    </section>
  )
}

/* What the reader of a demo must know. On GitHub Pages the records live as long as the page */
export function DemoNote() {
  const { t } = useTranslation()
  const signOut = useSignOut()
  if (!useStore((s) => s.isDemo)) return null
  return (
    <div className="px-1 text-sm text-dim">
      <p>{t('chat.demo')} {import.meta.env.VITE_DEMO && t('chat.demo_reload')}</p>
      <button type="button" onClick={signOut} className="text-topic underline underline-offset-2">{t('chat.demo_leave')}</button>
    </div>
  )
}
