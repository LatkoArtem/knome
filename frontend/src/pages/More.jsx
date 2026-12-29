import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { REST } from '../components/Nav'

export default function More() {
  const { t } = useTranslation()
  return (
    <div className="page">
      <h1 className="page-title mb-6">{t('nav.more')}</h1>
      <ul className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
        {REST.map(({ to, key, Icon }) => (
          <li key={to}>
            <Link to={to} className="card flex items-start gap-4 p-4 h-full hover:border-blue-500 transition-colors">
              <Icon className="w-5 h-5 mt-0.5 shrink-0 text-blue-400" />
              <span>
                <span className="block font-semibold text-zinc-100">{t(`nav.${key}`)}</span>
                <span className="block text-sm text-zinc-500">{t(`more.${key}`)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
