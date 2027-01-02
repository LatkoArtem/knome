import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useChoice } from '../records'
import RecordForm from '../components/RecordForm'
import TopicPage from '../components/Topic'
import { AddButton } from '../components/ui'

export default function Health() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  const [metric] = useChoice('health.metric', 'mood') // the button adds what the chart shows
  return (
    <>
      <TopicPage topic="health" metrics={['mood', 'energy', 'calories']} empty="health.empty" action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>} />
      {form && <RecordForm type={metric === 'calories' ? 'FoodEntry' : 'CheckIn'} topic="health" onClose={() => setForm(false)} />}
    </>
  )
}
