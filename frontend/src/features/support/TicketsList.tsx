import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useRead } from '@/shared/api/queries'
import { Failure, Loading, Pagination } from '@/shared/components/Feedback'
import { fmtDate } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
import { requestLabels } from '@/shared/utilities/labels'
export function TicketsList() {
  useTranslation()

  const [page, setPage] = useState(0)
  const list = useRead(
    '/tickets',
    {},
    {
      query: new URLSearchParams({ limit: '51', offset: String(page * 50) }),
      interval: (rows) => (rows?.some((t) => t.assessment_status === 'PENDING') ? 2500 : false),
    },
  )
  const rows = list.data ?? []
  return (
    <>
      <div className="crumbs">{tr('Home / Support tickets')}</div>
      <h1>{tr('Support tickets')}</h1>
      <p className="lead">{tr('Track your sensitive requests in one place.')}</p>
      <Link to="/support/new" className="btn">
        {tr('New sensitive support request')}
      </Link>
      <div className="card" style={{ marginTop: 24 }}>
        {list.error && <Failure error={list.error} retry={list.refetch} />}
        {list.isPending && <Loading />}
        <table>
          <thead>
            <tr>
              <th>{tr('Ticket number')}</th>
              <th>{tr('Request type')}</th>
              <th>{tr('Status')}</th>
              <th>{tr('Voice assessment')}</th>
              <th>{tr('Request date')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 50).map((t) => (
              <tr key={t.ticket_id}>
                <td className="mono">
                  <Link to={'/support/' + t.ticket_id}>{t.reference}</Link>
                </td>
                <td>{requestLabels[t.request_type] ?? t.request_type}</td>
                <td>
                  <Chip s={t.status} />
                  {t.case_reference && <div className="hint mono">{t.case_reference}</div>}
                </td>
                <td className="hint">{t.assessment_status ?? '—'}</td>
                <td>{fmtDate(t.created_at)}</td>
              </tr>
            ))}
            {list.isSuccess && !rows.length && (
              <tr>
                <td colSpan={5} className="hint">
                  {tr('No requests yet.')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <Pagination page={page} more={rows.length > 50} onPage={setPage} busy={list.isFetching} />
      </div>
      <div className="card soft" style={{ marginTop: 16 }}>
        <strong>{tr('Track each request by reference')}</strong>
        <p className="hint">
          {tr(
            'Submitted means your request has arrived. Under review means a specialist is checking the evidence before approving any change.',
          )}
        </p>
      </div>
    </>
  )
}
