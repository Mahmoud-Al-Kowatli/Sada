import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ApiError, api, request } from '@/shared/api/client'
import { useRead, useInvalidate, useCommand } from '@/shared/api/queries'
import { useFields } from '@/shared/hooks/forms'
import { Failure, Loading } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { fmtMoney, fmtDate } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
import { useConfirm } from '@/shared/components/Dialog'
import { ruleLabels, requestLabels } from '@/shared/utilities/labels'
import { decision as decisionRule } from '@/shared/validation/forms'
export function CaseReview() {
  const { id } = useParams()
  return <Details key={id} />
}
function Details() {
  useTranslation()

  const { id } = useParams()
  const { user } = useAuth()
  const nav = useNavigate()
  const details = useRead('/cases/{case_id}', { case_id: id ?? '' }, { fresh: 0 })
  const c = details.data
  const confirm = useConfirm()
  const invalidate = useInvalidate()
  const submitDecision = useCommand('/cases/{case_id}/decision', [
    'cases',
    'admin',
    'accounts',
    'tickets',
    'transfers',
  ])
  const form = useFields(decisionRule, { rationale: '' })
  const rationale = form.watch('rationale')
  const can = (p: string) => user?.permissions.includes(p)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [image, setImage] = useState('')
  useEffect(
    () => () => {
      if (image) URL.revokeObjectURL(image)
    },
    [image],
  )
  const showMap = async () => {
    try {
      const res = await request('/cases/' + id + '/heatmap')
      if (!res.ok) throw new Error()
      setImage(URL.createObjectURL(await res.blob()))
    } catch {
      setErr(tr('No explanation map is available for this recording'))
    }
  }
  const [audio, setAudio] = useState<string | null>(null)

  useEffect(
    () => () => {
      if (audio) URL.revokeObjectURL(audio)
    },
    [audio],
  )

  const claim = async () => {
    setBusy(true)
    try {
      await api(`/cases/${id}/claim`, { method: 'POST' })
      await invalidate('cases', 'admin')
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : tr('Error'))
      if (ex instanceof ApiError && ex.status === 409) void details.refetch()
    } finally {
      setBusy(false)
    }
  }
  const decide = async (decision: 'ACCEPTED' | 'REJECTED') => {
    if (
      !(await form.trigger()) ||
      !(await confirm(
        decision === 'ACCEPTED' ? tr('Accept') : tr('Reject'),
        c?.reference + ' · ' + rationale,
      ))
    )
      return
    setErr('')
    setBusy(true)
    try {
      await submitDecision.mutateAsync({
        params: { case_id: id! },
        body: { decision, rationale: rationale.trim() },
      })
      submitDecision.reset()
      nav('/review')
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : tr('Error'))
      if (ex instanceof ApiError && ex.status === 409) void details.refetch()
    } finally {
      setBusy(false)
    }
  }
  const play = async () => {
    try {
      const res = await request('/cases/' + id + '/audio')
      if (!res.ok) throw new Error()
      setAudio(URL.createObjectURL(await res.blob()))
    } catch {
      setErr(tr('Unable to play recording'))
    }
  }

  if (details.error) return <Failure error={details.error} retry={details.refetch} />
  if (!c) return <Loading />
  const mine = c.assigned_reviewer_id === user?.user_id
  const score = c.assessment?.spoof_score ? Number(c.assessment.spoof_score) : null
  const closed = c.status === 'ACCEPTED' || c.status === 'REJECTED'

  return (
    <>
      <div className="crumbs">
        {tr('Review queue /')} <span className="mono">{c.reference}</span>
      </div>
      <h1>
        {c.subject_type === 'TRANSFER'
          ? tr('Review internal transfer')
          : tr('Review') + ' ' + (c.ticket ? requestLabels[c.ticket.request_type] : tr('Request'))}{' '}
        <Chip s={c.status} />
      </h1>
      <p className="lead">
        {c.assigned_reviewer_id
          ? mine
            ? tr('Assigned to you')
            : tr('Assigned to another reviewer')
          : tr('Unassigned')}{' '}
        {tr('· Opened')} {fmtDate(c.created_at)}
      </p>
      <div className="grid grid-main">
        <div>
          <div className="card">
            <h3>{c.customer_name}</h3>
            <div className="hint">
              {c.customer_email} {tr('· Account')} <span className="mono">{c.account_number}</span>
            </div>
            <div className="grid grid-2" style={{ marginTop: 12 }}>
              <div>
                <div className="kpi-label">{tr('Available balance')}</div>
                <div className="num" style={{ fontWeight: 800 }}>
                  {fmtMoney(c.available_balance)}
                </div>
              </div>
              <div>
                <div className="kpi-label">{tr('Frozen balance')}</div>
                <div className="num" style={{ fontWeight: 800, color: 'var(--amber)' }}>
                  {fmtMoney(c.frozen_balance)}
                </div>
              </div>
            </div>
          </div>
          {c.transfer && (
            <div className="card" style={{ marginTop: 16 }}>
              <h3>
                {tr('Related transfer ·')} <span className="mono">{c.transfer.reference}</span>
              </h3>
              <p>
                {tr('Recipient')} {c.transfer.destination_name}{' '}
                <span className="mono hint">{c.transfer.destination_account_number}</span> {tr('· Amount')}{' '}
                <strong className="num">{fmtMoney(c.transfer.amount)}</strong> {tr('· Status')}{' '}
                <Chip s={c.transfer.status} />
              </p>
            </div>
          )}
          {c.ticket && (
            <div className="card" style={{ marginTop: 16 }}>
              <h3>
                {tr('Support ticket ·')} <span className="mono">{c.ticket.reference}</span>
              </h3>
              <p>
                {tr('Request details')} {requestLabels[c.ticket.request_type]}
              </p>
              <strong>
                <bdi>
                  {c.ticket.requested_limit
                    ? fmtMoney(c.ticket.requested_limit)
                    : (c.ticket.requested_phone ?? c.ticket.related_transfer_id)}
                </bdi>
              </strong>
              <p className="hint">{c.ticket.description}</p>
              <p>
                {c.ticket.consent_at
                  ? tr('Customer consent ·') + ' ' + fmtDate(c.ticket.consent_at)
                  : tr('This incomplete legacy request cannot be approved.')}
              </p>
            </div>
          )}
          <div className="card" style={{ marginTop: 16 }}>
            <h3>{tr('Risk rules and SADA AI assessment')}</h3>
            <p className="hint">
              {tr('Triggered rules')} {c.triggered_rules.map((r) => ruleLabels[r] ?? r).join(' · ') || '—'}
            </p>
            <div className="card soft" style={{ padding: 10, fontSize: 13 }}>
              {tr('This indicator helps a reviewer reach a decision.')}
            </div>
            {c.assessment?.model_version?.includes('stub') && (
              <p className="error">{tr('Simulated assessment')}</p>
            )}
            {score !== null ? (
              <>
                <div
                  className="kpi num"
                  style={{
                    color: score >= Number(c.assessment?.threshold) ? 'var(--crimson)' : 'var(--emerald)',
                  }}
                >
                  {score.toFixed(2)}{' '}
                  <span style={{ fontSize: 13, color: 'var(--muted)' }}>{tr('Audio suspicion score')}</span>
                </div>
                <div className="score">
                  <i style={{ left: `${score * 100}%` }} />
                  <i
                    style={{
                      left: `${Number(c.assessment?.threshold ?? 1) * 100}%`,
                      background: 'var(--muted)',
                    }}
                  />
                </div>
                <div className="hint">
                  {tr('Threshold')} {c.assessment?.threshold} {tr('· Quality')} {c.assessment?.quality_status}{' '}
                  · {c.assessment?.model_version} · {c.assessment?.processing_time_ms} ms
                </div>
              </>
            ) : (
              <div className="card" style={{ background: '#f8fafc' }}>
                <strong>
                  {tr('Audio assessment unavailable ·')} {c.assessment?.status ?? tr('Not applicable')}
                </strong>
                <p className="hint">
                  {tr('Banking rules remain active. No default score or automatic rejection applies.')}
                </p>
              </div>
            )}
          </div>
          {can('evidence.read') && c.audio_available && c.assessment?.has_external_id && score !== null && (
            <div className="card">
              <h3>{tr('Audio explanation map')}</h3>
              {c.assessment.window_index != null && c.assessment.window_index >= 0 && (
                <p>
                  {tr('Window index')} {c.assessment.window_index}
                </p>
              )}
              {image ? (
                <img style={{ maxWidth: '100%' }} src={image} alt={tr('Time and frequency importance map')} />
              ) : (
                <button className="btn secondary" onClick={showMap}>
                  {tr('Request map from model')}
                </button>
              )}
            </div>
          )}
          {c.ticket && (
            <div className="card" style={{ marginTop: 16 }}>
              <h3>{tr('Retained recording')}</h3>
              {can('evidence.read') && c.audio_available ? (
                audio ? (
                  <audio controls src={audio} style={{ width: '100%' }} />
                ) : (
                  <button className="btn secondary" onClick={play}>
                    {tr('Listen (logged in the audit trail)')}
                  </button>
                )
              ) : (
                <p className="hint">{tr('Recording unavailable or removed under the retention policy.')}</p>
              )}
            </div>
          )}
        </div>
        <aside>
          <div className="card">
            <h3>{tr('Human decision')}</h3>
            {err && <p className="error">{err}</p>}
            {closed ? (
              <p>
                {tr('Decision')}
                <Chip s={c.status} />
                <br />
                <span className="hint">{c.decision_rationale}</span>
              </p>
            ) : !mine ? (
              <button
                className="btn block"
                disabled={busy || !can('cases.claim') || c.status === 'IN_REVIEW'}
                onClick={claim}
              >
                {c.status === 'IN_REVIEW' ? tr('Claimed by another reviewer') : tr('Claim case')}
              </button>
            ) : (
              <>
                <div className="field">
                  <label>{tr('Decision rationale *')}</label>
                  <textarea
                    rows={4}
                    aria-label={tr('Decision rationale')}
                    maxLength={2000}
                    {...form.register('rationale')}
                    placeholder={tr('Describe the evidence and reason for accepting or rejecting…')}
                  />
                </div>

                <div className="actions">
                  <button
                    className="btn accept"
                    style={{ flex: 1 }}
                    disabled={
                      busy ||
                      !can('cases.decide') ||
                      !!(c.ticket && !c.ticket.consent_at) ||
                      rationale.trim().length < 5
                    }
                    onClick={() => decide('ACCEPTED')}
                  >
                    {tr('Accept')}
                  </button>
                  <button
                    className="btn reject"
                    style={{ flex: 1 }}
                    disabled={busy || !can('cases.decide') || rationale.trim().length < 5}
                    onClick={() => decide('REJECTED')}
                  >
                    {tr('Reject')}
                  </button>
                </div>
                <p className="hint">
                  {c.ticket
                    ? tr('Accepting applies the change above. Rejecting only closes the ticket.')
                    : tr('Accepting executes the transfer. Rejecting releases the funds.')}
                </p>
              </>
            )}
          </div>
          <div className="card" style={{ marginTop: 16 }}>
            <h3>{tr('Immutable case history')}</h3>
            {c.timeline.map((e, i) => (
              <div
                key={i}
                style={{
                  borderInlineStart: '2px solid var(--line)',
                  paddingInlineStart: 12,
                  marginBottom: 10,
                }}
              >
                <div className="hint">{fmtDate(e.at)}</div>
                <strong className="mono" style={{ fontSize: 12 }}>
                  {e.event}
                </strong>
                <div className="hint">{e.actor}</div>
              </div>
            ))}
          </div>
        </aside>
      </div>
    </>
  )
}
