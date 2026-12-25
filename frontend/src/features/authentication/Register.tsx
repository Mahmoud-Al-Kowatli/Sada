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
export function Register() {
  useTranslation()

  const auth = useAuth()
  const nav = useNavigate()
  const [err, setErr] = useState('')
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useFields(rules.register)
  const submit = handleSubmit(async (data) => {
    setErr('')
    try {
      await auth.register(data.full_name, data.email, data.password)
      nav('/', { replace: true })
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : tr('Unable to reach the server'))
    }
  })
  return (
    <div className="auth">
      <AuthHero />
      <main className="auth-form">
        <Language />
        <h1>{tr('Open your account')}</h1>
        <p className="lead">{tr('Enter your details to get started.')}</p>
        <form onSubmit={submit}>
          <Field
            label={tr('Full name')}
            field={register('full_name')}
            autoComplete="name"
            invalid={!!errors.full_name}
            required
          />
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
            autoComplete="new-password"
            hint={tr('Use at least 8 characters, including a number and a symbol.')}
          />
          <Field
            label={tr('Confirm password')}
            type="password"
            field={register('confirm')}
            invalid={!!errors.confirm}
            required
            autoComplete="new-password"
            hint={errors.confirm ? tr('Passwords must match') : undefined}
          />
          <label className="consent">
            <input {...register('agree')} type="checkbox" required />
            {tr('I agree to the terms and privacy policy')}
          </label>
          {err && (
            <p role="alert" className="error">
              {err}
            </p>
          )}
          <Submit busy={isSubmitting} label={tr('Create personal account')} />
        </form>
        <p style={{ textAlign: 'center', marginTop: 16 }}>
          {tr('Already registered?')} <Link to="/login">{tr('Sign in')}</Link>
        </p>
      </main>
    </div>
  )
}
