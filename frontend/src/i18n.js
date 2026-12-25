import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import { useStore } from './store'
import ua from './locales/ua.json'
import en from './locales/en.json'

i18n.use(initReactI18next).init({
  resources: {
    ua: { translation: ua },
    en: { translation: en },
  },
  lng: useStore.getState().language, // from the start: a later change does not reach components that are mounting
  fallbackLng: 'ua',
  interpolation: { escapeValue: false },
})

/* The database keeps category keys in Ukrainian, the English interface translates them */
export const catName = (t, category) => t(`categories.${category}`, category)

export default i18n
