import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { ApiError, api } from '@/shared/api/client'
import { useInvalidate } from '@/shared/api/queries'
import { Failure } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { useConfirm } from '@/shared/components/Dialog'
import * as Dialog from '@radix-ui/react-dialog'
import { SecurityForm, SecurityInput } from '@/shared/components/SecurityForm'
import { reauth, mfa } from '@/shared/validation/identity'
export type Action = (
  url: string,
  detail: string,
  body?: string[] | { key: string; value: string },
) => Promise<void>
export function useAdmin<T>(read: { data?: T; error: Error | null; refetch: () => unknown }) {
  useTranslation()

  const { user } = useAuth()
  const { data } = read
  const confirm = useConfirm()
  const invalidate = useInvalidate()
  const [reauthenticate, setReauthenticate] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const save: Action = async (url, detail, body) => {
    if (busy || !(await confirm(tr('Confirm action'), detail))) return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await api('/admin/' + url, { method: body ? 'PUT' : 'POST', body: JSON.stringify(body) })
      setMessage(tr('Saved and recorded in the audit log'))
      await invalidate('admin', 'accounts', 'cases', 'transfers')
    } catch (e) {
      if (e instanceof ApiError && e.code === 'REAUTH_REQUIRED') setReauthenticate(true)
      else setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const notice = (
    <div aria-live="polite">
      <Dialog.Root open={reauthenticate} onOpenChange={setReauthenticate}>
        <Dialog.Portal>
          <Dialog.Overlay className="shade" />
          <Dialog.Content className="card modal">
            <Dialog.Title>{tr('Verify identity')}</Dialog.Title>
            <Dialog.Description>
              {tr('Verify your identity, then select the action again.')}
            </Dialog.Description>
            <SecurityForm
              schema={user?.mfa_enabled ? mfa : reauth}
              save={async (values) => {
                setBusy(true)
                try {
                  await api('/auth/reauth', { method: 'POST', body: JSON.stringify(values) })
                  setError('')
                  setMessage(tr('Identity confirmed. You can continue.'))
                  setReauthenticate(false)
                } catch (e) {
                  setError((e as Error).message)
                } finally {
                  setBusy(false)
                }
              }}
            >
              <label className="field">
                {tr('Password')}
                <SecurityInput autoComplete="current-password" name="password" type="password" required />
              </label>
              {user?.mfa_enabled && (
                <label className="field">
                  {tr('Authenticator app code')}
                  <SecurityInput name="totp" inputMode="numeric" required />
                </label>
              )}
              {error && <p role="alert">{error}</p>}
              <button className="btn" disabled={busy}>
                {tr('Verify identity')}
              </button>
              <Dialog.Close type="button" className="btn secondary">
                {tr('Cancel')}
              </Dialog.Close>
            </SecurityForm>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {read.error ? (
        <Failure error={read.error} retry={read.refetch} />
      ) : error ? (
        <p className="error">{error}</p>
      ) : message ? (
        <p className="verified toast" role="status">
          {message}
        </p>
      ) : !data ? (
        tr('Loading…')
      ) : null}
    </div>
  )
  return { data, notice, save, busy }
}
