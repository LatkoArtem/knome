import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { sendChange } from '../api'
import { number, shortDate } from '../format'
import { catName } from '../i18n'
import Tick from './Tick'

const signed = (change) => `${change > 0 ? '+' : '−'}${number(Math.max(Math.abs(change), 1))}`

/* A number that lights up when the last message has changed it, with the size of the change next to it */
function Value({ name, today, children, className = 'text-2xl', bare = false }) {
  const change = today.changed[name]
  return (
    <span key={change ? today.version : 0}
      className={`inline-flex items-baseline gap-1.5 rounded-md px-1.5 -mx-1.5 whitespace-nowrap ${change ? 'animate-changed' : ''}`}>
      <span className={`font-bold tabular-nums tracking-tight text-zinc-50 ${className}`}>{children}</span>
      {change && !bare && <span className="text-xs font-semibold tabular-nums text-violet-400">{signed(change)}</span>}
    </span>
  )
}

function Card({ to, title, children }) {
  return (
    <section className="card p-4">
      <h2>
        <Link to={to} className="group flex items-center gap-1 rounded-md text-sm font-semibold text-zinc-300 hover:text-zinc-100">
          {title}<ChevronRight className="w-4 h-4 text-zinc-500 group-hover:text-zinc-100" />
        </Link>
      </h2>
      {children}
    </section>
  )
}

const Unit = ({ children }) => <span className="ml-1 text-sm font-normal text-zinc-400">{children}</span>

/* Seven nights: the height is the sleep, the line is eight hours */
function Nights({ nights }) {
  const { t } = useTranslation()
  return (
    <div role="img" aria-label={t('today.nights', { list: nights.map((n) => `${shortDate(n.date)}: ${n.sleep}`).join(', ') })}
      className="relative flex items-end gap-1.5 h-12 w-32">
      <span className="absolute inset-x-0 border-t border-dashed border-zinc-500" style={{ bottom: `${(8 / 10) * 100}%` }} />
      {nights.map((night, i) => (
        <span key={i} title={`${shortDate(night.date)}: ${night.sleep} ${t('health.stat_unit_h')}`}
          className={`flex-1 rounded-t ${i === nights.length - 1 ? 'bg-violet-500' : 'bg-blue-500'}`}
          style={{ height: `${Math.min(night.sleep / 10, 1) * 100}%` }} />
      ))}
    </div>
  )
}

/* Phone: four numbers above the chat */
export function Strip({ today }) {
  const { t } = useTranslation()
  const { data } = today
  const cells = [
    ['money', '/finance', t('today.month'), data && number(data.money.month)],
    ['sleep', '/health', t('today.sleep'), data && (data.health.sleep ?? '—')],
    ['learning', '/learning', t('today.study'), data && number(data.learning.minutes)],
    ['tasks', '/productivity', t('today.tasks'), data && data.tasks.active],
  ]
  return (
    <div className="lg:hidden grid grid-cols-4 shrink-0 border-b border-zinc-700 divide-x divide-zinc-700">
      {cells.map(([name, to, label, value]) => (
        <Link key={name} to={to} className="flex flex-col items-center gap-0.5 px-1 py-2 text-center">
          <Value name={name} today={today} className="text-base" bare>{value ?? '…'}</Value>
          {today.changed[name]
            ? <span className="text-[12px] leading-4 font-semibold tabular-nums text-violet-400">{signed(today.changed[name])}</span>
            : <span className="text-[12px] leading-4 text-zinc-400">{label}</span>}
        </Link>
      ))}
    </div>
  )
}

