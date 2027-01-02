import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ArrowUp, LoaderCircle } from 'lucide-react'
import { addDays, isoDay } from '../dates'
import { useStore } from '../store'
import { languageHeader } from '../api'
import Language from '../components/Language'
import Logo from '../components/Logo'
import { FormSheet } from '../components/Sheet'
import { TopicCard } from '../components/Topic'

const IN_BROWSER = import.meta.env.VITE_DEMO // the server runs in the tab, so an account would live as long as the tab

/* The main screen as it looks inside, with invented numbers: the same cards, not a picture */
const week = (values) => values.map((value, i) => ({ day: addDays(isoDay(), i - 6), value }))
const CARDS = {
  money: { value: 14230, today: 0, points: week([420, 180, 610, 95, 340, 560, 0]) },
  sleep: { value: 432, average: 415, day: isoDay(), points: week([400, 380, 450, 415, 390, 440, 432]) },
  health: { value: 8, average: 7.1, day: isoDay(), points: week([6, 7, 5, 7, 8, 7, 8]) },
  learning: { value: 215, today: 40, points: week([30, 0, 45, 60, 0, 40, 40]) },
}
const AFTER = { ...CARDS, money: { value: 14480, today: 250, points: week([420, 180, 610, 95, 340, 560, 250]) } }

function Preview() {
  const { t } = useTranslation()
  const [step, setStep] = useState(0) // 0: the numbers, 1: a line is written, 2: it is saved
  useEffect(() => {
    const timers = [setTimeout(setStep, 1100, 1), setTimeout(setStep, 2300, 2)]
    return () => timers.forEach(clearTimeout)
  }, [])
  const cards = step === 2 ? AFTER : CARDS
  return (
    <div role="img" aria-label={t('login.preview')} className="w-full max-w-xl lg:max-w-md lg:mx-auto">
      <div aria-hidden="true" className="space-y-3">
        <div className="card p-3.5">
          <div className="flex items-center rounded-[1.375rem] bg-fill/70 p-1 pl-4">
            <span className={`flex-1 text-lg ${step ? 'fade-in' : 'text-dim'}`} key={step ? 'typed' : 'empty'}>{t(step ? 'chat.example_spent' : 'chat.placeholder')}</span>
            <span className="w-10 h-10 rounded-full bg-topic-solid text-white flex items-center justify-center"><ArrowUp className="w-5 h-5" strokeWidth={2.75} /></span>
          </div>
          <p className={`px-1 pt-2.5 font-medium transition-opacity duration-300 ${step === 2 ? '' : 'opacity-0'}`}>{t('login.preview_answer')}</p>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {Object.entries(cards).map(([topic, card]) => <TopicCard key={topic} still topic={topic} card={card} currency="UAH" change={step === 2 && topic === 'money' ? 250 : undefined} />)}
        </div>
      </div>
    </div>
  )
}

/* The server of the browser demo starts for about ten seconds: what it is doing now. The steps come from browser/worker.js */
function Boot() {
  const { t } = useTranslation()
  const step = useStore((s) => s.boot)
  return (
    <div className="mt-3 max-w-md text-sm text-dim">
      <p role="status" className="font-medium text-ink">{t(`login.boot_${step}`)}</p>
      <div aria-hidden="true" className="h-1.5 my-2 rounded-full bg-fill overflow-hidden">
        <div className="h-full rounded-full bg-topic-mark transition-[width] duration-[4s] ease-out" style={{ width: `${step * 30}%` }} />
      </div>
      <p>{t('login.boot_note')}</p>
    </div>
  )
}

export default function Login() {
  const { t } = useTranslation()
  const setAuth = useStore((s) => s.setAuth)
  const [mode, setMode] = useState(null) // the open form: 'login' or 'register'
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { import('./Today') }, []) // the next page, while this one is being read

  const enter = async (path, body, extra) => {
    setError('')
    setBusy(true)
    try {
      const res = await fetch(`/api/auth/${path}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...languageHeader() }, body: JSON.stringify(body),
      })
      const data = await res.json()
      if (!res.ok) {
        // The page has its own text for each status or, after 422, for the wrong field
        setError(t([`login.error_${data.detail?.[0]?.loc?.at(-1) ?? res.status}`, 'login.error']))
        return false
      }
      setAuth({ name: data.name, ...data, ...extra }) // and App.jsx opens the main screen
      return true
    } catch {
      setError(t(IN_BROWSER ? 'login.error_boot' : 'login.error_connection'))
      return false
    } finally { setBusy(false) }
  }

  const starting = busy && !mode
  const open = (next) => { setError(''); setMode(next) }
  const alert = error && <p role="alert" className="card px-4 py-3 mt-4 text-bad font-medium">{error}</p>

  return (
    <div className="min-h-dvh flex flex-col">
      <header className="flex items-center justify-between w-full max-w-6xl mx-auto h-14 lg:h-20 pl-5 pr-2 sm:px-8"><Logo /><Language /></header>
      <main className="flex-1 grid lg:grid-cols-[1.15fr_1fr] gap-x-16 gap-y-10 items-center w-full max-w-6xl mx-auto px-5 sm:px-8 pt-4 pb-12">
        <div className="max-w-xl">
          <h1 className="text-[clamp(1.625rem,7.7vw,3rem)] leading-[1.12] font-bold">
            {t('login.title').split(/(?<=\.) /).map((sentence) => <span key={sentence} className="block">{sentence} </span>)}
          </h1>
          <p className="mt-4 max-w-lg text-lg text-dim [text-wrap:balance]">{t('login.subtitle')}</p>
          <button type="button" onClick={() => enter('demo', {}, { isDemo: true })} disabled={busy} className="btn-solid mt-7 w-full sm:w-auto min-h-[3.25rem] px-8 text-lg disabled:opacity-100">
            {starting && <LoaderCircle className="w-5 h-5 animate-spin" strokeWidth={2.75} aria-hidden="true" />}
            {t(starting ? 'login.btn_loading' : IN_BROWSER && error ? 'today.again' : 'login.demo')}
          </button>
          {!mode && alert}
          {starting && IN_BROWSER ? <Boot /> : <p className="mt-3 text-sm text-dim [text-wrap:balance]">{t(IN_BROWSER ? 'login.demo_browser' : 'login.demo_note')}</p>}
          {!IN_BROWSER && (
            <p className="flex flex-wrap items-center mt-6 -ml-3">
              <button type="button" onClick={() => open('login')} className="btn-text">{t('login.tab_login')}</button>
              <button type="button" onClick={() => open('register')} className="btn-text">{t('login.tab_register')}</button>
              <Link to="/onboarding" className="btn-text min-h-10">{t('login.guest_link')}</Link>
            </p>
          )}
        </div>
        <Preview />
      </main>
      {mode && (
        <FormSheet key={mode} title={t(`login.tab_${mode}`)} saveText={t(`login.go_${mode}`)} onClose={() => setMode(null)} onSave={(form) => enter(mode, form)}
          fields={[
            mode === 'register' && { name: 'name', label: t('login.name_label'), required: true, autoComplete: 'name' },
            { name: 'email', type: 'email', label: t('login.email_label'), required: true, autoComplete: 'email' },
            { name: 'password', type: 'password', label: t('login.password_label'), required: true, autoComplete: mode === 'login' ? 'current-password' : 'new-password', placeholder: mode === 'register' ? t('login.password_placeholder_register') : '' },
          ].filter(Boolean)}>
          {() => alert}
        </FormSheet>
      )}
    </div>
  )
}
