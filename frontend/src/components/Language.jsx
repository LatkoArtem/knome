import { useStore } from '../store'

export default function Language({ className = 'btn-text font-medium', children }) {
  const language = useStore((s) => s.language)
  const setLanguage = useStore((s) => s.setLanguage)
  return (
    <button type="button" onClick={() => setLanguage(language === 'ua' ? 'en' : 'ua')} className={className} lang={language === 'ua' ? 'en' : 'uk'}>
      {children}{language === 'ua' ? 'English' : 'Українська'}
    </button>
  )
}
