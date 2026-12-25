import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import ar from './ar.json'
import en from './en.json'
function preferred() {
  try {
    return localStorage.getItem('sada.language') === 'en' ? 'en' : 'ar'
  } catch {
    return 'ar'
  }
}
i18n.on('languageChanged', (language) => {
  document.title = language === 'ar' ? 'صدى · منصة مصرفية رقمية' : 'SADA · Digital banking'
  document.documentElement.lang = language
  document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr'
  try {
    localStorage.setItem('sada.language', language)
  } catch {
    /* memory only */
  }
})
void i18n.use(initReactI18next).init({
  resources: { ar: { translation: ar }, en: { translation: en } },
  lng: preferred(),
  fallbackLng: 'ar',
  initImmediate: false,
  keySeparator: false,
  nsSeparator: false,
  interpolation: { escapeValue: false },
})
export const tr = (key: keyof typeof ar) => i18n.t(key)
export default i18n
