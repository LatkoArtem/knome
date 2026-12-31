import { useTranslation } from 'react-i18next'
import { TOPICS } from '../topics'
import { Page, Row, Rows } from '../components/ui'

const GROUPS = [['sleep', 'learning', 'workout'], ['goals', 'journal', 'contacts', 'career'], ['subscriptions', 'networth', 'home', 'trips'], ['overview', 'settings']]

export default function More() {
  const { t } = useTranslation()
  return (
    <Page topic="more" title={t('nav.more')}>
      <div className="grid lg:grid-cols-2 gap-5 lg:gap-6 items-start">
        {GROUPS.map((group) => (
          <Rows key={group[0]} className={group[0] === 'sleep' ? 'lg:order-1' : ''}>
            {group.map((topic) => <Row key={topic} topic={topic} to={TOPICS[topic].to} title={<span className="font-medium">{t(`nav.${topic}`)}</span>} sub={t(`more.${topic}`)} />)}
          </Rows>
        ))}
      </div>
    </Page>
  )
}