/* Desktop: the whole day next to the chat */
export function Panel({ today }) {
  const { t } = useTranslation()
  const { data, failed, reload } = today
  if (!data) {
    return failed
      ? <div className="card p-4 text-sm text-zinc-300">{t('today.failed')} <button onClick={reload} className="btn-outline mt-3">{t('today.again')}</button></div>
      : <div className="space-y-3" aria-hidden="true">{[44, 40, 24, 36].map((h) => <div key={h} className="skeleton" style={{ height: `${h * 4}px` }} />)}</div>
  }
  const { money, health, learning, tasks, workouts } = data

  const finish = async (id) => {
    if (await sendChange('PATCH', `/productivity/task/${id}/status`, { status: 'done' })) reload()
  }

  return (
    <div className="space-y-3">
      <Card to="/finance" title={t('today.money')}>
        <p className="mt-1">
          <Value name="money" today={today} className="text-3xl">{number(money.month)}<Unit>{money.currency}</Unit></Value>
        </p>
        <p className="text-sm text-zinc-400">
          {t('today.spent_today', { sum: `${number(money.today)} ${money.currency}` })}
          {Object.entries(money.other_currencies).map(([code, sum]) => ` + ${number(sum)} ${code}`)}
        </p>
        <ul className="mt-3 space-y-2.5">
          {money.categories.map(({ category, spent, limit }) => (
            <li key={category} className="text-sm">
              <div className="flex justify-between gap-3">
                <span className="text-zinc-300">{catName(t, category)}</span>
                <span className="tabular-nums text-zinc-100">{number(spent)}{limit && <span className="text-zinc-400"> / {number(limit)}</span>}</span>
              </div>
              {limit && (
                <div className="mt-1 h-1.5 rounded-full bg-zinc-700 overflow-hidden">
                  <div className={`h-full rounded-full transition-[width] duration-500 ${spent > limit ? 'bg-red-500' : 'bg-blue-500'}`}
                    style={{ width: `${Math.min((spent / limit) * 100, 100)}%` }} />
                </div>
              )}
            </li>
          ))}
        </ul>
      </Card>

      <Card to="/health" title={t('today.health')}>
        <div className="mt-1 flex items-end justify-between gap-4">
          <div className="flex gap-6">
            <div>
              <Value name="sleep" today={today}>{health.sleep ?? '—'}{health.sleep != null && <Unit>{t('health.stat_unit_h')}</Unit>}</Value>
              <p className="text-sm text-zinc-400">{t('today.sleep')}</p>
            </div>
            <div>
              <Value name="mood" today={today}>{health.mood ?? '—'}{health.mood != null && <Unit>/10</Unit>}</Value>
              <p className="text-sm text-zinc-400">{t('today.mood')}</p>
            </div>
          </div>
          {health.nights.length > 1 && <Nights nights={health.nights} />}
        </div>
      </Card>

      <Card to="/learning" title={t('today.week')}>
        <div className="mt-1 flex gap-6">
          <div>
            <Value name="learning" today={today}>{number(learning.minutes)}<Unit>{t('dashboard.unit_min')}</Unit></Value>
            <p className="text-sm text-zinc-400">{t('today.study')}</p>
          </div>
          <div>
            <Value name="workouts" today={today}>{workouts}</Value>
            <p className="text-sm text-zinc-400">{t('today.workouts')}</p>
          </div>
        </div>
        {learning.due.length > 0 && <p className="mt-2 text-sm text-zinc-300">{t('today.repeat', { topics: learning.due.join(', ') })}</p>}
      </Card>

      <Card to="/productivity" title={t('nav.productivity')}>
        <p className="mt-1"><Value name="tasks" today={today}>{tasks.active}</Value></p>
        {tasks.first.length > 0 ? (
          <ul className="mt-2 space-y-1">
            {tasks.first.map((task) => (
              <li key={task.id} className="flex items-center gap-1 min-h-[2.5rem] text-sm text-zinc-200">
                <Tick label={t('today.finish', { name: task.title })} onClick={() => finish(task.id)} />
                <span className="flex-1 min-w-0">{task.title}</span>
                {task.due && <span className="text-zinc-400 whitespace-nowrap">{shortDate(task.due)}</span>}
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-zinc-400">{t('today.no_tasks')}</p>}
      </Card>
    </div>
  )
}
