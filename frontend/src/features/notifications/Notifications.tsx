import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { Inbox } from './Inbox'
import { useAuth } from '@/app/AuthProvider'
export default function Notifications() {
  useTranslation()
  const { user } = useAuth()
  const [category, setCategory] = useState('')
  const [unread, setUnread] = useState(false)
  return (
    <>
      <h1>{tr('Notifications')}</h1>
      <div className="section-head">
        <label className="field">
          {tr('Category')}
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">{tr('All notifications')}</option>
            <option value="financial">{tr('Financial')}</option>
            <option value="support">{tr('Support')}</option>
            <option value="security">{tr('Security')}</option>
            {user?.permissions.includes('cases.view') && <option value="system">{tr('Operations')}</option>}
          </select>
        </label>
        <label>
          <input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} />{' '}
          {tr('Unread only')}
        </label>
      </div>
      <Inbox key={category + unread} category={category} unread={unread} />
    </>
  )
}
