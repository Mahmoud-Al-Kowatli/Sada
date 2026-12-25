import { createContext, useContext, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import type { Account } from '@/shared/api/client'
import { useRead } from '@/shared/api/queries'
const Context = createContext<{ id?: string; select: (id: string) => void }>({ select: () => {} })
export function Selection({ children }: { children: ReactNode }) {
  const [id, select] = useState<string>()
  return <Context.Provider value={{ id, select }}>{children}</Context.Provider>
}
export function useAccount(interval?: number) {
  const { id, select } = useContext(Context)
  const accounts = useRead('/accounts', {}, { interval })
  const account = accounts.data?.find((a) => a.account_id === id) ?? accounts.data?.[0]
  return { account, accounts, select }
}
export function AccountSelect({
  value,
  change,
  disabled,
}: {
  value?: Account
  change?: (id: string) => void
  disabled?: boolean
}) {
  useTranslation()
  const { accounts, account, select } = useAccount()
  return (
    <div className="field account-select">
      <label htmlFor="selected-account">{tr('Selected account')}</label>
      <select
        id="selected-account"
        className="mono"
        disabled={disabled}
        value={(value ?? account)?.account_id}
        onChange={(e) => {
          select(e.target.value)
          change?.(e.target.value)
        }}
      >
        {accounts.data?.map((a) => (
          <option key={a.account_id} value={a.account_id}>
            •••• {a.account_number.slice(-4)} · {a.currency}
          </option>
        ))}
      </select>
    </div>
  )
}
