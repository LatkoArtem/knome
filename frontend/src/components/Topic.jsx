/* Everything that is drawn from the records: a card of the main screen, a page with a chart, sentences and a list */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { TOPICS } from '../topics'
import { catName } from '../i18n'
import { isoDay } from '../dates'
import { DAYS, METRICS, highlights, inOtherCurrencies, newest, period } from '../stats'
import { clock, dayName, money, number, parts, sentence, shortDate, span, weekday, words } from '../format'
import { loadRecords, useChoice, useData } from '../records'
import Chart from './Chart'
import RecordForm, { canEdit } from './RecordForm'
import { Editable, Empty, Failed, Figure, Page, Row, Rows, Section, Segmented, Skeleton, TopicIcon, useCount } from './ui'

/* What a card is made of. While the numbers are on their way, it already has its name and its height */
const CARD = 'card group flex flex-col p-3.5 sm:p-4 min-w-0'
function CardName({ topic, link }) {
  const { t } = useTranslation()
  const { Icon } = TOPICS[topic]
  return (
    <span className="[container-type:inline-size] flex items-center gap-1.5 text-sm font-semibold text-topic">
      <Icon className="w-[1.125rem] h-[1.125rem] shrink-0" strokeWidth={2.4} aria-hidden="true" />
      <span className="flex-1 min-w-0 truncate" title={t(`nav.${topic}`)}>{t(`nav.${topic}`)}</span>
      {link && <ChevronRight className="yields w-4 h-4 -mr-1 shrink-0 text-dim opacity-50 transition-transform duration-150 group-hover:translate-x-0.5" aria-hidden="true" />}
    </span>
  )
}
export const CardSkeleton = ({ topic }) => (
  <div data-topic={topic} aria-hidden="true" className={CARD}>
    <CardName topic={topic} link />
    <span className="skeleton block w-3/5 h-8 mt-2 sm:mt-3 rounded-lg" />
    <span className="block min-h-9 mt-1.5 pt-0.5"><span className="skeleton block w-4/5 h-3.5 rounded" /></span>
    <span className="block mt-auto pt-2.5"><span className="skeleton block h-9 rounded" /></span>
  </div>
)

const METRIC = { money: 'spent', sleep: 'sleep', health: 'mood', learning: 'study', workout: 'workout', tasks: 'done' }

