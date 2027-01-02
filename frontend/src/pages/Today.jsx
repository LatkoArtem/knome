import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { addDays, isoDay } from '../dates'
import { clock, dayName, shortDate } from '../format'
import { cards, changes, dayHighlights, feed } from '../stats'
import { loadRecords, useData } from '../records'
import Composer, { DemoNote } from '../components/Composer'
import { CardSkeleton, Highlights, TopicCard, useDescribe, useEditing } from '../components/Topic'
import { Editable, Failed, Row, Rows } from '../components/ui'

const CARDS = ['money', 'sleep', 'health', 'learning', 'workout', 'tasks'] // the order of cards() in stats.js
const WIDE = '(min-width: 1024px)'
function useWide() {
  const [wide, setWide] = useState(() => matchMedia(WIDE).matches)
  useEffect(() => {
    const query = matchMedia(WIDE)
    const follow = () => setWide(query.matches)
    query.addEventListener('change', follow)
    return () => query.removeEventListener('change', follow)
  }, [])
  return wide
}

/* What was written today, and yesterday under it */
function Feed({ data }) {
  const { t } = useTranslation()
  const describe = useDescribe()
  const [edit, form] = useEditing()
  const today = isoDay()
  const days = [today, addDays(today, -1)].map((day) => [day, feed(data, day)])
  return (
    <Editable title={t('today.feed')} className="min-w-0">
      <div className="space-y-4">
        {days.map(([day, rows]) => (
          <section key={day} aria-label={dayName(day)}>
            {day !== today && rows.length > 0 && <h3 className="px-4 pb-1.5 text-sm font-semibold text-dim">{dayName(day)}</h3>}
            {day === today && !rows.length && <p className="card px-4 py-5 text-dim">{t('today.feed_empty')}</p>}
            <Rows limit={day === today ? 8 : 5}>
              {rows.map(({ id, type, at, record }) => {
                const { sub, ...rest } = describe(type, record)
                return <Row key={id} {...rest} sub={[clock(at), sub].filter(Boolean).join(', ')} record={{ id, name: rest.title }} onClick={edit(type, record, rest.title)} />
              })}
            </Rows>
          </section>
        ))}
      </div>
      {form}
    </Editable>
  )
}

export default function Today() {
  const { t } = useTranslation()
  const wide = useWide()
  const { data, failed } = useData()
  const now = useMemo(() => data && cards(data), [data])
  const said = useMemo(() => (data ? dayHighlights(data) : []), [data])
  const before = useRef(null)
  const [change, setChange] = useState({ by: {}, pulse: 0 }) // what the last message has changed

  useEffect(() => {
    if (!now) return
    const by = before.current ? changes(before.current, now) : {}
    before.current = now
    if (Object.keys(by).length) setChange(({ pulse }) => ({ by, pulse: pulse + 1 }))
  }, [now])

  const title = shortDate(isoDay(), { weekday: 'long', day: 'numeric', month: 'long' }).replace(/^./, (c) => c.toUpperCase())
  return (
    <div className="h-full flex flex-col">
      <div className="flex-1 min-h-0 overflow-y-auto">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pt-1 lg:pt-8 pb-6">
          <h1 className="mb-3 lg:mb-5 text-2xl sm:text-3xl font-bold">{title}</h1>
          {wide && <div className="mb-6"><Composer /></div>}
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_22rem] items-start">
            <div className="space-y-6 min-w-0">
              {!data && failed && <Failed onAgain={loadRecords} />}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 sm:gap-4">
                {now ? Object.keys(now).map((topic) => <TopicCard key={topic} topic={topic} card={now[topic]} currency={data.currency} change={change.by[topic]} pulse={change.pulse} />)
                  : !failed && CARDS.map((topic) => <CardSkeleton key={topic} topic={topic} />)}
              </div>
              {data && <Highlights icons title={t('today.highlights')} items={said} currency={data.currency} />}
              <div className="hidden xl:block"><DemoNote /></div>
            </div>
            <div className="space-y-6 min-w-0">
              {data ? <Feed data={data} /> : !failed && <div aria-hidden="true" className="skeleton h-80 xl:mt-11" />}
              <div className="xl:hidden"><DemoNote /></div>
            </div>
          </div>
        </div>
      </div>
      {!wide && <Composer docked />}
    </div>
  )
}
