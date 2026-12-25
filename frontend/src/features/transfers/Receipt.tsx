import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { Link, useParams } from 'react-router-dom'
import { useRead } from '@/shared/api/queries'
import { Failure } from '@/shared/components/Feedback'
import { fmtMoney, fmtDate } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
export function Receipt() {
  const { id } = useParams()
  const read = useRead('/transfers/{transfer_id}', { transfer_id: id ?? '' }, { fresh: 0 })
  const { i18n } = useTranslation()
  const messages: Record<string, string> = {
    HELD: tr('Funds are reserved pending review.'),
    CANCELLED: tr('Transfer declined. Funds are available again.'),
    REVERSED: tr('Reversal posted. Funds returned to the source account.'),
    COMPLETED: tr('Transfer posted.'),
  }
  const record = read.data
  const t = record?.transfer
  return (
    <>
      <Link to="/transfers">{tr('Transfers')}</Link>
      <h1>{tr('Transfer details')}</h1>
      {read.error ? (
        <Failure error={read.error} retry={read.refetch} />
      ) : t && record ? (
        <section className="card" style={{ overflowWrap: 'anywhere' }}>
          <Chip s={t.status} />
          <h2 className="mono">{t.reference}</h2>
          <strong className="num">{fmtMoney(t.amount)}</strong>
          <p>{i18n.language === 'ar' ? record.explanation : (messages[t.status] ?? t.status)}</p>
          <p>
            {tr('From')} {t.source_name} · <bdi>{t.source_account_number}</bdi>
          </p>
          <p>
            {tr('To')} {t.destination_name} · <bdi>{t.destination_account_number}</bdi>
          </p>
          <p>
            {tr('Requested ·')} {fmtDate(t.created_at)}
          </p>
          {t.completed_at && (
            <p>
              {tr('Executed ·')} {fmtDate(t.completed_at)}
            </p>
          )}
          {t.note && <p>{t.note}</p>}
          {t.case_reference && (
            <p>
              {tr('Review reference ·')} <bdi>{t.case_reference}</bdi>
            </p>
          )}
          {record.posting && (
            <p>
              {tr('Posting ID ·')} <bdi>{record.posting}</bdi>
            </p>
          )}
          {record.reversal && (
            <p>
              {tr('Reversal ·')} <bdi>{record.reversal}</bdi>
            </p>
          )}
        </section>
      ) : (
        <p>{tr('Loading transfer…')}</p>
      )}
    </>
  )
}