/* `card` comes from cards() in stats.js, `change` is what the last message has added, `pulse` grows with every such message */
export function TopicCard({ topic, card, currency, change, pulse, still }) {
  const { t } = useTranslation()
  const box = useRef(null)
  useEffect(() => {
    if (!change) return
    box.current.classList.remove('lit')
    void box.current.offsetWidth // the browser starts the animation again only after it has seen the card without it
    box.current.classList.add('lit')
    if (!still) box.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [change, pulse, still])
  const metric = METRIC[topic]
  const count = useCount(card.value)
  const number_ = topic === 'workout' || topic === 'tasks' ? [[number(count), t(`cards.unit_${topic}`, { count: Math.round(count) })]] : parts(metric, metric === 'mood' && count !== null ? Math.round(count) : count, currency)
  const day = card.day && (card.day === isoDay() ? 'today' : 'earlier')
  const today = () => t('cards.today', { value: words(metric, card.today, currency) })
  const last = (usual) => (day ? [t(`cards.${topic}_${day}`, { day: weekday(card.day, 'short') }), !change && t('cards.usual', { value: usual })] : [t(`cards.${topic}_none`)])
  // Two lines. The mark of the last message takes the first of them, and then the caption is shorter: the cards below must not move
  const caption = {
    money: () => [!change && t('cards.days_30'), today()],
    sleep: () => last(words('sleep', card.average)),
    health: () => last(number(card.average, 1)),
    learning: () => [!change && t('cards.days_7'), today()],
    workout: () => [t('cards.days_7'), words('workout', card.minutes)],
    tasks: () => [t('cards.days_7'), t('cards.tasks', { n: number(card.done) })],
  }[topic]().filter(Boolean).join(', ')
  const added = change && (topic === 'workout' || topic === 'tasks' || topic === 'health' ? number(Math.abs(change)) : words(metric, Math.abs(change), currency))
  const Box = still ? 'div' : Link

  return (
    <Box to={still ? undefined : TOPICS[topic].to} ref={box} data-topic={topic} className={`${CARD} transition duration-150 ${still ? '' : 'active:scale-[.98]'}`}>
      <CardName topic={topic} link={!still} />
      <Figure parts={number_} size="text-2xl max-[375px]:text-[1.5rem]" className="mt-2 sm:mt-3" />
      <span className="mt-1.5 text-xs text-dim min-h-9 [text-wrap:pretty]">
        {change && <span key={pulse} className="fade-in block w-fit px-1.5 rounded-full bg-topic-solid text-white font-bold tabular-nums whitespace-nowrap">{change > 0 ? '+' : '−'}{added}</span>}
        {caption}
      </span>
      <span className="block mt-auto pt-2.5"><Chart mini points={card.points} height={36} max={METRICS[metric].max} line={metric === 'mood'} /></span>
    </Box>
  )
}

export function Highlights({ items, currency, icons, title }) {
  const { t } = useTranslation()
  if (!items.length) return null
  return (
    <Section title={title ?? t('ui.highlights')}>
      <ul className="card rows overflow-hidden">
        {items.map((item) => (
          <li key={item.key} data-topic={item.topic}>
            {icons ? <Link to={TOPICS[item.topic].to} className="row"><TopicIcon topic={item.topic} small /><span className="flex-1">{sentence(item, currency)}</span><ChevronRight className="w-4 h-4 -mr-1 shrink-0 text-dim opacity-60" aria-hidden="true" /></Link>
              : <p className="px-4 py-3">{sentence(item, currency)}</p>}
          </li>
        ))}
      </ul>
    </Section>
  )
}

const up = (text) => text.replace(/^./, (c) => c.toUpperCase())

/* A record as a row: { topic, title, sub, value, valueSub } */
export function useDescribe() {
  const { t } = useTranslation()
  return (type, record) => {
    const what = t(`record.${type}`)
    switch (type) {
      case 'Transaction': return { topic: 'money', title: up(record.description || catName(t, record.category)), sub: record.description ? catName(t, record.category) : '', value: `${number(record.amount, 2)} ${record.currency}` }
      case 'CheckIn': {
        const rested = record.sleep_hours != null
        const feels = [record.mood != null && t('record.mood', { n: record.mood }), record.energy != null && t('record.energy', { n: record.energy })].filter(Boolean)
        return { topic: rested ? 'sleep' : 'health', title: what, sub: [...feels, record.notes].filter(Boolean).join(', '), value: rested ? words('sleep', record.sleep_hours * 60) : '' }
      }
      case 'FoodEntry': return { topic: 'health', title: up(record.name), sub: what, value: record.calories == null ? '–' : words('calories', record.calories) }
      case 'LearningSession': return { topic: 'learning', title: record.topic_id || what, sub: record.topic_id ? what : '', value: words('study', record.duration) }
      case 'WorkoutSession': return { topic: 'workout', title: what, sub: [record.rating > 0 && t('record.rating', { n: record.rating }), record.notes].filter(Boolean).join(', '), value: record.duration ? words('workout', record.duration) : '' }
      case 'PomodoroSession': return { topic: 'tasks', title: what, sub: '', value: words('focus', record.duration) }
      case 'Task': return { topic: 'tasks', title: record.title, sub: t(record.status === 'done' ? 'record.task_done' : 'record.task_new'), value: '' }
      case 'JournalEntry': return { topic: 'journal', title: record.text, sub: what, value: '' }
      case 'GratitudeEntry': return { topic: 'journal', title: [record.item1, record.item2, record.item3].filter(Boolean).join(', '), sub: what, value: '' }
      default: return { topic: 'contacts', title: record.note, sub: what, value: '' }
    }
  }
}

/* A tap on a record opens its form. The second value is the open form */
export function useEditing() {
  const [open, setOpen] = useState(null)
  const edit = (type, record, name) => (canEdit(type) ? () => setOpen({ type, record, name }) : undefined)
  return [edit, open && <RecordForm key={open.record.id} {...open} onClose={() => setOpen(null)} />]
}

/* Records under the names of their days. rows: { at, type, ...record } */
export function DayList({ title, rows, action, note, lead }) {
  const { t } = useTranslation()
  const describe = useDescribe()
  const [edit, form] = useEditing()
  const [all, setAll] = useState(false)
  const LIMIT = 12
  const shown = all || rows.length <= LIMIT + 3 ? rows : rows.slice(0, LIMIT)
  const days = [...new Set(shown.map((r) => r.day))]
  if (!rows.length) return null
  return (
    <Editable title={title ?? t('ui.records')} action={action} note={note} className="order-3 min-w-0">
      <div className="space-y-4">
        {days.map((day) => (
          <section key={day}>
            <h3 className="px-4 pb-1.5 text-sm font-semibold text-dim">{dayName(day)}</h3>
            <Rows>
              {shown.filter((r) => r.day === day).map((r) => {
                const { topic, sub: about, ...rest } = describe(r.type, r) // no icon and no name of the kind: every row of the page is of one kind
                const sub = about === t(`record.${r.type}`) ? '' : about
                return <Row key={r.id} {...rest} lead={lead?.(r)} sub={[clock(r.at), lead?.(r) ? '' : sub].filter(Boolean).join(', ')} record={{ id: r.id, name: rest.title }} onClick={edit(r.type, r, rest.title)} />
              })}
            </Rows>
          </section>
        ))}
        {shown.length < rows.length && <button type="button" onClick={() => setAll(true)} className="btn-soft w-full bg-card">{t('ui.show_all', { count: rows.length })}</button>}
      </div>
      {form}
    </Editable>
  )
}

/* The number, the segments and the chart of one metric */
export function ChartCard({ data, metric, metrics = [metric], units = ['week', 'month'], onMetric, view }) {
  const { t } = useTranslation()
  const [picked, setPicked] = useState(null)
  const { unit, setUnit, back, setBack, now } = view
  const { how, topic, max, min } = METRICS[metric]
  const { points } = now
  const line = min !== undefined
  const time = ['sleep', 'study', 'workout', 'focus'].includes(metric)
  const chosen = picked !== null && points[picked]
  const when = (p) => (p.hour === undefined ? dayName(p.day) : `${String(p.hour).padStart(2, '0')}:00`)
  const move = (by) => { setBack(back + by); setPicked(null) }

  return (
    <section data-topic={topic} aria-label={t(`metric.${metric}`)} className="card p-4 sm:p-5 min-w-0">
      <div className="flex flex-col sm:flex-row gap-2 sm:items-center sm:justify-between">
        {metrics.length > 1 && <Segmented label={t('ui.metric')} options={metrics.map((m) => [m, t(`metric.${m}`)])} value={metric} onChange={(m) => { onMetric(m); setPicked(null) }} className="sm:min-w-64" />}
        <Segmented label={t('ui.period')} options={units.map((u) => [u, t(`time.${u}`)])} value={unit} onChange={(u) => { setUnit(u); setPicked(null) }} className={`sm:min-w-56 ${metrics.length > 1 ? '' : 'sm:order-2'}`} />
        {metrics.length < 2 && <span className="hidden sm:block font-semibold text-topic">{t(`metric.${metric}`)}</span>}
      </div>

      <div className="flex items-end gap-1 mt-4 mb-3">
        <div className="flex-1 min-w-0" aria-live="polite">
          <p className="text-sm font-medium text-dim">{chosen ? when(chosen) : t(`chart.${how === 'sum' ? 'sum' : how !== 'daily' ? 'mean' : points.at(-1).pale ? 'daily_over' : 'daily'}`)}</p>
          <Figure parts={parts(metric, chosen ? chosen.value : now.value, data.currency)} />
          <p className="text-sm text-dim">{span(now.first, now.last)}</p>
        </div>
        <button type="button" onClick={() => move(1)} disabled={!now.hasEarlier || (back + 2) * DAYS[unit] > 62} aria-label={t('chart.earlier')} className="btn-icon"><ChevronLeft className="w-5 h-5" /></button>
        <button type="button" onClick={() => move(-1)} disabled={!back} aria-label={t('chart.later')} className="btn-icon"><ChevronRight className="w-5 h-5" /></button>
      </div>

      <Chart points={points} line={line} max={max} time={time} picked={picked} onPick={setPicked} label={t(`metric.${metric}`)}
        average={how !== 'sum' && now.value} short={money}
        say={(i) => `${when(points[i])}: ${words(metric, points[i].value, data.currency)}`}
        axis={(v) => (time && v ? words(metric, v) : money(v))}
        tick={(p => (i) => {
          if (unit === 'day') return p[i].hour % 6 === 0 && when(p[i])
          if (unit === 'week') return weekday(p[i].day, 'short')
          return (p.length - 1 - i) % 7 === 0 && shortDate(p[i].day, { day: 'numeric', month: 'short' })
        })(points)} />
    </section>
  )
}

/* The chosen period of a page, together with what is counted for it */
export function useView(data, metric, first = 'week') {
  const { topic } = METRICS[metric]
  const [unit, setUnit] = useChoice(`${topic}.unit`, first)
  const [back, setBack] = useState(0)
  const now = useMemo(() => data && period(data, metric, unit, back), [data, metric, unit, back])
  const said = useMemo(() => (data ? highlights(data, metric, unit, back) : []), [data, metric, unit, back])
  return { unit, setUnit: (next) => { setUnit(next); setBack(0) }, back, setBack, now, said }
}

const TYPE = { spent: 'Transaction', sleep: 'CheckIn', mood: 'CheckIn', energy: 'CheckIn', calories: 'FoodEntry', study: 'LearningSession', workout: 'WorkoutSession', done: 'Task', focus: 'PomodoroSession' }

/* A page of a topic. before, after: what stands around the chart. extras: cards of the second column, a function of the data and the period */
export default function TopicPage({ topic, metrics, units, action, before, after, extras, empty, lead }) {
  const { t } = useTranslation()
  const { data, failed } = useData()
  const [metric, setMetric] = useChoice(`${topic}.metric`, metrics[0])
  const view = useView(data, metric)

  if (!data) return <Page topic={topic} action={action}>{failed ? <Failed onAgain={loadRecords} /> : <Skeleton heights={[360, 160]} />}</Page>

  const any = metrics.some((m) => METRICS[m].rows(data).length) || inOtherCurrencies(data).length > 0
  const inPeriod = (r) => r.day >= view.now.first && r.day <= view.now.last
  const other = metric === 'spent' ? inOtherCurrencies(data).filter(inPeriod) : []
  const rows = newest([...view.now.rows, ...other].map((r) => ({ ...r, type: TYPE[metric] })))
  return (
    <Page topic={topic} action={action} aside={<>
      <Highlights items={view.said} currency={data.currency} />
      {extras?.(data, view)}
    </>}>
      {before?.(data)}
      {any ? <ChartCard data={data} metric={metric} metrics={metrics} units={units} onMetric={setMetric} view={view} /> : <Empty topic={topic} title={t(`${empty}_title`)}>{t(`${empty}_sub`)}</Empty>}
      {after?.(data, view)}
      <DayList rows={rows} lead={lead} />
    </Page>
  )
}
