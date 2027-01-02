import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { shortDate } from '../format'
import { change, useAnswer } from '../records'
import PanelPage, { Later, listOf } from '../components/Panels'
import { FormSheet } from '../components/Sheet'
import { Row, Rows, Tick } from '../components/ui'

const LIFE = ['personal', 'career', 'health', 'finance', 'travel', 'learning', 'relationships']
const DREAMS = ['adventure', 'travel', 'learning', 'health', 'career', 'relationships', 'personal']

export default function Goals() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null)
  const life = useAnswer('/goals/life/{u}')
  const bucket = useAnswer('/goals/bucket/{u}')
  const category = (key) => t(`goals.cat_${key}`, key)

  // Two groups of rows: what is ahead and what is done
  const list = (answer, all, finish) => listOf(answer, all, (rows) => {
    const [ahead, done] = [false, true].map((is) => rows.filter((row) => (row.status === 'done') === is))
    const row = (goal) => (
      <Row key={goal.id} record={{ id: goal.id, name: goal.title }} title={goal.title} valueSub={goal.target_date && t('goals.until', { day: shortDate(goal.target_date) })}
        sub={[category(goal.category), goal.description].filter(Boolean).join('. ')}
        lead={<Tick label={t('today.finish', { name: goal.title })} done={goal.status === 'done'} disabled={goal.status === 'done'} onClick={() => finish(goal)} />} />
    )
    return <><Rows>{ahead.map(row)}</Rows>{done.length > 0 && <Later title={t('goals.status_done')}><Rows>{done.map(row)}</Rows></Later>}</>
  })

  return (
    <>
      <PanelPage topic="goals" title={t('goals.title')} sub={t('goals.subtitle')} panels={[
        { key: 'life', title: t('goals.tab_life'), add: () => setForm('life'), empty: [t('goals.goals_empty_title'), t('goals.goals_empty_sub')],
          body: list(life, life?.goals, (goal) => change('PATCH', `/goals/life/${goal.id}/status`, { status: 'done' })) },
        { key: 'bucket', title: t('goals.tab_bucket'), add: () => setForm('bucket'), empty: [t('goals.bucket_empty_title'), t('goals.bucket_empty_sub')],
          body: list(bucket, bucket?.items, (item) => change('PATCH', `/goals/bucket/${item.id}/complete`)) },
      ]} />
      {form === 'life' && (
        <FormSheet topic="goals" title={t('goals.new_goal')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/goals/life/{u}', v)} fields={[
          [{ name: 'title', type: 'title', label: t('goals.goal_title_placeholder'), required: true }, { name: 'description', type: 'long', rows: 2, label: t('goals.goal_desc') }],
          [{ name: 'category', label: t('action.category'), options: LIFE.map((c) => [c, category(c)]) }, { name: 'target_date', type: 'date', label: t('goals.goal_deadline') }],
        ]} />
      )}
      {form === 'bucket' && (
        <FormSheet topic="goals" title={t('goals.new_dream')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/goals/bucket/{u}', v)} fields={[
          [{ name: 'title', type: 'title', label: t('goals.bucket_placeholder'), required: true }],
          [{ name: 'category', label: t('action.category'), options: DREAMS.map((c) => [c, category(c)]) }],
        ]} />
      )}
    </>
  )
}
