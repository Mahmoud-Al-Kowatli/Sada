import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError } from '@/shared/api/client'
import { useFields } from '@/shared/hooks/forms'
import { useAuth } from '@/app/AuthProvider'
import { Field, Submit } from '@/shared/components/Fields'
import { Language } from '@/shared/components/Language'
import { AuthHero } from './AuthHero'
import * as rules from '@/shared/validation/identity'
export function Login() {
  useTranslation()

  const auth = useAuth()
  const nav = useNavigate()
  const [err, setErr] = useState('')
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useFields(rules.login)
  const submit = handleSubmit(async (data) => {
    setErr('')
    try {
      const u = await auth.login(data.email, data.password, data.totp)
      nav(
        u.permissions.includes('accounts.view')
          ? '/'
          : u.permissions.includes('cases.view')
            ? '/review'
            : '/profile',
        { replace: true },
      )
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : tr('Unable to reach the server'))
    }
  })
  return (
    <div className="auth">
      <AuthHero />
      <main className="auth-form">
        <Language />
        <h1>{tr('Welcome to SADA')}</h1>
        <p className="lead">{tr('Sign in to manage your money and requests securely.')}</p>
        <form onSubmit={submit}>
          <Field
            label={tr('Email')}
            type="email"
            autoComplete="email"
            className="mono"
            field={register('email')}
            invalid={!!errors.email}
            required
          />
          <Field
            label={tr('Password')}
            type="password"
            field={register('password')}
            invalid={!!errors.password}
            required
            autoComplete="current-password"
          />
          <Field
            label={tr('Authenticator code if enabled')}
            autoComplete="one-time-code"
            inputMode="numeric"
            maxLength={6}
            field={register('totp')}
            invalid={!!errors.totp}
          />
          {err && (
            <p role="alert" className="error">
              {err}
            </p>
          )}
          <Submit busy={isSubmitting} label={tr('Sign in')} />
        </form>
        <p style={{ textAlign: 'center', marginTop: 16 }}>
          <Link to="/recover">{tr('Forgot your password?')}</Link>
          <br />
          {tr('New to SADA?')} <Link to="/register">{tr('Create account')}</Link>
        </p>
        <div className="card soft" style={{ marginTop: 24, fontSize: 13 }}>
          {tr('Your account determines your permissions. Staff roles are assigned separately.')}
        </div>
      </main>
    </div>
  )
}
