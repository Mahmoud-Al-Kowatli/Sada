import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type Ticket, type Schema } from '@/shared/api/client'
import { useRead, useInvalidate } from '@/shared/api/queries'
import { Failure, Loading, Pagination } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { Chip } from '@/shared/components/Chip'
import { ruleLabels, requestLabels } from '@/shared/utilities/labels'
export function ReviewQueue() {
  useTranslation()

  const nav = useNavigate()
  const [page, setPage] = useState(0)
  const [pending, setPending] = useState(0)
  const { user } = useAuth()
  const invalidate = useInvalidate()
  const pageOptions = (n: number) => ({
    interval: 15000,
    query: new URLSearchParams({ limit: '51', offset: String(n * 50) }),
  })
  const cases = useRead('/cases', {}, pageOptions(page))
  const tickets = useRead('/cases/submitted', {}, pageOptions(pending))
  const totals = useRead('/admin/stats', {}, { interval: 15000 })
  const rows = cases.data ?? [],
    submitted = tickets.data ?? [],
    stats: Record<string, number> = totals.data ?? {}
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function take(ticket: Ticket) {
    setBusy(true)
    try {
      const { data } = await api<Schema['CaseSummaryOut']>(
        '/cases/submitted/' + ticket.ticket_id + '/claim',
        {
          method: 'POST',
        },
      )
      void invalidate('cases', 'admin')
      nav('/review/' + data.case_id)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <div className="crumbs">{tr('Operations / Review queue')}</div>
      <h1>{tr('Review each case in context')}</h1>
      <p className="lead">{tr('Prioritize cases, review evidence and document your decision.')}</p>
      {[cases, tickets, totals].map((r, i) =>
        r.error ? <Failure key={i} error={r.error} retry={r.refetch} /> : null,
      )}
      {cases.isPending && <Loading />}
      {error && <p className="error">{error}</p>}
      {(pending > 0 || submitted.length > 0) && (
        <div className="card">
          <h3>{tr('Submitted support requests')}</h3>
          {submitted.slice(0, 50).map((t) => (
            <div key={t.ticket_id} className="update">
              <bdi>{t.reference}</bdi>
              {requestLabels[t.request_type]}
              <button
                className="btn secondary"
                disabled={busy || !user?.permissions.includes('cases.claim')}
                onClick={() => take(t)}
              >
                {tr('Claim request')}
              </button>
            </div>
          ))}
          <Pagination page={pending} onPage={setPending} more={submitted.length > 50} />
        </div>
      )}
      <div className="grid grid-4">
        <div className="card">
          <div className="kpi-label">{tr('Open cases')}</div>
          <div className="kpi num" style={{ color: 'var(--amber)' }}>
            {stats.open_cases ?? '–'}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Under review')}</div>
          <div className="kpi num" style={{ color: 'var(--royal)' }}>
            {stats.in_review ?? '–'}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Accepted today')}</div>
          <div className="kpi num" style={{ color: 'var(--emerald)' }}>
            {stats.accepted_today ?? '–'}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">{tr('Rejected today')}</div>
          <div className="kpi num" style={{ color: 'var(--crimson)' }}>
            {stats.rejected_today ?? '–'}
          </div>
        </div>
      </div>
      <div className="card" style={{ marginTop: 24 }}>
        <table>
          <thead>
            <tr>
              <th>{tr('Case / Subject')}</th>
              <th>{tr('Account holder')}</th>
              <th>{tr('Risk rules')}</th>
              <th>{tr('Audio indicator')}</th>
              <th>{tr('Review status')}</th>
              <th>{tr('Action')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 50).map((c) => (
              <tr key={c.case_id}>
                <td>
                  <span className="mono">{c.reference}</span>
                  <div className="hint">
                    {c.subject_type === 'TRANSFER' ? tr('Transfer') : tr('Support')} ·{' '}
                    <span className="mono">{c.subject_reference}</span>
                  </div>
                </td>
                <td>{c.customer_name}</td>
                <td className="hint">
                  {c.triggered_rules.map((r) => ruleLabels[r] ?? r).join(' · ') || '—'}
                </td>
                <td>
                  {c.spoof_score ? (
                    <span
                      className={`chip ${c.triggered_rules.some((r) => r.startsWith('AUDIO_')) ? 'REJECTED' : 'COMPLETED'}`}
                    >
                      {Number(c.spoof_score).toFixed(2)}
                    </span>
                  ) : (
                    <span className="chip UNAVAILABLE">{c.assessment_status ?? tr('Not applicable')}</span>
                  )}
                </td>
                <td>
                  <Chip s={c.status} />
                </td>
                <td>
                  <Link className="btn secondary" to={`/review/${c.case_id}`}>
                    {c.status === 'OPEN' ? tr('Claim and review') : tr('View case')}
                  </Link>
                </td>
              </tr>
            ))}
            {!rows.length && (
              <tr>
                <td colSpan={6} className="hint">
                  {tr('No cases.')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <Pagination page={page} onPage={setPage} more={rows.length > 50} />
      </div>
      <div className="card soft" style={{ marginTop: 16 }}>
        <strong>{tr('The audio indicator alone cannot determine the outcome')}</strong>
        <p className="hint">
          {tr(
            'An unavailable assessment does not imply fraud. Banking rules stay active and a reviewer decides after examining the evidence.',
          )}
        </p>
      </div>
    </>
  )
}
