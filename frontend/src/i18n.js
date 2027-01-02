import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import { useStore } from './store/index.js'
import ua from './locales/ua.json' with { type: 'json' }
import en from './locales/en.json' with { type: 'json' }

/* The store and the server say "ua". The plural forms and the dates need the real code of the language */
export const code = (language) => (language === 'ua' ? 'uk' : 'en')

i18n.use(initReactI18next).init({
  resources: {
    uk: { translation: ua },
    en: { translation: en },
  },
  lng: code(useStore.getState().language), // from the start: a later change does not reach components that are mounting
  fallbackLng: 'uk',
  interpolation: { escapeValue: false },
})

/* The database keeps category keys in Ukrainian, the English interface translates them */
export const catName = (t, category) => t(`categories.${category}`, category)

export default i18n
