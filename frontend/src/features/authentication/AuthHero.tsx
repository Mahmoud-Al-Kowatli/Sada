import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
export function AuthHero() {
  useTranslation()

  return (
    <aside className="auth-hero">
      <h2>
        {tr('Your bank, closer.')}
        <br />
        {tr('Your trust comes first.')}
      </h2>
      <p>{tr('Simple banking, clear transfers and a human voice in decisions that matter.')}</p>
      <div className="box">
        <strong>{tr('Layers of protection')}</strong>
        <ol>
          <li>{tr('01 Secure checks for sensitive actions')}</li>
          <li>{tr('02 Clear risk indicators')}</li>
          <li>{tr('03 Human review when needed')}</li>
        </ol>
      </div>
    </aside>
  )
}
