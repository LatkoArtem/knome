import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from '../store'
import { api } from '../api'
import { catName } from '../i18n'
import { money, number, shortDate } from '../format'
import { change, useAnswer } from '../records'
import { forecastPoints, groups } from '../stats'
import Chart from '../components/Chart'
import RecordForm, { CATEGORIES } from '../components/RecordForm'
import { FormSheet } from '../components/Sheet'
import TopicPage from '../components/Topic'
import { AddButton, Bar, Bin, Editable, Figure, Row, Rows, Section } from '../components/ui'

/* Where the money of the period went, and other currencies apart from the total */
function Categories({ data, view }) {
  const { t } = useTranslation()
  const { rows, value, first, last } = view.now
  const found = groups(rows, 'category')
  const other = {}
  for (const r of data.records.Transaction ?? []) {
    const day = r.date.slice(0, 10)
    if (r.currency !== data.currency && day >= first && day <= last) other[r.currency] = (other[r.currency] ?? 0) + r.amount
  }
  const others = Object.entries(other).map(([code, sum]) => `${number(sum)} ${code}`).join(', ')
  if (!found.length && !others) return null
  return (
    <Section title={t('finance.by_category')} note={others && t('finance.other_currencies', { sums: others })}>
      {found.length > 0 && (
        <ul className="card px-4 py-1.5">
          {found.map(({ name, value: sum }) => (
            <li key={name} className="py-2.5">
              <p className="flex gap-3 mb-1.5"><span className="flex-1 min-w-0">{catName(t, name).replace(/^./, (c) => c.toUpperCase())}</span>
                <span className="tabular-nums font-semibold">{number(sum)}</span><span className="w-10 text-right tabular-nums text-dim">{number((sum / value) * 100)}%</span></p>
              <Bar part={sum / value} label={`${catName(t, name)}: ${number((sum / value) * 100)}%`} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

/* Monthly limits of the categories */
function Limits() {
  const { t } = useTranslation()
  const limits = useAnswer('/finance/budgets/{u}')
  const [form, setForm] = useState(false)
  if (!limits) return null
  const free = CATEGORIES.filter((c) => !limits.some((l) => l.category === c))
  return (
    <>
      <Editable title={t('finance.budget_title')}>
        <Rows>
          {!limits.length && <li className="px-4 py-3.5 text-dim">{t('finance.budget_empty')}</li>}
          {limits.map(({ id, category, spent, limit_amount: limit, currency }) => {
            const name = catName(t, category).replace(/^./, (c) => c.toUpperCase())
            const over = spent > limit
            return (
              <li key={id} className="px-4 py-2.5">
                <div className="flex items-center gap-3 mb-1.5"><span className="flex-1 min-w-0">{name}</span><Bin id={id} name={t('finance.limit_of', { name })} /><span className="tabular-nums"><b className={`font-semibold ${over ? 'text-bad' : ''}`}>{number(spent)}</b> <span className="text-sm text-dim">/ {number(limit)}</span></span></div>
                <Bar part={spent / limit} over={over} label={`${name}: ${number(spent)} / ${number(limit)} ${currency ?? ''}`} />
                <p className={`mt-1 text-xs ${over ? 'text-bad font-semibold' : 'text-dim'}`}>{t(over ? 'finance.limit_over' : 'finance.limit_left', { sum: number(Math.abs(limit - spent)) })}</p>
              </li>
            )
          })}
          {free.length > 0 && <li><button type="button" onClick={() => setForm(true)} className="row font-semibold text-topic">{t('finance.budget_add')}</button></li>}
        </Rows>
      </Editable>
      {form && (
        <FormSheet topic="money" title={t('finance.limit_new')} onClose={() => setForm(false)} onSave={(v) => change('POST', '/finance/budget/{u}', v)} fields={[
          { name: 'limit_amount', label: t('finance.limit_month'), type: 'number', min: 1, required: true, placeholder: '3000' },
          { name: 'category', label: t('action.category'), options: free.map((c) => [c, catName(t, c)]) },
        ]} />
      )}
    </>
  )
}

/* The next 30 days of spending, and how wrong the same method was on the months that have passed */
function Forecast() {
  const { t } = useTranslation()
  const data = useAnswer('/ml/forecast/{u}')
  const [picked, setPicked] = useState(null)
  if (!data) return null
  const points = forecastPoints(data.by_day)
  const chosen = points[picked]
  const mix = 'color-mix(in srgb, var(--mark) 38%, var(--card))'
  return (
    <Section title={t('forecast.title')}>
      <div className="card p-4">
        {!data.enough ? <p className="text-dim">{t('forecast.wait', { count: data.min_days, days: data.days_of_history })}</p> : (
          <>
            <p className="text-sm font-medium text-dim">{chosen ? shortDate(chosen.day) : t('forecast.about')}</p>
            <Figure parts={[[number(chosen ? chosen.value : data.total), data.currency]]} size="text-3xl" />
            <div className="mt-2">
              <Chart points={points} height={150} label={t('forecast.title')} picked={picked} onPick={setPicked} short={money} axis={money}
                say={(i) => `${shortDate(points[i].day)}: ${number(points[i].value)} ${data.currency}`} tick={(i) => i % 10 === 0 && shortDate(points[i].day)} />
            </div>
            {data.regular.length > 0 && (
              <>
                <p className="flex flex-wrap gap-x-5 mt-2 text-sm text-dim">
                  {[['forecast.everyday', mix], ['forecast.regular', 'var(--mark)']].map(([key, color]) => (
                    <span key={key} className="inline-flex items-center gap-2"><span className="w-2.5 h-2.5 rounded-[3px]" style={{ background: color }} />{t(key)}</span>
                  ))}
                </p>
                <ul className="mt-3 space-y-1.5 text-sm">
                  {data.regular.map((r) => (
                    <li key={r.description + r.date} className="flex gap-3"><span className="flex-1 min-w-0">{r.description}</span><span className="text-dim">{shortDate(r.date)}</span><span className="w-14 text-right font-semibold tabular-nums">{number(r.amount)}</span></li>
                  ))}
                </ul>
              </>
            )}
            <p className="mt-3 text-sm text-dim">
              {data.checks > 0 ? t('forecast.checked', { error: number(data.error_pct, 1), simple: number(data.simple_error_pct, 1) }) : t('forecast.unchecked')}
            </p>
          </>
        )}
      </div>
    </Section>
  )
}

/* The import from the bank. It has its own errors, so it does not go through change() */
function Monobank() {
  const { t } = useTranslation()
  const userId = useStore((s) => s.userId)
  const status = useAnswer('/monobank/status/{u}')
  const [form, setForm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const ask = async (path, body, failed, done) => {
    setBusy(true)
    setMessage('')
    const res = await api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(() => null)
    const answer = await res?.json().catch(() => null)
    setMessage(res?.ok ? done(answer) : t(res ? [`finance.monobank_err_${res.status}`, failed] : 'finance.monobank_err_connection'))
    if (res?.ok) useStore.setState((s) => ({ answers: s.answers + 1 }))
    setBusy(false)
    return Boolean(res?.ok)
  }

  if (!status) return null
  return (
    <Section title={t('finance.monobank_title')}>
      <div className="card rows overflow-hidden">
        {status.connected ? (
          <>
            <Row title={t('finance.monobank_connected')} />
            <button type="button" disabled={busy} className="row font-semibold text-topic"
              onClick={() => ask(`/monobank/sync/${userId}`, undefined, 'finance.monobank_err_sync', (d) => t('finance.monobank_msg_synced', { count: d.imported }))}>
              {t(busy ? 'finance.monobank_btn_syncing' : 'finance.monobank_btn_sync')}
            </button>
            <button type="button" className="row text-bad" onClick={async () => { if (await change('DELETE', '/monobank/disconnect/{u}')) setMessage(t('finance.monobank_disconnected')) }}>{t('finance.monobank_btn_disconnect')}</button>
          </>
        ) : <button type="button" onClick={() => setForm(true)} className="row font-semibold text-topic">{t('finance.monobank_connect_btn')}</button>}
      </div>
      {message && <p role="status" className="mt-2 px-4 text-sm text-dim">{message}</p>}
      {form && (
        <FormSheet topic="money" title={t('finance.monobank_title')} saveText={t('finance.monobank_btn_connect')} note={message || t('finance.monobank_token_hint')} onClose={() => setForm(false)}
          onSave={({ token }) => ask(`/monobank/setup/${userId}`, { token }, 'finance.monobank_err', (d) => t('finance.monobank_msg_connected', { name: d.name }))}
          fields={[{ name: 'token', type: 'title', label: t('finance.monobank_token_placeholder'), required: true }]} />
      )}
    </Section>
  )
}

export default function Finance() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  return (
    <>
      <TopicPage topic="money" metrics={['spent']} units={['day', 'week', 'month']} empty="finance.no_transactions"
        action={<AddButton onClick={() => setForm(true)}>{t('finance.btn_add')}</AddButton>}
        after={(data, view) => <Categories data={data} view={view} />}
        extras={() => <><Limits /><Forecast />{!import.meta.env.VITE_DEMO && <Monobank />}</>} />
      {form && <RecordForm type="Transaction" onClose={() => setForm(false)} />}
    </>
  )
}
