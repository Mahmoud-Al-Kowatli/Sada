import { AccountSelect, useAccount } from '@/features/accounts/Selection'
import { useAuth } from '@/app/AuthProvider'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useRead } from '@/shared/api/queries'
import { Failure, Loading, Empty, Pagination } from '@/shared/components/Feedback'
import { fmtMoney, fmtDate } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
export function TransfersList() {
  useTranslation()

  const { user } = useAuth()
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(0)
  const [direction, setDirection] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const query = new URLSearchParams({ limit: '26', offset: String(page * 25) })
  if (direction) query.set('direction', direction)
  if (start) query.set('start', start)
  if (end) query.set('end', end)

  const { accounts, account: acc } = useAccount()
  const account = acc?.account_number
  const list = useRead(
    '/accounts/{account_id}/transfers',
    { account_id: acc?.account_id ?? '' },
    { query, enabled: !!acc },
  )
  if (accounts.error) return <Failure error={accounts.error} retry={accounts.refetch} />
  if (!acc) return accounts.isPending ? <Loading /> : <Empty />
  const rows = list.data ?? []
  const visible = rows
    .slice(0, 25)
    .filter((t) =>
      [t.reference, t.destination_name, t.source_name]
        .join(' ')
        .toLowerCase()
        .includes(filter.trim().toLowerCase()),
    )
  return (
    <>
      <div className="crumbs">{tr('Home / Transfers')}</div>
      <h1>{tr('Transfers')}</h1>
      <AccountSelect change={() => setPage(0)} />
      <p className="lead">{tr('Track each transfer by reference.')}</p>
      {user?.permissions.includes('transfers.create') && (
        <Link to="/transfers/new" className="btn">
          {tr('New internal transfer →')}
        </Link>
      )}
      <div className="card" style={{ marginTop: 24 }}>
        <div className="actions" style={{ flexWrap: 'wrap' }}>
          <label>
            {tr('Search this page by reference or name')}
            <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />
          </label>
          <label>
            {tr('Direction')}
            <select
              value={direction}
              onChange={(e) => {
                setPage(0)
                setDirection(e.target.value)
              }}
            >
              <option value="">{tr('All')}</option>
              <option value="incoming">{tr('Incoming')}</option>
              <option value="outgoing">{tr('Outgoing')}</option>
            </select>
          </label>
          <label>
            {tr('Start date')}
            <input
              type="date"
              value={start}
              max={end}
              onChange={(e) => {
                setPage(0)
                setStart(e.target.value)
              }}
            />
          </label>
          <label>
            {tr('End date')}
            <input
              type="date"
              value={end}
              min={start}
              onChange={(e) => {
                setPage(0)
                setEnd(e.target.value)
              }}
            />
          </label>
        </div>
        {list.error && <Failure error={list.error} retry={list.refetch} />}
        {list.isPending && <Loading />}
        <table>
          <thead>
            <tr>
              <th>{tr('Reference')}</th>
              <th>{tr('Recipient name')}</th>
              <th>{tr('Amount')}</th>
              <th>{tr('Status')}</th>
              <th>{tr('Date')}</th>
              <th>{tr('Note')}</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((t) => (
              <tr key={t.transfer_id}>
                <td className="mono">
                  <Link to={`/transfers/${t.transfer_id}`}>{t.reference}</Link>
                </td>
                <td>
                  {account === t.source_account_number
                    ? tr('To') + ' ' + t.destination_name
                    : tr('From') + ' ' + t.source_name}
                  <br />
                  <span className="hint mono">
                    {account === t.source_account_number
                      ? t.destination_account_number
                      : t.source_account_number}
                  </span>
                </td>
                <td className="num">{fmtMoney(t.amount)}</td>
                <td>
                  <Chip s={t.status} />
                  {t.case_reference && <div className="hint mono">{t.case_reference}</div>}
                </td>
                <td>{fmtDate(t.created_at)}</td>
                <td>{t.note}</td>
              </tr>
            ))}
            {list.isSuccess && !visible.length && (
              <tr>
                <td colSpan={6} className="hint">
                  {tr('No transfers yet.')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <Pagination page={page} more={rows.length > 25} onPage={setPage} busy={list.isFetching} />
      </div>
    </>
  )
}
