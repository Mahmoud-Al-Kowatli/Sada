import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { Link } from 'react-router-dom'
import { type Transfer } from '@/shared/api/client'
import { fmtMoney, fmtDate } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
import { ruleLabels } from '@/shared/utilities/labels'
export function Outcome({ status, t }: { status: number; t: Transfer }) {
  useTranslation()

  const held = status === 202
  return (
    <div className="card result" style={{ maxWidth: 640, margin: '40px auto' }}>
      <Chip s={t.status} />
      <h1 style={{ marginTop: 12 }}>{held ? tr('Transfer under review') : tr('Transfer successful')}</h1>
      <div className="hint">{tr('Reference number')}</div>
      <div className="ref mono">{t.reference}</div>
      <p>
        <strong className="num">{fmtMoney(t.amount)}</strong> {tr('To')} {t.destination_name}{' '}
        <span className="mono hint">{t.destination_account_number}</span>
      </p>
      {held ? (
        <div className="card warn" style={{ textAlign: 'start' }}>
          <strong>{tr('What happens next?')}</strong>
          <p>{tr('Funds are reserved pending a specialist review. Follow the decision in notifications.')}</p>
          <p className="hint">
            {tr('Indicators')} {t.triggered_rules.map((r) => ruleLabels[r] ?? r).join(tr(',') + ' ')}{' '}
            {tr('· Current status')} <span className="mono">{t.case_reference}</span>
          </p>
        </div>
      ) : (
        <p className="hint">
          {tr('The transfer was posted and your balance updated.')}{' '}
          {t.completed_at && fmtDate(t.completed_at)}
        </p>
      )}
      <div className="actions" style={{ justifyContent: 'center' }}>
        <Link className="btn secondary" to={`/transfers/${t.transfer_id}`}>
          {tr('Transfer details')}
        </Link>
        <Link className="btn" to="/transfers">
          {tr('View transfers')}
        </Link>
        <Link className="btn secondary" to="/">
          {tr('Back to home')}
        </Link>
      </div>
    </div>
  )
}
