import { AccountSelect } from '@/features/accounts/Selection'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { Link } from 'react-router-dom'
import { Failure, Loading, Empty } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { fmtMoney, fmtDate, remaining, amountText } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
import { requestLabels } from '@/shared/utilities/labels'
import { Inbox } from '@/features/notifications/Inbox'
import { useOverview } from '@/features/accounts/useOverview'
export function Home() {
  useTranslation()

  const { user } = useAuth()
  const { account, transfers, tickets, error, loading, retry } = useOverview()
  if (error) return <Failure error={error} retry={retry} />
  if (loading) return <Loading />
  if (!account) return <Empty />
  const acc = account
  const hour = new Date().getHours()
  const greet = hour < 12 ? tr('Good morning') : tr('Good evening')

  return (
    <>
      <div className="crumbs">{tr('Home / Overview')}</div>
      <h1>
        {greet}
        {tr(',')} {user?.full_name.split(' ')[0]}
      </h1>
      <p className="lead">{tr('Manage your money in one place.')}</p>

      <div className="section-head">
        <AccountSelect />
        {user?.permissions.includes('beneficiaries.manage') && (
          <Link className="btn secondary" to="/beneficiaries">
            {tr('Beneficiaries')}
          </Link>
        )}
        <Link className="btn secondary" to="/statements">
          {tr('Account statement')}
        </Link>
      </div>
      <div className="grid grid-4">
        <div className="card primary">
          <div className="kpi-label">{tr('Available balance')}</div>
          <div className="kpi num">{amountText(acc.available_balance)}</div>
          <div className="kpi-sub">{tr('Saudi riyals')}</div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Frozen balance ⓘ')}</div>
          <div className="kpi num">{amountText(acc.frozen_balance)}</div>
          <div className="kpi-sub">{tr('Reserved for a transfer under review')}</div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Daily transfer limit')}</div>
          <div className="kpi num">
            {amountText(acc.daily_used)} / {amountText(acc.daily_limit)}
          </div>
          <div className="kpi-sub">
            {tr('Remaining today')} {fmtMoney(remaining(acc.daily_limit, acc.daily_used))}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Account number')}</div>
          <div className="kpi num" style={{ fontSize: 20 }}>
            {acc.account_number.replace(/(\d{4})(?=\d)/g, '$1 ')}
          </div>
          <div className="kpi-sub">
            {tr('Current account ·')} {acc.currency}
          </div>
        </div>
      </div>

      <div className="actions" style={{ justifyContent: 'flex-start' }}>
        {user?.permissions.includes('transfers.create') && (
          <Link className="btn" to="/transfers/new">
            {tr('New internal transfer →')}
          </Link>
        )}
        {user?.permissions.includes('tickets.manage') && (
          <Link className="btn secondary" to="/support/new">
            {tr('Sensitive support request')}
          </Link>
        )}
        <span className="hint" style={{ alignSelf: 'center' }}>
          {tr('We verify sensitive actions to protect your account.')}
        </span>
      </div>

      <div className="card" style={{ marginTop: 24 }}>
        <h3>{tr('Recent transfers and support requests')}</h3>
        <table>
          <thead>
            <tr>
              <th>{tr('Transaction / Reference')}</th>
              <th>{tr('Recipient or request type')}</th>
              <th>{tr('Amount')}</th>
              <th>{tr('Status')}</th>
              <th>{tr('Date')}</th>
            </tr>
          </thead>
          <tbody>
            {[
              ...transfers.map((t) => ({
                k: t.reference,
                who:
                  t.source_account_number === acc.account_number
                    ? tr('To') + ' ' + (t.destination_name ?? t.destination_account_number)
                    : tr('From') + ' ' + t.source_name,
                amt: fmtMoney(t.amount),
                st: t.status,
                at: t.created_at,
                link: '/transfers/' + t.transfer_id,
              })),
              ...tickets.map((t) => ({
                k: t.reference,
                who: requestLabels[t.request_type] ?? t.request_type,
                amt: '—',
                st: t.status,
                at: t.created_at,
                link: '/support/' + t.ticket_id,
              })),
            ]
              .sort((a, b) => b.at.localeCompare(a.at))
              .slice(0, 8)
              .map((r) => (
                <tr key={r.k}>
                  <td>
                    <Link to={r.link} className="mono">
                      {r.k}
                    </Link>
                  </td>
                  <td>{r.who}</td>
                  <td className="num">{r.amt}</td>
                  <td>
                    <Chip s={r.st} />
                  </td>
                  <td>{fmtDate(r.at)}</td>
                </tr>
              ))}
            {!transfers.length && !tickets.length && (
              <tr>
                <td colSpan={5} className="hint">
                  {tr('No activity yet.')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <Inbox mode="home" unread />
    </>
  )
}
