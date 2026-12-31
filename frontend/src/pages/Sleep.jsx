import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import TopicPage from '../components/Topic'
import { AddButton } from '../components/ui'
import { Checkin } from './Health'

export default function Sleep() {
  const { t } = useTranslation()
  const [form, setForm] = useState(false)
  return (
    <>
      <TopicPage topic="sleep" metrics={['sleep']} empty="health.empty" action={<AddButton onClick={() => setForm(true)}>{t('ui.add')}</AddButton>} />
      {form && <Checkin topic="sleep" onClose={() => setForm(false)} />}
    </>
  )
}
