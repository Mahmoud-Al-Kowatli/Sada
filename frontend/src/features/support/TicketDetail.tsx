import { useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { Failure, Loading } from '@/shared/components/Feedback'
import { Chip } from '@/shared/components/Chip'
import { fmtDate } from '@/shared/utilities/money'
import { requestLabels } from '@/shared/utilities/labels'
export default function TicketDetail() {
  useTranslation()
  const { id = '' } = useParams()
  const result = useRead('/tickets/{ticket_id}', { ticket_id: id }, { fresh: 0 })
  if (result.error) return <Failure error={result.error} retry={result.refetch} />
  const t = result.data
  if (!t) return <Loading />
  return (
    <>
      <h1>{tr('Request details')}</h1>
      <article className="card">
        <h2>
          {requestLabels[t.request_type]} · <bdi>{t.reference}</bdi>
        </h2>
        <Chip s={t.status} /> <time>{fmtDate(t.created_at)}</time>
        <p dir="auto">{t.description}</p>
      </article>
    </>
  )
}
