import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAnswer } from '../records'
import RecordForm from '../components/RecordForm'
import TopicPage from '../components/Topic'
import { AddButton, Section } from '../components/ui'

export default function Workout() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const program = useAnswer('/workout/summary/{u}')?.active_program
  const term = (word) => t(`workout.terms.${word}`, word)

  return (
    <>
      <TopicPage topic="workout" metrics={['workout']} empty="workout.history_empty" action={<AddButton onClick={() => setForm(true)}>{t('workout.btn_log')}</AddButton>}
        extras={() => (
          <Section title={t('workout.program_title')}>
            {program ? (
              <div className="card px-4 py-3.5">
                <p className="text-lg font-semibold">{program.name}</p>
                <p className="mt-0.5 text-dim">{[t('workout.days_per_week', { days: t('time.days', { count: program.days_per_week }) }), term(program.goal), term(program.level)].filter(Boolean).join(', ')}</p>
              </div>
            ) : <p className="card px-4 py-4 text-dim">{t('workout.program_empty_sub')}</p>}
          </Section>
        )} />
      {form && <RecordForm type="WorkoutSession" more={{ program_id: program?.id ?? '' }} onClose={() => setForm(false)} />}
    </>
  )
}
