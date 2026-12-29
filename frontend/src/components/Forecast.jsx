import { useEffect, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { number, shortDate } from '../format'
import { useStore } from '../store'

const EVERYDAY = '#4C82FF'
const REGULAR = '#D9822B'

const Key = ({ color, children }) => (
  <span className="inline-flex items-center gap-2 text-sm text-zinc-300">
    <span className="w-3 h-3 rounded-sm" style={{ background: color }} />{children}
  </span>
)

/* The next 30 days of spending, and how wrong the same method was on the months that have passed */
export default function Forecast({ spending }) {
  const { t } = useTranslation()
  const userId = useStore((s) => s.userId)
  const [data, setData] = useState(null)
  useEffect(() => {
    api(`/ml/forecast/${userId}`).then((r) => (r.ok ? r.json() : null)).then(setData).catch(() => {})
  }, [userId, spending])
  if (!data) return null

  const days = data.by_day.map((d) => ({ date: d.date, regular: d.regular, everyday: Math.max(d.amount - d.regular, 0) }))
  return (
    <section className="card p-5">
      <h2 className="section-label">{t('forecast.title')}</h2>
      {!data.enough ? <p className="mt-2 text-sm text-zinc-400">{t('forecast.wait', { count: data.min_days, days: data.days_of_history })}</p> : (
        <>
          <p className="mt-2 stat-value">{number(data.total)}<span className="ml-1.5 text-sm font-normal text-zinc-400">{data.currency}</span></p>
          <div className="mt-4" aria-hidden="true">
            <ResponsiveContainer width="100%" height={120}>
              <BarChart data={days} margin={{ top: 0, right: 0, left: 0, bottom: 0 }} barCategoryGap={2}>
                <XAxis dataKey="date" tickFormatter={(d) => shortDate(d)} tick={{ fill: '#9AA2BE', fontSize: 12 }} tickLine={false} axisLine={false} minTickGap={28} />
                <Tooltip cursor={{ fill: '#151a28' }} labelFormatter={(d) => shortDate(d)} formatter={(v, name) => [`${number(v)} ${data.currency}`, t(`forecast.${name}`)]}
                  contentStyle={{ background: '#151a28', border: '1px solid #66708f', borderRadius: 8, fontSize: 13 }} labelStyle={{ color: '#CBD0E3' }} itemStyle={{ color: '#F4F6FF' }} />
                <Bar dataKey="everyday" stackId="a" fill={EVERYDAY} stroke="#0C0F18" strokeWidth={1} isAnimationActive={false} />
                <Bar dataKey="regular" stackId="a" fill={REGULAR} stroke="#0C0F18" strokeWidth={1} radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex gap-5 mt-2"><Key color={EVERYDAY}>{t('forecast.everyday')}</Key>{data.regular.length > 0 && <Key color={REGULAR}>{t('forecast.regular')}</Key>}</div>
          {data.regular.length > 0 && (
            <ul className="mt-4 pt-3 border-t border-zinc-700 space-y-1.5 text-sm">
              {data.regular.map((r) => (
                <li key={`${r.description}${r.date}`} className="flex gap-3"><span className="flex-1 min-w-0 truncate text-zinc-200">{r.description}</span><span className="text-zinc-400">{shortDate(r.date)}</span><span className="tabular-nums w-16 text-right">{number(r.amount)}</span></li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-sm text-zinc-400">
            {data.checks > 0 ? t('forecast.checked', { count: data.checks, error: data.error_pct, simple: data.simple_error_pct }) : t('forecast.unchecked')}
          </p>
        </>
      )}
    </section>
  )
}
