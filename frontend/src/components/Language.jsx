import { useStore } from '../store'

export default function Language({ className = '' }) {
  const language = useStore((s) => s.language)
  const setLanguage = useStore((s) => s.setLanguage)
  return (
    <button onClick={() => setLanguage(language === 'ua' ? 'en' : 'ua')} className={`btn-ghost ${className}`}
      lang={language === 'ua' ? 'en' : 'uk'}>
      {language === 'ua' ? 'English' : 'Українська'}
    </button>
  )
}
