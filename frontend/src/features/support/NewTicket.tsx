import { AccountSelect, useAccount } from '@/features/accounts/Selection'
import { MoneyInput } from '@/shared/components/MoneyInput'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState, useRef } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, api, type Ticket } from '@/shared/api/client'
import { useRead, useInvalidate } from '@/shared/api/queries'
import { useFields, useDirtyWarning } from '@/shared/hooks/forms'
import { Failure, Loading, Empty } from '@/shared/components/Feedback'
import { fmtMoney, digits } from '@/shared/utilities/money'
import { Chip } from '@/shared/components/Chip'
import { requestLabels } from '@/shared/utilities/labels'
import { useOnline } from '@/shared/hooks/network'
import { ticket } from '@/shared/validation/forms'
import { Recording } from './Recording'
export function NewTicket() {
  useTranslation()

  const nav = useNavigate()
  const [params] = useSearchParams()
  const { accounts, account: acc } = useAccount()
  const form = useFields(ticket(acc?.daily_limit ?? '0'), {
    type: params.get('type') === 'UPDATE_CONTACT' ? 'UPDATE_CONTACT' : 'RAISE_LIMIT',
    desc: '',
    value: '',
    agree: false,
  })
  const { type, value, desc, file, agree } = form.watch()
  const setValue = (v: string) => form.setValue('value', digits(v), { shouldDirty: true })
  const setFile = (f: File | null) => {
    if (f) form.setValue('file', f, { shouldDirty: true })
    else form.unregister('file')
  }
  const history = useRead(
    '/accounts/{account_id}/transfers',
    { account_id: acc?.account_id ?? '' },
    { enabled: !!acc && type === 'RELEASE_HELD' },
  )
  const held =
    history.data?.filter((t) => t.status === 'HELD' && t.source_account_number === acc?.account_number) ?? []
  const online = useOnline()
  const invalidate = useInvalidate()
  const [err, setErr] = useState('')
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [created, setDone] = useState<Ticket | null>(null)
  const status = useRead(
    '/tickets/{ticket_id}',
    { ticket_id: created?.ticket_id ?? '' },
    {
      enabled: created?.assessment_status === 'PENDING',
      interval: (d) => (d?.assessment_status === 'PENDING' ? 2500 : false),
    },
  )
  const done = status.data ?? created
  useDirtyWarning(!done && form.formState.isDirty)
  const submit = form.handleSubmit(
    async ({ desc }) => {
      if (!online || busy) return
      if (!acc || !file) return
      setErr('')
      if (sending.current) return
      sending.current = true
      setBusy(true)
      const fd = new FormData()
      fd.append('account_id', acc.account_id)
      fd.append('request_type', type)
      fd.append('description', desc)
      fd.append('file', file)
      fd.append('consent', String(agree))
      fd.append(
        type === 'RAISE_LIMIT'
          ? 'requested_limit'
          : type === 'UPDATE_CONTACT'
            ? 'requested_phone'
            : 'related_transfer_id',
        value,
      )
      try {
        setDone((await api<Ticket>('/tickets', { method: 'POST', body: fd })).data)
        void invalidate('tickets', 'cases')
      } catch (ex) {
        setErr(ex instanceof ApiError ? ex.message : tr('Unable to reach the server'))
      } finally {
        sending.current = false
        setBusy(false)
      }
    },
    () => setErr(tr('Check the request, description, recording and consent')),
  )
  if (accounts.error) return <Failure error={accounts.error} retry={accounts.refetch} />
  if (!acc) return accounts.isPending ? <Loading /> : <Empty />
  if (done)
    return (
      <div className="card result" style={{ maxWidth: 640, margin: '40px auto' }}>
        {status.error && <Failure error={status.error} retry={status.refetch} />}
        <Chip s={done.status} />
        <h1 style={{ marginTop: 12 }}>{tr('Your request and recording have been saved')}</h1>
        <AccountSelect disabled={busy || form.formState.isDirty} />
        <div className="hint">{tr('Ticket number')}</div>
        <div className="ref mono">{done.reference}</div>
        <div className="card warn" style={{ textAlign: 'start' }}>
          <strong>{tr('What happens next?')}</strong>
          {err && (
            <p role="alert" className="error">
              {err}
            </p>
          )}
          <p>
            {done.status === 'ASSESSING'
              ? tr('Your recording is being assessed. You can leave this screen and check the ticket later.')
              : done.status === 'PENDING_REVIEW'
                ? tr(
                    'A specialist will review your request before applying it. Follow its progress in notifications.',
                  )
                : tr('Your request will follow the usual support process.')}
          </p>
          <p className="hint">
            {tr('Audio assessment')} {done.assessment_status ?? '—'}
            {tr('. A human reviewer makes the final decision.')}
          </p>
        </div>
        <div className="actions" style={{ justifyContent: 'center' }}>
          <button className="btn" onClick={() => nav('/support')}>
            {tr('Track ticket')}
          </button>
          <Link className="btn secondary" to="/">
            {tr('Back to home')}
          </Link>
        </div>
      </div>
    )

  return (
    <>
      <div className="crumbs">{tr('Home / Support tickets')}</div>
      <h1>{tr('Sensitive support request')}</h1>
      <p className="lead">{tr('Confirm important account changes by voice.')}</p>
      <div className="grid grid-main">
        <form className="card" onSubmit={submit}>
          <h3>{tr('Request information')}</h3>
          <div className="field">
            <label>{tr('Request type')}</label>
            <select
              aria-label={tr('Request type')}
              value={type}
              onChange={(e) => {
                form.reset({ type: e.target.value as typeof type, value: '', desc: '', agree: false })
              }}
            >
              {Object.entries(requestLabels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          {type === 'RAISE_LIMIT' ? (
            <label className="field">
              {tr('Requested daily limit in SAR')}
              <MoneyInput
                label={tr('Requested daily limit in SAR')}
                disabled={busy}
                value={value}
                onValue={setValue}
                invalid={!!form.formState.errors.value}
              />
              <span className="hint">
                {tr('Current limit')} {acc && fmtMoney(acc.daily_limit)}
              </span>
            </label>
          ) : type === 'UPDATE_CONTACT' ? (
            <label className="field">
              {tr('New phone number')}
              <input
                dir="ltr"
                type="tel"
                required
                maxLength={16}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
          ) : (
            <label className="field">
              {tr('Held transfer')}
              <select required value={value} onChange={(e) => setValue(e.target.value)}>
                <option value="">
                  {held.length ? tr('Choose a transfer') : tr('No held transfers in your last 50 transfers')}
                </option>
                {held.map((t) => (
                  <option key={t.transfer_id} value={t.transfer_id}>
                    {t.reference} · {t.destination_name} · {fmtMoney(t.amount)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="field">
            <label>{tr('Request description')}</label>
            <textarea
              aria-label={tr('Request description')}
              maxLength={2000}
              rows={4}
              value={desc}
              onChange={(e) => form.setValue('desc', e.target.value, { shouldDirty: true })}
              required
              minLength={5}
            />
          </div>
          <h3>{tr('Voice confirmation')}</h3>
          <p className="hint">
            {tr('Say “I am the account holder and I confirm my request for')} {requestLabels[type]}{' '}
            {tr('at SADA” and describe the change.')}
          </p>
          {history.error && <Failure error={history.error} retry={history.refetch} />}
          <Recording key={type} file={file ?? null} select={setFile} />
          <label style={{ fontSize: 13, display: 'flex', gap: 8, marginBottom: 16 }}>
            <input
              type="checkbox"
              checked={agree}
              onChange={(e) => form.setValue('agree', e.target.checked)}
            />{' '}
            {tr('I consent to verification and retention of my recording under the privacy policy')}
          </label>
          {err && (
            <p role="alert" className="error">
              {err}
            </p>
          )}
          <button className="btn block" disabled={!online || busy || !agree || !file || !acc || !value}>
            {tr('Submit securely')}
          </button>
        </form>
        <aside>
          <div className="card">
            <h3>{tr('Your voice confirms this request only')}</h3>
            <p className="hint">
              {tr(
                'We record your consent and check the integrity of the recording. A specialist reviews the request when needed.',
              )}
            </p>
            <strong style={{ fontSize: 13 }}>{tr('For a clear recording')}</strong>
            <ul className="hint">
              <li>{tr('Choose a quiet space and speak naturally.')}</li>
              <li>{tr('Do not say your password or verification code.')}</li>
            </ul>
          </div>
          <div className="card warn" style={{ marginTop: 16 }}>
            <strong>{tr('Recording in your browser')}</strong>
            <p className="hint">
              {tr('Requires microphone permission and HTTPS or localhost. You can listen before submitting.')}
            </p>
          </div>
        </aside>
      </div>
    </>
  )
}
