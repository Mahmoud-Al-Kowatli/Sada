import { useLocation } from 'react-router-dom'
import { useAuth } from '@/app/AuthProvider'
import { BeneficiaryPicker } from '@/features/beneficiaries/BeneficiaryPicker'
import { SaveRecipient } from '@/features/beneficiaries/BeneficiaryForm'
import { AccountSelect, useAccount } from '@/features/accounts/Selection'
import { MoneyInput } from '@/shared/components/MoneyInput'
import { OtpConfirmation } from './OtpConfirmation'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState, useRef, useEffect } from 'react'
import { ApiError, api, type Transfer, type Precheck, type JsonInput } from '@/shared/api/client'
import { useRead, useInvalidate } from '@/shared/api/queries'
import { useFields, useDirtyWarning } from '@/shared/hooks/forms'
import { Failure, Loading, Empty } from '@/shared/components/Feedback'
import { fmtMoney, remaining, digits } from '@/shared/utilities/money'
import { useOnline } from '@/shared/hooks/network'
import { useDebounced } from '@/shared/hooks/debounce'
import { transfer } from '@/shared/validation/forms'
import { Outcome } from './Outcome'
type Step = 'details' | 'otp' | 'done'

export function NewTransfer() {
  useTranslation()

  const { accounts, account: acc } = useAccount()
  const form = useFields(transfer, { dest: '', amount: '', note: '' })
  const { user } = useAuth()
  const canSave = user?.permissions.includes('beneficiaries.manage')
  const route = useLocation()
  const [key, setKey] = useState<string | undefined>(canSave ? route.state?.beneficiary : undefined)
  const [step, setStep] = useState<Step>('details')
  const [pre, setPre] = useState<(Precheck & { source: string; recipient: string }) | null>(null)
  const selected = useRead(
    '/beneficiaries/{key}',
    { key: key ?? '' },
    { enabled: !!key && step === 'details', fresh: 0 },
  )
  const { amount, note } = form.watch()
  const dest =
    pre?.recipient ??
    (key === undefined ? form.watch('dest') : selected.error ? '' : (selected.data?.account_number ?? ''))
  useEffect(() => {
    if (key !== undefined) form.setValue('dest', dest)
  }, [dest, form, key])
  function switchTo(next?: string) {
    setKey(next)
    setErr('')
    form.resetField('dest')
    form.setValue('dest', '')
  }
  const setDest = (v: string) => form.setValue('dest', digits(v), { shouldDirty: true })
  const setAmount = (v: string) =>
    form.setValue('amount', v, { shouldDirty: true, shouldValidate: form.formState.isSubmitted })
  const setNote = (v: string) => form.setValue('note', v, { shouldDirty: true })
  const stable = useDebounced(dest)
  const lookup = useRead(
    '/accounts/lookup/{account_number}',
    { account_number: stable },
    { enabled: stable === dest && transfer.shape.dest.safeParse(dest).success },
  )
  const destName =
    stable === dest && !lookup.error && !lookup.isFetching && !selected.isFetching
      ? lookup.data?.display_name
      : undefined
  const invalidate = useInvalidate()
  const [result, setResult] = useState<{ status: number; t: Transfer } | null>(null)
  const [err, setErr] = useState('')
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  useDirtyWarning(step !== 'done' && form.formState.isDirty)
  const online = useOnline()
  const precheck = form.handleSubmit(
    async () => {
      if (!online || !destName || busy) return
      if (!acc) return
      setErr('')
      if (sending.current) return
      sending.current = true
      setBusy(true)
      try {
        if (key && (await selected.refetch({ throwOnError: true })).data?.account_number !== dest)
          throw new Error()
        const check = (await lookup.refetch({ throwOnError: true })).data
        if (check?.display_name !== destName || (check?.currency && check.currency !== acc.currency)) {
          setErr(tr('The recipient changed. Verify the account again.'))
          return
        }
        const { data } = await api<Precheck>('/transfers/precheck', {
          method: 'POST',
          body: JSON.stringify({
            source_account_id: acc.account_id,
            destination_account_number: dest,
            amount,
            note: note || null,
          } satisfies JsonInput<'/api/v1/transfers/precheck'>),
        })
        setPre({ ...data, source: acc.account_id, recipient: dest })
        setStep('otp')
      } catch (ex) {
        setErr(ex instanceof ApiError ? ex.message : tr('Unable to reach the server'))
      } finally {
        sending.current = false
        setBusy(false)
      }
    },
    () => setErr(tr('Check the account number and enter a positive amount with at most two decimal places')),
  )

  const execute = async (code: string) => {
    if (busy || !online || !acc || !pre || code.length !== 6) return
    setErr('')
    if (sending.current) return
    sending.current = true
    setBusy(true)
    try {
      const r = await api<Transfer>('/transfers', {
        headers: { 'Idempotency-Key': pre.otp_id },
        method: 'POST',
        body: JSON.stringify({
          source_account_id: pre.source,
          destination_account_number: pre.recipient,
          amount,
          note: note || null,
          otp_id: pre.otp_id,
          otp_code: code,
        } satisfies JsonInput<'/api/v1/transfers'>),
      })
      void invalidate('accounts', 'transfers')
      setPre(null)
      setResult({ status: r.status, t: r.data })
      setStep('done')
    } catch (ex) {
      if (!(ex instanceof ApiError) || ex.code === 'NETWORK' || ex.status >= 500)
        setErr(
          tr('Result unconfirmed. Retry with the same code to retrieve the result or check your history.'),
        )
      else if (ex instanceof ApiError && ex.code === 'INVALID_OTP') setErr(ex.message)
      else {
        setErr(ex instanceof ApiError ? ex.message : tr('Unable to reach the server'))
        setPre(null)
        setStep('details')
      }
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  if (step === 'done' && result)
    return (
      <>
        <Outcome status={result.status} t={result.t} />
        {canSave && !key && result.t.status === 'COMPLETED' && <SaveRecipient number={dest} />}
      </>
    )

  if (accounts.error && !acc) return <Failure error={accounts.error} retry={accounts.refetch} />
  if (!acc) return accounts.isPending ? <Loading /> : <Empty />
  return (
    <>
      <div className="crumbs">{tr('Home / Transfers / Internal transfer')}</div>
      <h1>{tr('New internal transfer')}</h1>
      <AccountSelect disabled={busy || form.formState.isDirty || step !== 'details'} />
      <p className="lead">
        {tr('Transfer between SADA accounts with no fees and an extra verification step.')}
      </p>
      <div className="grid grid-main">
        <div className="card">
          <div className="steps">
            <span className={step === 'details' ? 'on' : ''}>{tr('01 Transfer details')}</span>
            <div className="bar">
              <i style={{ width: step === 'details' ? '50%' : '100%' }} />
            </div>
            <span className={step === 'otp' ? 'on' : ''}>{tr('02 Verify and confirm')}</span>
          </div>

          {step === 'details' && (
            <form onSubmit={precheck}>
              {canSave && (
                <div className="actions">
                  <button
                    type="button"
                    disabled={busy}
                    aria-pressed={key === undefined}
                    className={key === undefined ? 'btn' : 'btn secondary'}
                    onClick={() => switchTo()}
                  >
                    {tr('New recipient')}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    aria-pressed={key !== undefined}
                    className={key !== undefined ? 'btn' : 'btn secondary'}
                    onClick={() => switchTo('')}
                  >
                    {key ? tr('Choose another recipient') : tr('Saved beneficiaries')}
                  </button>
                </div>
              )}
              {key === '' && <BeneficiaryPicker choose={switchTo} />}
              {key && selected.error && <Failure error={selected.error} retry={selected.refetch} />}
              {key !== '' && (
                <>
                  <div className="field">
                    <label>{tr('Recipient account number')}</label>
                    <input
                      className="mono"
                      aria-label={tr('Recipient number')}
                      disabled={busy}
                      aria-invalid={!!form.formState.errors.dest}
                      readOnly={!!key}
                      value={dest}
                      onChange={(e) => setDest(e.target.value.replace(/\s/g, ''))}
                      required
                      minLength={6}
                    />
                    <span className="hint" style={{ color: destName ? 'var(--emerald)' : undefined }}>
                      {destName
                        ? destName + ' ' + tr('· Account verified')
                        : tr('Enter the account number to verify the recipient')}
                    </span>
                  </div>
                  {lookup.error && stable === dest && <Failure error={lookup.error} retry={lookup.refetch} />}
                </>
              )}
              <div className="field">
                <label>{tr('Amount (SAR)')}</label>
                <MoneyInput
                  label={tr('Transfer amount')}
                  disabled={busy}
                  value={amount}
                  onValue={setAmount}
                  invalid={!!form.formState.errors.amount}
                />
                {acc && (
                  <span className="hint">
                    {tr('Available')} {fmtMoney(acc.available_balance)} {tr('· Remaining limit')}{' '}
                    {fmtMoney(remaining(acc.daily_limit, acc.daily_used))}
                  </span>
                )}
              </div>
              <div className="field">
                <label>{tr('Note to recipient (optional)')}</label>
                <input
                  aria-label={tr('Note to recipient')}
                  disabled={busy}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  maxLength={140}
                  placeholder={tr('Personal payment')}
                />
              </div>
              {err && (
                <p role="alert" className="error">
                  {err}
                </p>
              )}
              <button className="btn block" disabled={!online || busy || !destName || key === ''}>
                {tr('Continue to verification')}
              </button>
              <p className="hint" style={{ textAlign: 'center', marginTop: 8 }}>
                {tr('No funds leave your account before verification.')}
              </p>
            </form>
          )}

          {step === 'otp' && pre && (
            <div>
              <h3>{tr('Enter verification code')}</h3>
              {pre.duplicate_warning && (
                <p role="alert" className="error">
                  {tr(
                    'A similar transfer occurred in the last five minutes. Check your history before confirming.',
                  )}
                </p>
              )}
              <p className="hint">
                {tr('Recipient name')} {pre.destination_name} · <bdi>{dest}</bdi>{' '}
                {tr('· Enter the six-digit code.')}
              </p>
              {pre.dev_otp_code && (
                <div className="card warn" style={{ padding: 12, marginBottom: 16 }}>
                  {tr('Development code')} <strong className="mono">{pre.dev_otp_code}</strong>{' '}
                  {tr('(hidden in production)')}
                </div>
              )}
              <OtpConfirmation
                amount={amount}
                err={err}
                online={online}
                busy={busy}
                execute={execute}
                back={() => {
                  setPre(null)
                  setErr('')
                  setStep('details')
                }}
              />
            </div>
          )}
        </div>

        <aside>
          {acc && (
            <div className="card">
              <h3>{tr('Account summary')}</h3>
              <table>
                <tbody>
                  <tr>
                    <td>{tr('Available balance')}</td>
                    <td className="num">{fmtMoney(acc.available_balance)}</td>
                  </tr>
                  <tr>
                    <td>{tr('Frozen balance')}</td>
                    <td className="num">{fmtMoney(acc.frozen_balance)}</td>
                  </tr>
                  <tr>
                    <td>{tr('Fees')}</td>
                    <td className="num">{tr('0.00 SAR')}</td>
                  </tr>
                </tbody>
              </table>
              <p className="hint">{tr('Frozen funds are held temporarily pending human review.')}</p>
            </div>
          )}
          <div className="card soft" style={{ marginTop: 16 }}>
            <h3>{tr('Before continuing')}</h3>
            <p className="hint">
              {tr(
                'Check the recipient name and account number. SADA staff will never ask for a password or verification code on a call.',
              )}
            </p>
          </div>
        </aside>
      </div>
    </>
  )
}
