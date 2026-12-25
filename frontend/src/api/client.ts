export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
  }
}

const BASE = '/api/v1'

export function csrfToken() {
  return document.cookie
    .split('; ')
    .find((value) => value.startsWith('sada_csrf='))
    ?.slice('sada_csrf='.length)
}

let pending: Promise<boolean> | undefined
async function refresh() {
  const token = csrfToken()
  if (!token) return false
  const renew = async () => {
    if (!csrfToken()) return false
    const result = await fetch(BASE + '/auth/refresh', {
      method: 'POST',
      headers: { 'X-Sada-Client': 'web', 'X-CSRF-Token': csrfToken()! },
    })
    return result.ok
  }
  // Serialize rotation across tabs, and coalesce parallel 401 responses within one tab.
  const serialized = async (): Promise<boolean> =>
    navigator.locks ? await navigator.locks.request('sada-session', renew) : renew()
  pending ??= serialized().finally(() => {
    pending = undefined
  })
  return pending
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  headers.set('X-Sada-Client', 'web')
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type'))
    headers.set('Content-Type', 'application/json')
  const csrf = csrfToken()
  if (csrf) headers.set('X-CSRF-Token', csrf)
  const send = () => fetch(BASE + path, { ...init, headers, credentials: 'same-origin' })
  let res = await send()
  if (
    res.status === 401 &&
    (
      await res
        .clone()
        .json()
        .catch(() => null)
    )?.code === 'UNAUTHORIZED'
  ) {
    if (csrf && csrf === csrfToken() && (await refresh())) res = await send()
    if (res.status === 401 && (!csrfToken() || csrf === csrfToken()))
      window.dispatchEvent(new Event('session-expired'))
  }
  return res
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<{ data: T; status: number }> {
  const res = await request(path, init)
  const text = await res.text()
  let body
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    throw new ApiError(res.status, 'NETWORK', 'تعذر الاتصال بالخادم')
  }
  if (!res.ok) {
    throw new ApiError(res.status, body?.code ?? 'HTTP_ERROR', body?.message ?? 'حدث خطأ غير متوقع')
  }
  return { data: body as T, status: res.status }
}

// ---- types (mirror backend schemas) ----
export interface User {
  email_verified: boolean
  mfa_enabled: boolean
  permissions: string[]
  user_id: string
  full_name: string
  email: string
  contact_phone?: string | null
  roles: string[]
}
export interface Account {
  account_id: string
  account_number: string
  currency: string
  available_balance: string
  frozen_balance: string
  daily_limit: string
  daily_used: string
  status: string
}
export interface Transfer {
  transfer_id: string
  reference: string
  amount: string
  status: 'COMPLETED' | 'HELD' | 'CANCELLED' | 'REVERSED'
  source_name: string
  source_account_number: string
  destination_account_number: string
  destination_name: string | null
  note: string | null
  created_at: string
  completed_at: string | null
  triggered_rules: string[]
  case_reference: string | null
}
export interface Ticket {
  requested_limit: string | null
  requested_phone: string | null
  related_transfer_id: string | null
  consent_at: string | null
  ticket_id: string
  reference: string
  request_type: string
  description: string
  status: string
  created_at: string
  assessment_status: string | null
  spoof_score: string | null
  case_reference: string | null
}
export interface Precheck {
  duplicate_warning: boolean
  ok: boolean
  destination_name: string
  otp_id: string
  dev_otp_code: string | null
}

export const fmtMoney = (v: string | number, currency = 'ر.س') =>
  `${Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`
export const fmtDate = (iso: string) =>
  new Date(/(Z|[+-]\d{2}:\d{2})$/.test(iso) ? iso : iso + 'Z').toLocaleString('ar-SA-u-nu-latn', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
