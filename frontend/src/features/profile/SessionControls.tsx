import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { api, type Schema } from '@/shared/api/client'
import { useRead } from '@/shared/api/queries'
import { Failure } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { fmtDate } from '@/shared/utilities/money'
import { SecurityForm, SecurityInput } from '@/shared/components/SecurityForm'
import * as rules from '@/shared/validation/identity'
function PasswordFields({ factor = false }: { factor?: boolean }) {
  useTranslation()

  return (
    <>
      <label className="field">
        {tr('Confirm password')}
        <SecurityInput required type="password" name="password" autoComplete="current-password" />
      </label>
      {factor && (
        <label className="field">
          {tr('Authenticator app code')}
          <SecurityInput required name="totp" inputMode="numeric" autoComplete="one-time-code" />
        </label>
      )}
    </>
  )
}
export function SessionControls() {
  useTranslation()

  const { user, logout } = useAuth()
  const devicesQuery = useRead('/auth/sessions', {})
  const devices = devicesQuery.data ?? []
  const [notice, setNotice] = useState('')
  const [secret, setSecret] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(path: string, values?: Record<string, string>) {
    setBusy(true)
    setNotice('')
    try {
      const { data } = await api<Schema['EnrollmentOut'] | null>('/auth/' + path, {
        method: path.startsWith('sessions/') ? 'DELETE' : 'POST',
        body: JSON.stringify(values),
      })
      if (path === 'totp/enroll' && data) setSecret(new URL(data.uri).searchParams.get('secret') ?? '')
      else if (path.startsWith('totp/') || path === 'logout-all') logout()
      else if (path === 'email/verify') window.location.reload()
      else if (path.startsWith('sessions/')) await devicesQuery.refetch()
      else
        setNotice(
          path === 'reauth'
            ? tr('Identity confirmed. You can continue.')
            : tr('Email verification code requested.'),
        )
    } catch (e) {
      setNotice((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3>{tr('Account security and sessions')}</h3>
      {notice && <p role="status">{notice}</p>}
      <div className="grid grid-2">
        <div>
          {devicesQuery.error && <Failure error={devicesQuery.error} retry={devicesQuery.refetch} />}
          {devices.map((s) => (
            <div className="update" key={s.session_id}>
              <bdi className="hint">{s.device}</bdi>
              <span>{fmtDate(s.created_at)}</span>
              {s.current ? (
                <strong>{tr('Current session')}</strong>
              ) : (
                <button
                  disabled={busy}
                  className="btn secondary"
                  onClick={() => submit('sessions/' + s.session_id)}
                >
                  {tr('End session')}
                </button>
              )}
            </div>
          ))}
          <button className="btn secondary" disabled={busy} onClick={() => submit('logout-all')}>
            {tr('Sign out on all devices')}
          </button>
          {user?.roles.includes('SYSTEM_ADMIN') && (
            <SecurityForm
              schema={user.mfa_enabled ? rules.mfa : rules.reauth}
              save={(values) => submit('reauth', values)}
            >
              <h4>{tr('Verify administrator identity')}</h4>
              <PasswordFields factor={user.mfa_enabled} />
              <button className="btn" disabled={busy}>
                {tr('Verify identity')}
              </button>
            </SecurityForm>
          )}
        </div>
        <div>
          <details>
            <summary>
              {tr('Authenticator app ·')} {user?.mfa_enabled ? tr('Enabled') : tr('Disabled')}
            </summary>
            {secret && (
              <p>
                {tr(
                  'Add this key to your app within ten minutes. Keep it private and enter the code to activate.',
                )}{' '}
                <bdi>{secret}</bdi>
              </p>
            )}
            <SecurityForm
              schema={secret || user?.mfa_enabled ? rules.mfa : rules.reauth}
              save={(values) =>
                submit(user?.mfa_enabled ? 'totp/disable' : secret ? 'totp/enable' : 'totp/enroll', values)
              }
            >
              <PasswordFields factor={!!secret || user?.mfa_enabled} />
              <p className="hint">{tr('Changing authentication ends all sessions.')}</p>
              <button className="btn" disabled={busy}>
                {user?.mfa_enabled
                  ? tr('Disable authentication')
                  : secret
                    ? tr('Enable authentication')
                    : tr('Set up authenticator app')}
              </button>
            </SecurityForm>
          </details>
          {user?.email_verified ? (
            <p>{tr('Email verified')}</p>
          ) : (
            <details>
              <summary>{tr('Verify email')}</summary>
              <button className="btn secondary" disabled={busy} onClick={() => submit('email/request')}>
                {tr('Request verification code')}
              </button>
              <SecurityForm schema={rules.proof} save={(values) => submit('email/verify', values)}>
                <label className="field">
                  {tr('Email code')}
                  <SecurityInput required autoComplete="off" name="token" />
                </label>
                <button disabled={busy} className="btn">
                  {tr('Verify')}
                </button>
              </SecurityForm>
            </details>
          )}
        </div>
      </div>
    </div>
  )
}
