import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { useDebounced } from '@/shared/hooks/debounce'
import { Empty, Failure, Loading, Pagination } from '@/shared/components/Feedback'
import type { Saved } from './BeneficiaryForm'
export function Directory({ children }: { children: (item: Saved) => ReactNode }) {
  useTranslation()
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const q = useDebounced(search)
  const size = 6
  const list = useRead(
    '/beneficiaries',
    {},
    { query: new URLSearchParams({ q, limit: String(size + 1), offset: String(page * size) }), fresh: 0 },
  )
  return (
    <>
      <div className="field">
        <label htmlFor="recipient-search">{tr('Search by name, nickname or account number')}</label>
        <input
          id="recipient-search"
          type="search"
          maxLength={100}
          value={search}
          onChange={(e) => {
            setSearch(e.target.value)
            setPage(0)
          }}
        />
      </div>
      {list.error ? (
        <Failure error={list.error} retry={list.refetch} />
      ) : !list.data || q !== search ? (
        <Loading />
      ) : (
        <>
          {list.data.length ? (
            <div className="grid grid-2">{list.data.slice(0, size).map(children)}</div>
          ) : (
            <Empty />
          )}
          <Pagination page={page} onPage={setPage} more={list.data.length > size} />
        </>
      )}
    </>
  )
}
export function Recipient({ item }: { item: Saved }) {
  return (
    <>
      <strong dir="auto">{item.nickname}</strong>
      <span dir="auto">{item.full_name}</span>
      <bdi className="mono">
        •••• {item.account_number.slice(-4)} · {item.currency}
      </bdi>
    </>
  )
}
export function BeneficiaryPicker({ choose }: { choose: (id: string) => void }) {
  return (
    <Directory>
      {(item) => (
        <button
          key={item.beneficiary_id}
          className="btn secondary recipient"
          type="button"
          onClick={() => choose(item.beneficiary_id)}
        >
          <Recipient item={item} />
        </button>
      )}
    </Directory>
  )
}
