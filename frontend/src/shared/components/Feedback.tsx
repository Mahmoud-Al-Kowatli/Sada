import { tr } from '@/locales'
import { Component, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { RefreshCw } from 'lucide-react'
import { useOnline } from '@/shared/hooks/network'
export function Loading() {
  useTranslation()
  return (
    <div role="status" className="skeleton">
      {tr('Loading…')}
    </div>
  )
}
export function Failure({ error, retry }: { error: Error; retry?: () => unknown }) {
  useTranslation()

  return (
    <div className="error" role="alert">
      {error.message}
      {retry && (
        <button type="button" className="btn secondary" onClick={() => retry()}>
          <RefreshCw size={16} />
          {tr('Try again')}
        </button>
      )}
    </div>
  )
}
export function Offline() {
  useTranslation()

  const online = useOnline()
  return online ? null : (
    <div role="status" className="warn offline">
      {tr('Offline. Displayed information may be out of date.')}
    </div>
  )
}
export function Empty() {
  useTranslation()
  return <p className="hint">{tr('No results')}</p>
}
export function Pagination({
  page,
  onPage,
  more,
  busy = false,
}: {
  page: number
  onPage: (p: number) => void
  more: boolean
  busy?: boolean
}) {
  useTranslation()

  return page === 0 && !more ? null : (
    <nav className="actions" aria-label={tr('Pages')}>
      <button
        type="button"
        className="btn secondary"
        disabled={!page || busy}
        onClick={() => onPage(page - 1)}
      >
        {tr('Previous')}
      </button>
      <span aria-current="page">{page + 1}</span>
      <button
        type="button"
        className="btn secondary"
        disabled={!more || busy}
        onClick={() => onPage(page + 1)}
      >
        {tr('Next')}
      </button>
    </nav>
  )
}
export function RetryPage() {
  const { t } = useTranslation()
  return (
    <main role="alert" className="page">
      <h1>{t('loadFailed')}</h1>
      <button className="btn" onClick={() => location.reload()}>
        {t('retryPage')}
      </button>
    </main>
  )
}
export class Boundary extends Component<{ children: ReactNode }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? <RetryPage /> : this.props.children
  }
}
