import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../store'
import { number, unbroken, words } from '../format'
import { useAnswer, useData } from '../records'
import { METRICS, period } from '../stats'
import { TOPICS } from '../topics'
import { Figure, Page, Row, Rows, Section, Skeleton, TopicIcon } from '../components/ui'

const LEVEL = { low: 'tasks', medium: 'learning', high: 'health' }
const TOPIC = { finance: 'money', health: 'health', learning: 'learning', career: 'career', workout: 'workout', productivity: 'tasks', goals: 'goals' }
const WEEK = ['spent', 'sleep', 'mood', 'study', 'workout', 'done']

/* A half circle from 0 to 100 */
function Gauge({ score }) {
  return (
    <svg viewBox="0 0 120 66" className="w-full max-w-56 mx-auto" aria-hidden="true">
      {[['var(--fill)', 1], ['var(--mark)', score / 100]].map(([color, part]) => (
        <path key={color} d="M10 60a50 50 0 0 1 100 0" fill="none" stroke={color} strokeWidth="11" strokeLinecap="round" pathLength="1" strokeDasharray={`${part} 2`} opacity={part ? 1 : 0} />
      ))}
    </svg>
  )
}

/* The last 7 days next to the 7 days before them */
function Week({ data }) {
  const { t } = useTranslation()
  return (
    <Section title={t('dashboard.week')} note={t('dashboard.week_note')}>
      <Rows>
        {WEEK.map((metric) => {
          const { value, before } = period(data, metric, 'week')
          const { topic } = METRICS[metric]
          const by = value !== null && before !== null ? value - before : 0
          const Arrow = by > 0 ? ArrowUp : ArrowDown
          const small = metric === 'mood' ? Math.abs(by) < 0.05 : Math.abs(by) < 1
          return (
            <Row key={metric} topic={topic} to={TOPICS[topic].to} title={t(metric === 'done' ? 'nav.tasks' : `metric.${metric}`)} value={words(metric, value, data.currency)}
              valueSub={before !== null && !small && <span className="inline-flex items-center gap-0.5"><Arrow className="w-3.5 h-3.5" strokeWidth={2.5} aria-hidden="true" /><span className="sr-only">{t(by > 0 ? 'dashboard.up' : 'dashboard.down')}</span>{metric === 'done' || metric === 'mood' ? number(Math.abs(by), 1) : words(metric, Math.abs(by), data.currency)}</span>} />
          )
        })}
      </Rows>
    </Section>
  )
}

export default function Dashboard() {
  const { t, i18n } = useTranslation()
  const userId = useStore((s) => s.userId)
  const { data } = useData()
  const burnout = useAnswer(`/ml/burnout/{u}?${i18n.language}`) // the advice comes in the language of the interface
  const insights = useAnswer(`/insights/{u}?${i18n.language}`)
  const [report, setReport] = useState(null)
  const [writing, setWriting] = useState(false)
  useEffect(() => setReport(null), [i18n.language])

  const write = async () => {
    setWriting(true)
    const res = await api(`/report/weekly/${userId}`, { method: 'POST' }).catch(() => null)
    setReport(res?.ok ? (await res.json()).report : t('error.no_answer'))
    setWriting(false)
  }

  return (
    <Page topic="overview" about aside={<>
      <section className="card p-5 text-center" data-topic={LEVEL[burnout?.level]}>
        <h2 className="text-lg font-semibold">{t('dashboard.burnout_title')}</h2>
        {burnout ? (
          <>
            <div className="relative mt-4">
              <Gauge score={burnout.score} />
              <p className="absolute inset-x-0 bottom-0"><Figure parts={[[number(burnout.score), t('unit.of_hundred')]]} size="text-3xl" /></p>
            </div>
            <p className="mt-2 font-semibold text-topic">{t(`dashboard.burnout_${burnout.level}`)}</p>
            {burnout.recommendations?.[0] && <p className="mt-2 text-dim">{unbroken(burnout.recommendations[0])}</p>}
          </>
        ) : <p className="mt-2 text-dim">{t(burnout === null ? 'ui.loading' : 'dashboard.burnout_no_data')}</p>}
      </section>
      <Section title={t('dashboard.report_title')}>
        <div className="card p-4">
          <p role="status" className={`whitespace-pre-wrap ${report ? '' : 'text-dim'}`}>{report ? unbroken(report) : t('dashboard.report_hint')}</p>
          <button type="button" onClick={write} disabled={writing} className="btn-soft w-full mt-4">{t(writing ? 'dashboard.report_generating' : report ? 'dashboard.report_refresh' : 'dashboard.report_generate')}</button>
        </div>
      </Section>
    </>}>
      {data ? <Week data={data} /> : <Skeleton heights={[380]} />}
      <Section title={t('dashboard.insights_title')} className="order-3">
        {insights === null ? <Skeleton heights={[160]} /> : insights?.insights?.length ? (
          <Rows>
            {insights.insights.map(({ text, domains = [] }) => {
              const topics = domains.map((domain) => TOPIC[domain]).filter(Boolean)
              return <Row key={text} title={unbroken(text)} lead={<span className="flex gap-1">{topics.slice(0, 2).map((topic) => <TopicIcon key={topic} topic={topic} small />)}</span>} />
            })}
          </Rows>
        ) : <p className="card px-4 py-5 text-dim">{t('dashboard.insights_empty_title')} {t('dashboard.insights_empty_sub')}</p>}
      </Section>
    </Page>
  )
}
