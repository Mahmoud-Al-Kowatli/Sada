import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useFields } from '@/shared/hooks/forms'
import { verification } from '@/shared/validation/identity'
import { digits, fmtMoney } from '@/shared/utilities/money'
interface Props {
  amount: string
  err: string
  online: boolean
  busy: boolean
  execute: (code: string) => Promise<void>
  back: () => void
}
export function OtpConfirmation({ busy, online, amount, execute, err, back }: Props) {
  useTranslation()
  const inputs = useRef<(HTMLInputElement | null)[]>([])
  const form = useFields(verification, { code: Array(6).fill('') })
  const code = form.watch('code')
  const setCode = (v: string[]) => form.setValue('code', v)
  const onCode = (i: number, v: string) => {
    if (/^\d{6}$/.test(digits(v))) {
      setCode(digits(v).split(''))
      inputs.current[5]?.focus()
      return
    }
    const d = digits(v).replace(/\D/g, '').slice(-1)
    const next = [...code]
    next[i] = d
    setCode(next)
    if (d && i < 5) inputs.current[i + 1]?.focus()
  }

  return (
    <form onSubmit={form.handleSubmit(({ code }) => execute(code.join('')))}>
      <div className="otp" dir="ltr">
        {code.map((c, i) => (
          <input
            key={i}
            autoFocus={i === 0}
            ref={(el) => {
              inputs.current[i] = el
            }}
            inputMode="numeric"
            aria-label={tr('Verification digit') + ' ' + (i + 1)}
            autoComplete={i === 0 ? 'one-time-code' : 'off'}
            disabled={busy}
            onPaste={(event) => {
              event.preventDefault()
              const v = digits(event.clipboardData.getData('text')).trim()
              if (/^\d{6}$/.test(v)) {
                setCode(v.split(''))
                inputs.current[5]?.focus()
              }
            }}
            value={c}
            onFocus={(e) => e.target.select()}
            onChange={(e) => onCode(i, e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Backspace' && !c && i > 0) inputs.current[i - 1]?.focus()
            }}
          />
        ))}
      </div>
      {err && (
        <p role="alert" className="error" style={{ textAlign: 'center' }}>
          {err}
        </p>
      )}
      <div className="actions">
        <button
          className="btn"
          style={{ flex: 1 }}
          disabled={!online || busy || code.join('').length < 6}
          type="submit"
        >
          {tr('Confirm transfer')} {fmtMoney(amount)}
        </button>
        <button className="btn secondary" disabled={busy} type="button" onClick={back}>
          {tr('Back')}
        </button>
      </div>
    </form>
  )
}
