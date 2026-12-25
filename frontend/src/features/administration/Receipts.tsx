import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { fmtDate } from '@/shared/utilities/money'
import { useAdmin } from './useAdmin'
export function Receipts() {
  useTranslation()

  const { data, notice } = useAdmin(useRead('/admin/receipts', {}, {}))
  return (
    <div className="card">
      {notice}
      <p>{tr('The latest 100 events with signatures verified by the simulator. Reload to refresh.')}</p>
      <table>
        <thead>
          <tr>
            <th>{tr('Received')}</th>
            <th>{tr('Event')}</th>
            <th>{tr('Event ID')}</th>
            <th>{tr('Record ID')}</th>
          </tr>
        </thead>
        <tbody>
          {data?.map((e) => (
            <tr key={e.event_id}>
              <td>{fmtDate(e.received_at)}</td>
              <td>{e.kind}</td>
              <td>{e.event_id}</td>
              <td>{e.subject_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {data?.length === 0 && tr('No events yet')}
    </div>
  )
}
