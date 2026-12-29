import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { languageHeader } from '../api'
import Language from '../components/Language'
import Logo from '../components/Logo'
import galaxy from '../images/galaxy.webp'

const IN_BROWSER = import.meta.env.VITE_DEMO // the server runs in the tab, so an account would live as long as the tab

export default function Login() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const setAuth = useStore((s) => s.setAuth)
  const [mode, setMode] = useState(null) // null: only the buttons, 'login' or 'register': the form
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null)

  useEffect(() => { import('./Today') }, []) // the next page, while this one is being read

  const field = (key) => ({
    id: key, value: form[key], required: true, className: 'input',
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  })

  const enter = async (path, body, extra) => {
    setError(''); setBusy(path)
    try {
      const res = await fetch(`/api/auth/${path}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...languageHeader() }, body: JSON.stringify(body),
      })
      const data = await res.json()
      if (!res.ok) {
        // The page has its own text for each status or, after 422, for the wrong field
        setError(t([`login.error_${data.detail?.[0]?.loc?.at(-1) ?? res.status}`, 'login.error']))
        return
      }
      setAuth({ name: data.name, ...data, ...extra })
      navigate('/')
    } catch { setError(t('login.error_connection')) }
    finally { setBusy(null) }
  }

  const submit = (e) => {
    e.preventDefault()
    enter(mode, mode === 'login' ? { email: form.email, password: form.password } : form)
  }

  return (
    <div className="min-h-dvh flex flex-col lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <main className="flex flex-col px-5 sm:px-10 lg:px-16 py-5 order-1">
        <div className="flex items-center justify-between"><Logo /><Language /></div>

        <div className="my-auto py-8 max-w-lg w-full">
          <h1 className="text-3xl sm:text-4xl lg:text-5xl font-bold tracking-tight leading-[1.1]">{t('login.title')}</h1>
          <p className="mt-4 text-base sm:text-lg text-zinc-300">{t('login.subtitle')}</p>

          <button onClick={() => enter('demo', {}, { isDemo: true })} disabled={Boolean(busy)} className="btn-primary !text-base mt-7 w-full sm:w-auto !px-6 !py-3">
            {t(busy === 'demo' ? (IN_BROWSER ? 'login.demo_starting' : 'login.btn_loading') : 'login.demo')}
          </button>
          <p className="mt-3 text-sm text-zinc-400">{t(IN_BROWSER ? 'login.demo_browser' : 'login.demo_note')}</p>
          {error && <p role="alert" className="mt-4 px-3 py-2 rounded-lg bg-red-950 border border-red-500 text-red-200 text-sm">{error}</p>}

          {!IN_BROWSER && (
            <div className="mt-8 pt-6 border-t border-zinc-700">
              {!mode ? (
                <div className="flex flex-wrap gap-2">
                  <button onClick={() => setMode('login')} className="btn-outline">{t('login.tab_login')}</button>
                  <button onClick={() => setMode('register')} className="btn-outline">{t('login.tab_register')}</button>
                  <Link to="/onboarding" className="btn btn-ghost">{t('login.guest_link')}</Link>
                </div>
              ) : (
                <form onSubmit={submit} className="space-y-4 max-w-sm">
                  <h2 className="text-lg font-semibold">{t(`login.tab_${mode}`)}</h2>
                  {mode === 'register' && (
                    <div><label htmlFor="name" className="block text-sm text-zinc-300 mb-1">{t('login.name_label')}</label><input {...field('name')} type="text" autoComplete="name" autoFocus /></div>
                  )}
                  <div><label htmlFor="email" className="block text-sm text-zinc-300 mb-1">{t('login.email_label')}</label><input {...field('email')} type="email" autoComplete="email" autoFocus={mode === 'login'} /></div>
                  <div>
                    <label htmlFor="password" className="block text-sm text-zinc-300 mb-1">{t('login.password_label')}</label>
                    <input {...field('password')} type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                      placeholder={mode === 'register' ? t('login.password_placeholder_register') : ''} />
                  </div>
                  <div className="flex gap-2">
                    <button type="submit" disabled={Boolean(busy)} className="btn-primary">{t(busy === mode ? 'login.btn_loading' : `login.btn_${mode}`)}</button>
                    <button type="button" onClick={() => { setMode(null); setError('') }} className="btn-ghost">{t('settings.cancel')}</button>
                  </div>
                </form>
              )}
            </div>
          )}
        </div>
      </main>

      {/* What the app does, in one picture: a sentence and the number that it changes */}
      <div aria-hidden="true" className="order-2 relative flex items-center justify-center px-5 py-10 lg:py-0 bg-cover bg-center lg:border-l border-zinc-700"
        style={{ backgroundImage: `linear-gradient(rgba(0,0,0,.35), rgba(0,0,0,.35)), url(${galaxy})` }}>
        <div className="w-full max-w-sm space-y-3">
          <p className="ml-auto w-fit px-4 py-2.5 rounded-2xl rounded-br-md bg-blue-600 text-white">{t('chat.example_spent')}</p>
          <div className="card p-4">
            <p className="text-sm font-semibold text-zinc-300">{t('today.money')}</p>
            <p className="mt-1 text-3xl font-bold tabular-nums">{t('login.example_sum')} <span className="text-base text-violet-400">+250</span></p>
            <p className="mt-3 flex justify-between text-sm"><span className="text-zinc-300">{t('categories.їжа')}</span><span className="tabular-nums">{t('login.example_food')}</span></p>
            <div className="mt-1 h-1.5 rounded-full bg-zinc-700"><div className="h-full w-[62%] rounded-full bg-blue-500" /></div>
          </div>
        </div>
      </div>
    </div>
  )
}
