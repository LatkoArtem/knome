import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { number, words } from '../format'
import { change } from '../records'
import { FormSheet } from '../components/Sheet'
import TopicPage from '../components/Topic'
import { AddButton } from '../components/ui'

/* One evening form for both pages: the sleep, the mood and the energy are one record */
export function Checkin({ topic, onClose }) {
  const { t } = useTranslation()
  const ten = (value) => `${number(value)} / 10`
  const rate = { type: 'range', min: 1, max: 10, step: 1, value: 7, say: ten }
  return (
    <FormSheet topic={topic} title={t('health.checkin_title')} onClose={onClose} onSave={(v) => change('POST', '/health-domain/checkin/{u}', v)} fields={[
      [{ name: 'sleep_hours', label: t('health.sleep_label'), type: 'range', min: 0, max: 12, step: 0.5, value: 7, say: (v) => words('sleep', v * 60) }],
      [{ ...rate, name: 'mood', label: t('health.mood_label') }, { ...rate, name: 'energy', label: t('health.energy_label') }],
      [{ name: 'notes', label: t('health.notes_label'), type: 'long', placeholder: t('health.notes_placeholder') }],
    ]} />
  )
}

export default function Health() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  return (
    <>
      <TopicPage topic="health" metrics={['mood', 'energy', 'calories']} empty="health.empty" action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>} />
      {form && <Checkin topic="health" onClose={() => setForm(false)} />}
    </>
  )
}
