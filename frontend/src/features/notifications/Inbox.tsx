import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { tr } from '@/locales'
import { type Schema, api } from '@/shared/api/client'
import { useInvalidate, useRead } from '@/shared/api/queries'
import { Loading, Failure, Pagination } from '@/shared/components/Feedback'
import { fmtDate, fmtMoney } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'

const messages = {
  SENT: 'Outgoing transfer',
  RECEIVED: 'Incoming transfer',
  HELD: 'Transfer held for review',
  SETTLED: 'Outgoing transfer approved and completed',
  RELEASED: 'Transfer rejected and funds released',
  REVERSED: 'Transfer reversed',
  FROZEN: 'Account frozen',
  UNFROZEN: 'Account unfrozen',
  SUBMITTED: 'Support request submitted',
  UNDER_REVIEW: 'Support request under review',
  APPROVED: 'Support request approved',
  REJECTED: 'Support request rejected',
  LIMIT_CHANGED: 'Daily limit changed',
  CONTACT_CHANGED: 'Contact information changed',
  SIGNED_IN: 'New sign-in',
  PASSWORD_CHANGED: 'Password changed',
  PASSWORD_RESET: 'Password reset completed',
  MFA_ENABLED: 'Two-factor authentication enabled',
  MFA_DISABLED: 'Two-factor authentication disabled',
  SESSIONS_REVOKED: 'All sessions revoked',
  REFRESH_REUSE: 'Session reuse detected. Review your account security.',
  TRANSFER_REVIEW: 'Transfer needs review',
  SUPPORT_REVIEW: 'Sensitive request needs review',
  REQUEST_WAITING: 'Support request waiting',
  CALL_WAITING: 'Waiting support call',
  DISCREPANCY: 'Reconciliation discrepancy',
  JOB_FAILED: 'Background job failed',
  AI_UNAVAILABLE: 'AI assessment unavailable',
} as const
const statuses: Record<string, string> = {
  HELD: 'HELD',
  SENT: 'COMPLETED',
  SETTLED: 'COMPLETED',
  RECEIVED: 'COMPLETED',
  RELEASED: 'CANCELLED',
  REVERSED: 'REVERSED',
}
type Notice = Schema['Notice']
function target(n: Notice) {
  const id = n.resource_id
  const paths: Record<string, string> = {
    transfer: '/transfers/' + id,
    account: '/accounts/' + id + '/statement',
    ticket: '/support/' + id,
    case: '/review/' + id,
    calls: '/calls',
    assessment: '/review',
    reconciliation: '/reconciliation/' + id,
    delivery: '/admin/jobs',
  }
  return paths[n.resource_type] ?? '/profile'
}
function day(at: string, language: string) {
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(at) ? at : at + 'Z')
  return date.toLocaleDateString(language === 'ar' ? 'ar-u-ca-gregory' : 'en-GB', { dateStyle: 'long' })
}
export function Inbox({
  category = '',
  unread = false,
  mode = 'full',
  close,
}: {
  category?: string
  unread?: boolean
  mode?: 'full' | 'home' | 'menu'
  close?: () => void
}) {
  const { i18n } = useTranslation()
  const [cursors, setCursors] = useState<string[]>([])
  const cursor = cursors.at(-1)
  const full = mode === 'full'
  const query = new URLSearchParams({ limit: full ? '20' : mode === 'menu' ? '5' : '3' })
  if (category) query.set('category', category)
  if (unread) query.set('unread', 'true')
  if (cursor) query.set('cursor', cursor)
  const list = useRead('/notifications', {}, { query, fresh: 0 })
  const invalidate = useInvalidate()
  const action = useMutation({
    mutationFn: (n?: Notice) =>
      api(
        n
          ? '/notifications/' + n.notification_id + (n.read_at ? '/unread' : '/read')
          : '/notifications/read-all?through=' + list.data?.items[0].notification_id,
        { method: n ? 'PATCH' : 'POST' },
      ),
    onSuccess: async () => {
      if (unread) setCursors([])
      await invalidate('notifications')
    },
  })
  if (list.error) return <Failure error={list.error} retry={list.refetch} />
  if (!list.data) return <Loading />
  const { items, next_cursor } = list.data
  if (!items.length && mode === 'home') return null
  return (
    <section className={mode === 'menu' ? 'inbox' : 'card inbox'}>
      {mode === 'home' && <h2>{tr('Recent unread notifications')}</h2>}
      {mode !== 'home' && !cursor && !category && items.length > 0 && (
        <button
          className="btn secondary"
          disabled={action.isPending}
          onClick={() => action.mutate(undefined)}
        >
          {tr('Mark all as read')}
        </button>
      )}
      {action.error && <Failure error={action.error} />}
      {!items.length && <p>{tr('No notifications yet')}</p>}
      {items.map((n, i) => {
        const date = day(n.created_at, i18n.language)
        const label = messages[n.event_type as keyof typeof messages]
        return (
          <div key={n.notification_id}>
            {full && (!i || date !== day(items[i - 1].created_at, i18n.language)) && <h2>{date}</h2>}
            <article className={'update notice ' + (n.read_at ? '' : 'unread')}>
              <div className="notice-text">
                <Link
                  to={target(n)}
                  onClick={() => {
                    if (!n.read_at) action.mutate(n)
                    close?.()
                  }}
                >
                  {label ? tr(label) : tr('Notifications')}{' '}
                  {n.payload.reference && <bdi>{n.payload.reference}</bdi>}
                </Link>
                <div>
                  {n.priority === 'urgent' && <strong>{tr('Urgent')} · </strong>}
                  {n.payload.amount && <bdi>{fmtMoney(n.payload.amount, n.payload.currency)} · </bdi>}
                  <time className="hint" dateTime={n.created_at}>
                    {fmtDate(n.created_at)}
                  </time>
                </div>
              </div>
              {statuses[n.event_type] && <Chip s={statuses[n.event_type]} />}
              {mode !== 'home' && (
                <button
                  className="btn secondary"
                  disabled={action.isPending}
                  onClick={() => action.mutate(n)}
                >
                  {n.read_at ? tr('Mark as unread') : tr('Mark as read')}
                </button>
              )}
            </article>
          </div>
        )
      })}
      {full && (
        <Pagination
          page={cursors.length}
          more={!!next_cursor}
          onPage={(page) =>
            setCursors(page < cursors.length ? cursors.slice(0, -1) : [...cursors, next_cursor!])
          }
        />
      )}
    </section>
  )
}
