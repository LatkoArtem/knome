import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CircleCheck } from 'lucide-react'
import { dayName, words } from '../format'
import { change, useAnswer } from '../records'
import Sheet, { FormSheet } from '../components/Sheet'
import TopicPage from '../components/Topic'
import { AddButton, Editable, Row, Rows, Section } from '../components/ui'

const MARKS = [[5, 'easy'], [4, 'good'], [3, 'ok'], [2, 'hard'], [1, 'forgotten']]

/* One topic after another: how well it was remembered decides the date of the next review */
function Review({ topics, onClose }) {
  const { t } = useTranslation()
  const [queue] = useState(topics) // the list of the page gets shorter with every answer
  const [at, setAt] = useState(0)
  const [busy, setBusy] = useState(false)
  const topic = queue[at]
  const answer = async (quality) => {
    setBusy(true)
    if (await change('POST', '/learning/review/{u}', { topic_name: topic.topic_name, quality })) setAt(at + 1)
    setBusy(false)
  }
  return (
    <Sheet topic="learning" title={topic ? t('learning.review_step', { n: at + 1, of: queue.length }) : t('learning.flash_done_title')} onClose={onClose}>
      {(close) => (topic ? (
        <div key={topic.topic_name} className="fade-in pb-1">
          <p className="pt-3 pb-1 text-center text-3xl font-bold break-words">{topic.topic_name}</p>
          <p className="pb-5 text-center text-dim">{t('learning.flash_rate')}</p>
          <div className="card rows overflow-hidden">
            {MARKS.map(([quality, key]) => <button key={key} type="button" disabled={busy} onClick={() => answer(quality)} className="row justify-center font-semibold text-topic">{t(`learning.review_${key}`)}</button>)}
          </div>
          <p className="mt-3 text-center text-sm text-dim">{topic.repetitions ? t('learning.flash_stats', { reps: topic.repetitions, days: topic.interval_days }) : t('learning.flash_first')}</p>
        </div>
      ) : (
        <div className="fade-in flex flex-col items-center pt-4 pb-2 text-center">
          <CircleCheck className="w-14 h-14 text-topic-mark" aria-hidden="true" />
          <p role="status" className="mt-3">{t('learning.flash_done_sub')}</p>
          <button type="button" onClick={close} className="btn-solid mt-6 w-full min-h-12">{t('ui.ready')}</button>
        </div>
      ))}
    </Sheet>
  )
}

export default function Learning() {
  const { t } = useTranslation()
  const [form, setForm] = useState(null) // 'session', 'goal' or 'review'
  const reviews = useAnswer('/learning/due/{u}')
  const summary = useAnswer('/learning/summary/{u}')
  const due = reviews?.due ?? []
  const later = (reviews?.all ?? []).filter((topic) => !due.some((d) => d.topic_name === topic.topic_name))

  return (
    <>
      <TopicPage topic="learning" metrics={['study']} empty="learning.sessions_empty" action={<AddButton onClick={() => setForm('session')}>{t('learning.btn_session')}</AddButton>}
        extras={() => (
          <>
            {reviews?.all?.length > 0 && (
              <Section title={t('learning.reviews')} note={t('learning.reviews_note')} action={due.length > 0 && <button type="button" onClick={() => setForm('review')} className="btn-solid">{t('learning.flash_btn')}</button>}>
                <Rows>
                  {due.map((topic) => <Row key={topic.topic_name} title={topic.topic_name} value={<span className="text-topic">{t('learning.due_now')}</span>} />)}
                  {later.map((topic) => <Row key={topic.topic_name} title={topic.topic_name} valueSub={dayName(topic.next_review_date)} />)}
                </Rows>
              </Section>
            )}
            {summary && (
              <Editable title={t('learning.goals_title')} action={<button type="button" onClick={() => setForm('goal')} className="btn-text">{t('ui.add')}</button>}>
                {summary.goals.length ? <Rows>{summary.goals.map((goal) => <Row key={goal.id} title={goal.description} record={{ id: goal.id, name: goal.description }} />)}</Rows>
                  : <p className="card px-4 py-4 text-dim">{t('learning.goals_empty_sub')}</p>}
              </Editable>
            )}
          </>
        )} />
      {form === 'review' && <Review topics={due} onClose={() => setForm(null)} />}
      {form === 'goal' && (
        <FormSheet topic="learning" title={t('learning.goal_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/learning/goal/{u}', v)}
          fields={[{ name: 'description', type: 'title', label: t('learning.goal_placeholder'), required: true }]} />
      )}
      {form === 'session' && (
        <FormSheet topic="learning" title={t('learning.session_form_title')} onClose={() => setForm(null)} onSave={(v) => change('POST', '/learning/session/{u}', v)} fields={[
          [{ name: 'topic', type: 'title', label: t('learning.session_placeholder') }],
          [{ name: 'duration_min', type: 'range', label: t('learning.session_duration'), min: 5, max: 180, step: 5, value: 30, say: (v) => words('study', v) }],
        ]} />
      )}
    </>
  )
}
