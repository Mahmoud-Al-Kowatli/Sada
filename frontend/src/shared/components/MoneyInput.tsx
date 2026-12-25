import { digits } from '@/shared/utilities/money'
interface Props {
  label: string
  value: string
  onValue: (v: string) => void
  disabled: boolean
  invalid: boolean
}
export function MoneyInput({ label, value, onValue, invalid, disabled }: Props) {
  return (
    <input
      className="mono"
      type="text"
      inputMode="decimal"
      aria-label={label}
      aria-invalid={invalid}
      value={value}
      onChange={(e) => onValue(digits(e.target.value))}
      required
      disabled={disabled}
    />
  )
}
