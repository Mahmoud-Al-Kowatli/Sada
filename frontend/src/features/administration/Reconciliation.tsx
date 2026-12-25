import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { Failure, Loading, Pagination } from '@/shared/components/Feedback'
import { useState } from 'react'
export default function Reconciliation() {
  useTranslation()
  const { id = '' } = useParams()
  const [page, setPage] = useState(0)
  const result = useRead(
    '/admin/reconciliations/{run_id}',
    { run_id: id },
    { query: new URLSearchParams({ offset: String(page * 50) }) },
  )
  if (result.error) return <Failure error={result.error} retry={result.refetch} />
  if (!result.data) return <Loading />
  const { issues, run } = result.data
  return (
    <>
      <h1>{tr('Reconciliation')}</h1>
      <div className="card">
        <p>
          {tr('Accounts checked')} {run.accounts_checked} · {tr('Postings checked')} {run.postings_checked} ·{' '}
          {tr('Issues')} {run.issue_count}
        </p>
        {issues.map((item) => (
          <article className="update" key={item.issue_id}>
            <bdi>
              {item.code} · {item.entity_id}
            </bdi>
            <span>
              {tr('Expected')} {item.expected}
            </span>
            <span>
              {tr('Actual')} {item.actual}
            </span>
          </article>
        ))}
        <Pagination page={page} more={(page + 1) * 50 < run.issue_count} onPage={setPage} />
      </div>
    </>
  )
}
