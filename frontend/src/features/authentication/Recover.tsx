import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/shared/api/client'
import { Language } from '@/shared/components/Language'
import { SecurityForm, SecurityInput } from '@/shared/components/SecurityForm'
import * as rules from '@/shared/validation/identity'
export function Recover() {
  useTranslation()

  const [notice, setNotice] = useState(''),
    [busy, setBusy] = useState(false)
  async function submit(values: Record<string, string>, step: 'forgot' | 'reset') {
    const body = JSON.stringify(values)
    setBusy(true)
    try {
      await api('/auth/password/' + step, { method: 'POST', body })

      setNotice(
        step === 'forgot'
          ? tr(
              'If the address is registered and email delivery is available, you will receive a code valid for 15 minutes.',
            )
          : tr('Password updated. Sign in again.'),
      )
    } catch (err) {
      setNotice((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="page">
      <Language />
      <h1>{tr('Recover your password')}</h1>
      <p role="status">{notice}</p>
      <div className="grid grid-2">
        <SecurityForm className="card" schema={rules.forgot} save={(v) => submit(v, 'forgot')}>
          <label className="field">
            {tr('Email')}
            <SecurityInput type="email" name="email" required />
          </label>
          <button className="btn" disabled={busy}>
            {tr('Request recovery code')}
          </button>
        </SecurityForm>
        <SecurityForm className="card" schema={rules.resetPassword} save={(v) => submit(v, 'reset')}>
          <label className="field">
            {tr('Recovery code')}
            <SecurityInput required name="token" autoComplete="off" />
          </label>
          <label className="field">
            {tr('New password')}
            <SecurityInput type="password" required name="new_password" autoComplete="new-password" />
          </label>
          <label className="field">
            {tr('Authenticator code if enabled')}
            <SecurityInput name="totp" />
          </label>
          <button className="btn" disabled={busy}>
            {tr('Update password')}
          </button>
        </SecurityForm>
      </div>
      <Link to="/login">{tr('Back to sign in')}</Link>
    </main>
  )
}
