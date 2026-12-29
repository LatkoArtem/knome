import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { useStore } from '../store'

const LEVELS = { low: 'bg-emerald-500', medium: 'bg-amber-500', high: 'bg-red-500' }
const PAGE = { learning: 'nav.learning', finance: 'nav.finance', health: 'nav.health' }

export default function Dashboard() {
  const { t, i18n } = useTranslation()
  const userId = useStore((s) => s.userId)
  const [burnout, setBurnout] = useState(null)
  const [insights, setInsights] = useState(null)
  const [report, setReport] = useState(null)
  const [writing, setWriting] = useState(false)

  useEffect(() => {
    const get = (path, use) => api(path).then((r) => (r.ok ? r.json() : null)).then(use).catch(() => use(null))
    setReport(null)
    get(`/ml/burnout/${userId}`, setBurnout)
    get(`/insights/${userId}`, (d) => setInsights(d?.insights ?? []))
  }, [userId, i18n.language])

  const write = async () => {
    setWriting(true)
    const res = await api(`/report/weekly/${userId}`, { method: 'POST' }).catch(() => null)
    setReport(res?.ok ? (await res.json()).report : t('error.no_answer'))
    setWriting(false)
  }

  return (
    <div className="page">
      <h1 className="page-title">{t('nav.dashboard')}</h1>
      <p className="mt-1 mb-6 text-sm text-zinc-400">{t('more.dashboard')}</p>

      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <section className="card p-5">
          <h2 className="section-label">{t('dashboard.burnout_title')}</h2>
          {burnout ? (
            <>
              <p className="mt-2 stat-value-sm">{t(`dashboard.burnout_${burnout.level}`)}<span className="ml-2 text-sm font-normal text-zinc-400">{burnout.score}/100</span></p>
              <div className="mt-3 h-2 rounded-full bg-zinc-700 overflow-hidden"><div className={`h-full rounded-full ${LEVELS[burnout.level]}`} style={{ width: `${burnout.score}%` }} /></div>
              {burnout.recommendations?.[0] && <p className="mt-3 text-sm text-zinc-300">{burnout.recommendations[0]}</p>}
            </>
          ) : <p className="mt-2 text-sm text-zinc-400">{t('dashboard.burnout_no_data')}</p>}
        </section>

        <section className="card p-5">
          <div className="flex items-center justify-between gap-4">
            <h2 className="section-label">{t('dashboard.report_title')}</h2>
            <button onClick={write} disabled={writing} className="btn-outline">{t(writing ? 'dashboard.report_generating' : report ? 'dashboard.report_refresh' : 'dashboard.report_generate')}</button>
          </div>
          <p role="status" className={`mt-2 text-sm whitespace-pre-wrap ${report ? 'text-zinc-200' : 'text-zinc-400'}`}>{report ?? t('dashboard.report_hint')}</p>
        </section>

        <section className="card p-5 lg:col-span-2">
          <h2 className="section-label">{t('dashboard.insights_title')}</h2>
          {insights === null ? <p className="mt-2 text-sm text-zinc-400">{t('dashboard.insights_loading')}</p>
            : insights.length === 0 ? <p className="mt-2 text-sm text-zinc-400">{t('dashboard.insights_empty_title')} {t('dashboard.insights_empty_sub')}</p>
              : (
                <ul className="mt-1 divide-y divide-zinc-700">
                  {insights.map((insight, i) => (
                    <li key={i} className="py-3 flex flex-col sm:flex-row sm:items-start gap-x-4 gap-y-1">
                      <span className="flex-1 text-zinc-100">{insight.text}</span>
                      <span className="text-sm text-zinc-400">{(insight.domains ?? []).map((d) => t(PAGE[d] ?? d)).join(', ')}</span>
                    </li>
                  ))}
                </ul>
              )}
        </section>
      </div>
    </div>
  )
}
