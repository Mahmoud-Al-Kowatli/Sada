import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { useAuth } from '@/app/AuthProvider'
import { fmtMoney, fmtDate } from '@/shared/utilities/money'
import { useAdmin } from './useAdmin'
export function Ledger() {
  useTranslation()

  const {
    data = [],
    notice,
    busy,
    save,
  } = useAdmin(useRead('/admin/ledger', {}, { query: new URLSearchParams({ limit: '500' }) }))
  const { user } = useAuth()
  const reversed = new Set(data.map((t) => t.reversal_of_id))
  return (
    <div className="card">
      {notice}
      <p className="hint">
        {tr('The latest 500 entries. A reversal posts an offsetting entry and preserves the original.')}
      </p>
      <table>
        <thead>
          <tr>
            <th>{tr('Entry')}</th>
            <th>{tr('Posting')}</th>
            <th>{tr('Action')}</th>
          </tr>
        </thead>
        <tbody>
          {data.map((t) => (
            <tr key={t.ledger_tx_id}>
              <td>
                {t.transaction_type} · {fmtDate(t.posted_at)}
                <div className="hint mono">{t.ledger_tx_id}</div>
                {t.reversal_of_id && (
                  <>
                    {tr('Reverses')} <bdi>{t.reversal_of_id}</bdi>
                  </>
                )}
              </td>
              <td>
                {t.entries.map((e, i) => (
                  <div key={i}>
                    {e.entry_type === 'DEBIT' ? tr('Debit') : tr('Credit')}{' '}
                    <strong>{fmtMoney(e.amount)}</strong>
                    <div className="hint mono">{e.account_id}</div>
                  </div>
                ))}
              </td>
              <td>
                {reversed.has(t.ledger_tx_id)
                  ? tr('Reversed')
                  : user?.permissions.includes('ledger.reverse') &&
                    !t.reversal_of_id &&
                    t.status === 'POSTED' && (
                      <button
                        className="btn reject"
                        disabled={busy}
                        onClick={() =>
                          save(
                            'ledger/' + t.ledger_tx_id + '/reverse',
                            tr('Reverse entry') +
                              ' ' +
                              t.ledger_tx_id +
                              ' ' +
                              tr('and return the funds?') +
                              ' · ' +
                              t.entries
                                .map((e) => [e.account_id, e.entry_type, fmtMoney(e.amount)].join(' '))
                                .join(' · '),
                          )
                        }
                      >
                        {tr('Reverse posting')}
                      </button>
                    )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!data.length && <p>{tr('No entries')}</p>}
    </div>
  )
}
