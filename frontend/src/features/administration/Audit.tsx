import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { useRead } from '@/shared/api/queries'
import { fmtDate } from '@/shared/utilities/money'
import { useAdmin } from './useAdmin'
export function Audit() {
  useTranslation()

  const { data = [], notice } = useAdmin(
    useRead('/admin/audit', {}, { query: new URLSearchParams({ limit: '500' }) }),
  )
  const [filter, setFilter] = useState(''),
    [event, setEvent] = useState('')
  const rows = data.filter(
    (r) =>
      (!event || r.event_type === event) &&
      [r.actor_name, r.entity_type, r.entity_id, r.event_details]
        .join(' ')
        .toLowerCase()
        .includes(filter.toLowerCase()),
  )
  return (
    <div className="card">
      {notice}
      <div className="grid grid-2">
        <label className="field">
          {tr('Search the latest 500 actions')}
          <input type="search" onChange={(e) => setFilter(e.target.value)} />
        </label>
        <label className="field">
          {tr('Event type')}
          <select onChange={(e) => setEvent(e.target.value)}>
            <option value="">{tr('All events')}</option>
            {Array.from(new Set(data.map((r) => r.event_type))).map((e) => (
              <option key={e}>{e}</option>
            ))}
          </select>
        </label>
      </div>
      <table>
        <thead>
          <tr>
            <th>{tr('Time')}</th>
            <th>{tr('Actor')}</th>
            <th>{tr('Event')}</th>
            <th>{tr('Details')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.audit_id}>
              <td>{fmtDate(r.created_at)}</td>
              <td>{r.actor_name ?? tr('System')}</td>
              <td>{r.event_type}</td>
              <td>
                <details>
                  <summary>{r.entity_type}</summary>
                  <bdi>{r.entity_id}</bdi>
                  <p dir="auto">{r.event_details}</p>
                </details>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>{tr('No results')}</p>}
    </div>
  )
}
