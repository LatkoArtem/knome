import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { monday } from '../dates'
import { dayName, shortDate } from '../format'
import { change, useAnswer } from '../records'
import PanelPage, { listOf } from '../components/Panels'
import { FormSheet } from '../components/Sheet'
import { Row, Rows } from '../components/ui'

const weekKey = () => {
  const now = new Date()
  const start = new Date(now.getFullYear(), 0, 1)
  return `${now.getFullYear()}-W${String(Math.ceil(((now - start) / 864e5 + start.getDay() + 1) / 7)).padStart(2, '0')}`
}

export default function Reflection() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null)
  const journal = useAnswer('/reflection/journal/{u}')
  const gratitude = useAnswer('/reflection/gratitude/{u}')
  const weekly = useAnswer('/reflection/weekly/{u}')

  // One card a record, because these are texts and not lines of a table
  const list = (answer, rows, row) => listOf(answer, rows, () => rows.map((r) => <Rows key={r.id}>{row(r)}</Rows>))
  const day = (r) => <span className="text-sm font-semibold text-dim">{dayName(r.date.slice(0, 10))}</span>
  const rate = { type: 'range', min: 1, max: 10, step: 1, value: 7, say: (v) => `${v} / 10` }

  return (
    <>
      <PanelPage topic="journal" title={t('reflection.title')} sub={t('reflection.subtitle')} panels={[
        { key: 'journal', title: t('reflection.tab_journal'), add: () => setForm('journal'), empty: [t('reflection.journal_empty_title'), t('reflection.journal_empty_sub')],
          body: list(journal, journal?.entries, (r) => (
            <Row record={{ id: r.id, name: r.text }} title={<>{day(r)}<span className="block mt-0.5 whitespace-pre-wrap">{r.text}</span></>}
              sub={[r.mood && t('record.mood', { n: r.mood }), r.energy && t('record.energy', { n: r.energy }), r.tags].filter(Boolean).join(', ')} />
          )) },
        { key: 'gratitude', title: t('reflection.tab_gratitude'), add: () => setForm('gratitude'), empty: [t('reflection.gratitude_empty_title'), t('reflection.gratitude_empty_sub')],
          body: list(gratitude, gratitude?.entries, (r) => {
            const items = [r.item1, r.item2, r.item3].filter(Boolean)
            return <Row record={{ id: r.id, name: items.join(', ') }} title={<>{day(r)}{items.map((item) => <span key={item} className="block mt-0.5">{item}</span>)}</>} />
          }) },
        { key: 'week', title: t('reflection.tab_weekly'), add: () => setForm('week'), empty: [t('reflection.weekly_empty_title'), t('reflection.weekly_empty_sub')],
          body: list(weekly, weekly?.reviews, (r) => {
            const name = t('reflection.week_of', { day: shortDate(monday(r.created_at.slice(0, 10))) })
            return (
              <Row record={{ id: r.id, name }} title={<>
                <span className="text-sm font-semibold text-dim">{name}</span>
                {['wins', 'challenges', 'focus'].map((key) => r[key] && <span key={key} className="block mt-1.5"><span className="block text-sm font-semibold text-topic">{t(`reflection.label_${key}`)}</span>{r[key]}</span>)}
              </>} />
            )
          }) },
      ]} />
      {form === 'journal' && (
        <FormSheet topic="journal" title={t('reflection.new_entry')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/reflection/journal/{u}', v)} fields={[
          [{ name: 'text', type: 'long', rows: 5, label: t('reflection.journal_placeholder'), required: true }],
          [{ ...rate, name: 'mood', label: t('reflection.journal_mood') }, { ...rate, name: 'energy', label: t('reflection.journal_energy') }],
          [{ name: 'tags', type: 'title', label: t('reflection.journal_tags') }],
        ]} />
      )}
      {form === 'gratitude' && (
        <FormSheet topic="journal" title={t('reflection.gratitude_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/reflection/gratitude/{u}', v)}
          fields={[1, 2, 3].map((n) => ({ name: `item${n}`, type: 'title', label: t('reflection.gratitude_n', { n }), required: n === 1 }))} />
      )}
      {form === 'week' && (
        <FormSheet topic="journal" title={t('reflection.new_week')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/reflection/weekly/{u}', { ...v, week: weekKey() })}
          fields={['wins', 'challenges', 'focus'].map((key) => ({ name: key, type: 'long', label: t(`reflection.weekly_${key}`), required: key === 'wins' }))} />
      )}
    </>
  )
}
