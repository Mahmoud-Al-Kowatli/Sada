import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
export function Chip({ s }: { s: string }) {
  useTranslation()

  const ar: Record<string, string> = {
    ASSESSING: tr('Assessing'),
    REVERSED: tr('Reversal posted'),
    COMPLETED: tr('Completed'),
    HELD: tr('Held'),
    CANCELLED: tr('Cancelled'),
    PENDING_REVIEW: tr('Under review'),
    SUBMITTED: tr('Submitted'),
    APPROVED: tr('Approved'),
    REJECTED: tr('Rejected'),
    OPEN: tr('Open'),
    IN_REVIEW: tr('Under review'),
    ACCEPTED: tr('Accepted'),
    UNAVAILABLE: tr('Unavailable'),
  }
  return (
    <span className={`chip ${s}`}>
      {s} · {ar[s] ?? s}
    </span>
  )
}
