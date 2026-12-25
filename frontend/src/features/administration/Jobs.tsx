import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { fmtDate } from '@/shared/utilities/money'
import { Empty, Pagination } from '@/shared/components/Feedback'
import { useAdmin } from './useAdmin'
const states = { PENDING: 'Pending', FAILED: 'Failed', DELIVERED: 'Delivered' } as const
const failures = {
  SCORER_UNAVAILABLE: 'Scoring unavailable',
  WEBHOOK_UNAVAILABLE: 'Webhook unavailable',
  HANDLER_ERROR: 'Processing failed',
} as const
export function Jobs() {
  useTranslation()
  const [state, filter] = useState('FAILED')
  const [page, setPage] = useState(0)
  const query = new URLSearchParams({ offset: String(page * 25) })
  if (state) query.set('state', state)
  const { data, notice, save, busy } = useAdmin(useRead('/admin/jobs', {}, { query, interval: 10000 }))
  if (!data) return notice
  const active = data.workers.filter((w) => w.healthy).length
  return (
    <>
      {notice}
      <div className="grid grid-4">
        {Object.entries(states).map(([key, label]) => (
          <div key={key} className="card">
            <div className="kpi-label">{tr(label)}</div>
            <div className="kpi num">{data.counts[key] ?? 0}</div>
          </div>
        ))}
        <div className="card">
          <div className="kpi-label">{tr('Workers')}</div>
          <div className="kpi num">{active}</div>
        </div>
      </div>
      {!active && (
        <p role="alert" className="error">
          {tr('No active workers')}
        </p>
      )}
      {data.workers.map((w) => (
        <p key={w.worker_id}>
          <bdi>{w.worker_id.slice(0, 8)}</bdi> · {w.mode === 'redis' ? 'Redis' : tr('Database fallback')} ·{' '}
          {tr(w.healthy ? 'Healthy' : 'Stale')} · {tr('Last heartbeat')} {fmtDate(w.seen_at)}
        </p>
      ))}
      <div className="card">
        <label className="field">
          {tr('Job status')}
          <select
            value={state}
            onChange={(e) => {
              filter(e.target.value)
              setPage(0)
            }}
          >
            <option value="">{tr('All jobs')}</option>
            {Object.entries(states).map(([key, label]) => (
              <option key={key} value={key}>
                {tr(label)}
              </option>
            ))}
          </select>
        </label>
        {!data.items.length && <Empty />}
        {data.items.map((job) => (
          <article className="update" key={job.event_id}>
            <div>
              <strong>
                {job.kind} · {tr(states[job.state as keyof typeof states])}
              </strong>
              <div className="hint mono">{job.event_id}</div>
              {tr('Attempts')} {job.attempts} / 4 · {tr('Retries')} {job.retries}
              {job.state === 'PENDING' && (
                <span>
                  {' '}
                  · {tr('Due at')} {fmtDate(job.due_at)}
                </span>
              )}
              {job.failure && (
                <div>
                  {tr('Failure')} ·{' '}
                  {tr(failures[job.failure as keyof typeof failures] ?? 'Processing failed')}
                </div>
              )}
            </div>
            {job.state === 'FAILED' && (
              <button
                className="btn"
                disabled={busy}
                onClick={() =>
                  save(
                    'jobs/' + job.event_id + '/retry',
                    tr('Requeue this delivery using its original event ID?'),
                  )
                }
              >
                {tr('Retry job')}
              </button>
            )}
          </article>
        ))}
        <Pagination
          page={page}
          more={
            (page + 1) * 25 <
            (state ? (data.counts[state] ?? 0) : Object.values(data.counts).reduce((a, b) => a + b, 0))
          }
          onPage={setPage}
        />
      </div>
    </>
  )
}
