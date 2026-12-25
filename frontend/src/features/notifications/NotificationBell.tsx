import { Bell, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import * as Dialog from '@radix-ui/react-dialog'
import { Link } from 'react-router-dom'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { useNotificationStream } from './useNotificationStream'
import { Inbox } from './Inbox'
export default function NotificationBell() {
  useTranslation()
  useNotificationStream()
  const { data } = useRead('/notifications/unread-count', {})
  const [open, setOpen] = useState(false)
  const count = data?.count ?? 0
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger
        className="bell"
        aria-label={tr('Recent notifications') + ' ' + (count > 99 ? '99+' : count)}
      >
        <Bell size={21} />
        <span aria-live="polite">{!!count && <b>{count > 99 ? '99+' : count}</b>}</span>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content className="card modal inbox-menu" aria-describedby={undefined}>
          <div className="section-head">
            <Dialog.Title>{tr('Recent notifications')}</Dialog.Title>
            <Dialog.Close aria-label={tr('Close')} className="btn secondary">
              <X size={16} />
            </Dialog.Close>
          </div>
          <Inbox mode="menu" close={() => setOpen(false)} />
          <Link className="btn block" to="/notifications" onClick={() => setOpen(false)}>
            {tr('View all notifications')}
          </Link>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
