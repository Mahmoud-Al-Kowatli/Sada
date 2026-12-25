import { useTranslation } from 'react-i18next'
import { Languages } from 'lucide-react'
export function Language() {
  const { i18n } = useTranslation()
  const ar = i18n.language === 'ar'
  return (
    <button
      className="language"
      type="button"
      lang={ar ? 'en' : 'ar'}
      onClick={() => void i18n.changeLanguage(ar ? 'en' : 'ar')}
    >
      <Languages aria-hidden size={17} />
      {ar ? 'English' : 'العربية'}
    </button>
  )
}
