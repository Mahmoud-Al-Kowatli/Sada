import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useId } from 'react'
import type { InputHTMLAttributes } from 'react'
import type { UseFormRegisterReturn } from 'react-hook-form'
export function Field({
  label,
  field,
  invalid,
  hint,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string
  field: UseFormRegisterReturn
  invalid?: boolean
  hint?: string
}) {
  useTranslation()

  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        {...props}
        {...field}
        id={id}
        aria-invalid={!!invalid}
        aria-describedby={hint || invalid ? id + '-hint' : undefined}
      />
      {(hint || invalid) && (
        <span id={id + '-hint'} className={invalid ? 'error' : 'hint'} role={invalid ? 'alert' : undefined}>
          {hint || tr('Check your input')}
        </span>
      )}
    </div>
  )
}
export function Submit({ busy, label, disabled }: { busy: boolean; label: string; disabled?: boolean }) {
  return (
    <button type="submit" className="btn block" disabled={busy || disabled} aria-busy={busy}>
      {busy ? '…' : label}
    </button>
  )
}
