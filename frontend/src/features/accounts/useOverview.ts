import { useRead } from '@/shared/api/queries'
import { useAccount } from './Selection'
import { useAuth } from '@/app/AuthProvider'
export function useOverview(interval?: number) {
  const { user } = useAuth()
  const history = user?.permissions.includes('transfers.view_own') ?? false
  const support = user?.permissions.includes('tickets.manage') ?? false
  const { accounts, account } = useAccount(interval)
  const transfers = useRead(
    '/accounts/{account_id}/transfers',
    { account_id: account?.account_id ?? '' },
    { enabled: history && !!account, interval },
  )
  const tickets = useRead('/tickets', {}, { interval, enabled: support })
  return {
    account,
    transfers: transfers.data ?? [],
    tickets: tickets.data ?? [],
    error: accounts.error || transfers.error || tickets.error,
    loading:
      accounts.isPending || (support && tickets.isPending) || (history && !!account && transfers.isPending),
    retry: () => {
      void accounts.refetch()
      if (support) void tickets.refetch()
      if (history && account) void transfers.refetch()
    },
  }
}
