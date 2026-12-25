import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Download } from 'lucide-react'
import { useAuth } from '@/app/AuthProvider'
import { AccountSelect, useAccount } from '@/features/accounts/Selection'
import { Empty, Failure, Loading, Pagination } from '@/shared/components/Feedback'
import { amountText, fmtMoney } from '@/shared/utilities/money'
import type { Account, Schema } from '@/shared/api/client'
import { tr } from '@/locales'
import { download, useStatement } from './useStatement'

const presets = {
  today: 'Today',
  week: 'Last 7 days',
  thirty: 'Last 30 days',
  month: 'This month',
  previous: 'Previous month',
  custom: 'Custom period',
} as const
const totals = {
  opening: 'Opening balance',
  credits: 'Total credits',
  debits: 'Total debits',
  closing: 'Closing balance',
} as const
const types = {
  TRANSFER: 'Transfer',
  REVERSAL: 'Reversal',
  DEPOSIT: 'Deposit',
  WITHDRAWAL: 'Withdrawal',
} as const
export default function Statements() {
  const { accountId } = useParams()
  const { account, accounts, select } = useAccount()
  const navigate = useNavigate()
  const active = accountId ? accounts.data?.find((a) => a.account_id === accountId) : account
  useEffect(() => {
    if (active && accountId) select(active.account_id)
  }, [active, accountId, select])
  if (accounts.error) return <Failure error={accounts.error} retry={accounts.refetch} />
  if (accounts.isPending) return <Loading />
  if (!active) return <Empty />
  return (
    <>
      <h1>{tr('Account statement')}</h1>
      <AccountSelect
        value={active}
        change={(id) => navigate('/accounts/' + id + '/statement', { replace: true })}
      />
      <Statement key={active.account_id} account={active} />
    </>
  )
}
function Statement({ account }: { account: Account }) {
  const { i18n } = useTranslation()
  const [preset, setPreset] = useState('thirty')
  const [direction, setDirection] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [filters, setFilters] = useState('preset=thirty')
  const [page, setPage] = useState(0)
  const [error, setError] = useState<Error>()
  const [busy, setBusy] = useState(false)
  const result = useStatement(account.account_id, filters, page)
  const doc = result.data
  async function save(format: 'csv' | 'pdf') {
    setBusy(true)
    setError(undefined)
    try {
      await download(account.account_id, filters, i18n.language, format)
    } catch (e) {
      setError(e as Error)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <form
        className="card section-head filters"
        onSubmit={(e) => {
          e.preventDefault()
          if (preset === 'custom' && start > end) {
            setError(new Error(tr('Check the date range.')))
            return
          }
          const query = new URLSearchParams(preset === 'custom' ? { start, end } : { preset })
          if (direction) query.set('direction', direction)
          setFilters(query.toString())
          setPage(0)
          setError(undefined)
        }}
      >
        <label className="field">
          {tr('Period')}
          <select value={preset} onChange={(e) => setPreset(e.target.value)}>
            {Object.entries(presets).map(([k, v]) => (
              <option key={k} value={k}>
                {tr(v)}
              </option>
            ))}
          </select>
        </label>
        {preset === 'custom' && (
          <>
            <label className="field">
              {tr('From')}
              <input required type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            </label>
            <label className="field">
              {tr('To date')}
              <input required type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
            </label>
          </>
        )}
        <label className="field">
          {tr('Direction')}
          <select value={direction} onChange={(e) => setDirection(e.target.value)}>
            <option value="">{tr('All movements')}</option>
            <option value="incoming">{tr('Incoming')}</option>
            <option value="outgoing">{tr('Outgoing')}</option>
          </select>
        </label>
        <button className="btn" disabled={busy}>
          {tr('Apply filters')}
        </button>
      </form>
      {error && <Failure error={error} />}
      {result.error ? (
        <Failure error={result.error} retry={result.refetch} />
      ) : !doc ? (
        <Loading />
      ) : (
        <>
          <div className="section-head">
            <bdi>
              {doc.start} — {doc.end} · {doc.timezone} · {doc.currency}
            </bdi>
            {(['pdf', 'csv'] as const).map((k) => (
              <button key={k} disabled={busy} className="btn secondary" onClick={() => save(k)}>
                <Download size={16} />
                {tr(k === 'pdf' ? 'Download PDF' : 'Download CSV')}
              </button>
            ))}
          </div>
          <div className="grid grid-4">
            {Object.entries(totals).map(([k, v]) => (
              <div className={k === 'closing' ? 'card primary' : 'card'} key={k}>
                <div className="kpi-label">{tr(v)}</div>
                <div className="kpi num">{amountText(doc[k as keyof typeof totals])}</div>
              </div>
            ))}
          </div>
          <p>
            {tr(
              'Balances include every posted entry in this period, even when filtered. Holds reduce available funds only.',
            )}
          </p>
          <p className="hint">
            {tr('Current available balance')}{' '}
            <bdi>{fmtMoney(account.available_balance, account.currency)}</bdi> · {tr('Frozen balance')}{' '}
            <bdi>{fmtMoney(account.frozen_balance, account.currency)}</bdi> · {tr('Opening basis')}{' '}
            {tr(doc.basis === 'OPENING' ? 'Original balance' : 'Migrated balance')}
          </p>
          <div className="card">
            <h2>
              {tr('Matching entries')}{' '}
              <bdi>
                {doc.count} / {doc.period_count}
              </bdi>{' '}
              {doc.direction && tr(doc.direction === 'incoming' ? 'Incoming' : 'Outgoing')}
            </h2>
            {doc.rows.length ? (
              <StatementTable doc={doc} />
            ) : (
              <p>{tr('No posted entries for these filters.')}</p>
            )}
            <Pagination page={page} onPage={setPage} more={(page + 1) * 25 < doc.count} />
          </div>
        </>
      )}
    </>
  )
}
function StatementTable({ doc }: { doc: Schema['StatementOut'] }) {
  const { user } = useAuth()
  const { i18n } = useTranslation()
  const date = new Intl.DateTimeFormat(i18n.language === 'ar' ? 'ar-u-ca-gregory-nu-latn' : 'en-GB', {
    dateStyle: 'medium',
    timeStyle: 'medium',
    timeZone: doc.timezone,
  })
  const labels = ['Date', 'Reference', 'Movement', 'Debit', 'Credit', 'Balance'] as const
  return (
    <div className="ledger-scroll" tabIndex={0} role="region" aria-label={tr('Matching entries')}>
      <table>
        <thead>
          <tr>
            {labels.map((label) => (
              <th scope="col" key={label}>
                {tr(label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {doc.rows.map((r, i) => {
            const debit = r.amount.startsWith('-')
            const ref = r.reference ?? r.ledger_tx_id
            const kind = types[r.type as keyof typeof types]
            return (
              <tr key={r.ledger_tx_id + i}>
                <td>{date.format(new Date(r.posted_at))}</td>
                <td className="mono">
                  {r.transfer_id && user?.permissions.includes('transfers.view_own') ? (
                    <Link to={'/transfers/' + r.transfer_id}>{ref}</Link>
                  ) : (
                    ref
                  )}
                </td>
                <td>{kind ? tr(kind) : r.type}</td>
                <td className="num">{debit ? amountText(r.amount.slice(1)) : '—'}</td>
                <td className="num">{debit ? '—' : amountText(r.amount)}</td>
                <td className="num">{amountText(r.balance)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
