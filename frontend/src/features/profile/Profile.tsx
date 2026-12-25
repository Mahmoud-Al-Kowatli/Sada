import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '@/shared/api/client'
import { useAuth } from '@/app/AuthProvider'
import { SecurityForm, SecurityInput } from '@/shared/components/SecurityForm'
import * as rules from '@/shared/validation/identity'
import { SessionControls } from './SessionControls'
export function Profile() {
  useTranslation()

  const { user, logout } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function change(values: Record<string, string>) {
    setError('')
    setBusy(true)
    try {
      await api('/auth/password', {
        method: 'PUT',
        body: JSON.stringify(values),
      })
      logout()
    } catch (e) {
      setError((e as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <h1>{tr('My profile')}</h1>
      <div className="grid grid-2">
        <section className="card">
          <h3>{user?.full_name}</h3>
          <p>{user?.email}</p>
          {user?.permissions.includes('tickets.manage') && (
            <>
              <p>
                {tr('Phone')} <bdi>{user.contact_phone ?? tr('Not registered')}</bdi>
              </p>
              <Link className="btn secondary" to="/support/new?type=UPDATE_CONTACT">
                {tr('Request a contact update')}
              </Link>
            </>
          )}
        </section>
        <SecurityForm className="card" schema={rules.changePassword} save={change} keepOnError>
          <h3>{tr('Change password')}</h3>
          <label className="field">
            {tr('Current password')}
            <SecurityInput type="password" required name="current_password" autoComplete="current-password" />
          </label>
          <label className="field">
            {tr('New password')}
            <SecurityInput
              type="password"
              required
              minLength={8}
              maxLength={128}
              name="new_password"
              autoComplete="new-password"
            />
          </label>
          <p className="hint">
            {tr(
              'Use at least 8 characters with a number and a symbol. You will need to sign in again on every device.',
            )}
          </p>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="btn" disabled={busy}>
            {tr('Change password')}
          </button>
        </SecurityForm>
      </div>
      <SessionControls />
    </>
  )
}
