import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { words } from '../format'
import { change, useAnswer } from '../records'
import { FormSheet } from '../components/Sheet'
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
                <p className="mt-0.5 text-dim">{[t('workout.days_per_week', { n: program.days_per_week }), term(program.goal), term(program.level)].filter(Boolean).join(', ')}</p>
              </div>
            ) : <p className="card px-4 py-4 text-dim">{t('workout.program_empty_sub')}</p>}
          </Section>
        )} />
      {form && (
        <FormSheet topic="workout" title={t('workout.form_title')} onClose={() => setForm(false)}
          onSave={({ exercises, ...v }) => change('POST', '/workout/session/{u}', { ...v, program_id: program?.id ?? '', exercises: exercises.split('\n').map((name) => name.trim()).filter(Boolean).map((name) => ({ name })) })}
          fields={[
            [
              { name: 'duration', type: 'range', label: t('workout.duration_label'), min: 5, max: 180, step: 5, value: 45, say: (v) => words('workout', v) },
              { name: 'rating', type: 'range', label: t('workout.rating_label'), min: 0, max: 5, step: 1, value: 0, say: (v) => (v ? `${v} / 5` : t('workout.no_rating')) },
            ],
            [
              { name: 'exercises', type: 'long', label: t('workout.exercises_label'), placeholder: t('workout.exercises_placeholder') },
              { name: 'notes', type: 'long', rows: 2, label: t('workout.notes_label'), placeholder: t('workout.notes_placeholder') },
            ],
          ]} />
      )}
    </>
  )
}
