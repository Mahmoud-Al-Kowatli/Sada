import { request } from '@/shared/api/client'
import { translateError } from '@/shared/api/errors'
import { buildPath, useRead } from '@/shared/api/queries'
import { tr } from '@/locales'

export const route = '/accounts/{account_id}/statement'
export function useStatement(account_id: string, filters: string, page: number) {
  const query = new URLSearchParams(filters)
  query.set('limit', '25')
  query.set('offset', String(page * 25))
  return useRead(route, { account_id }, { query, fresh: 0 })
}
export async function download(account_id: string, filters: string, locale: string, format: 'csv' | 'pdf') {
  const query = new URLSearchParams(filters)
  query.set('format', format)
  query.set('locale', locale)
  const response = await request(buildPath(route, { account_id }, query))
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}))
    throw new Error(translateError(detail.code, detail.message))
  }
  if (
    response.headers.get('content-type')?.split(';')[0] !==
    (format === 'pdf' ? 'application/pdf' : 'text/csv')
  )
    throw new Error(tr('Unable to download this statement.'))
  const href = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  try {
    link.href = href
    link.download = 'SADA-statement.' + format
    link.click()
  } finally {
    setTimeout(() => URL.revokeObjectURL(href), 1000)
  }
}
