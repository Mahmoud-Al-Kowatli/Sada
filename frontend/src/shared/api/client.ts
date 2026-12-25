export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
  }
}

import type { components, paths } from './generated'
import { translateError } from './errors'
export type Schema = components['schemas']
export type User = Schema['UserOut']
export type Account = Schema['AccountOut']
export type Transfer = Schema['TransferOut']
export type Precheck = Schema['TransferPrecheckOut']
export type Ticket = Schema['TicketOut']
export type Operation = keyof paths
export type JsonInput<
  Path extends Operation,
  Verb extends keyof paths[Path] = 'post',
> = paths[Path][Verb] extends { requestBody: { content: { 'application/json': infer Body } } } ? Body : never
export type Result<
  Path extends Operation,
  Verb extends keyof paths[Path] = 'get',
> = paths[Path][Verb] extends { responses: { 200: { content: { 'application/json': infer Data } } } }
  ? Data
  : never
const BASE = '/api/v1'

export function csrfToken() {
  return document.cookie
    .split('; ')
    .find((value) => value.startsWith('sada_csrf='))
    ?.slice('sada_csrf='.length)
}

// Bind requests from the visible account to its CSRF cookie. Clearing the session
// also aborts imperative work such as an evidence download or an outstanding write.
let boundToken: string | undefined
let lifetime = new AbortController()
export function bindSession(token?: string) {
  lifetime.abort()
  lifetime = new AbortController()
  boundToken = token
}
let pending: { token: string; task: Promise<boolean> } | undefined
async function refresh() {
  const token = csrfToken()
  if (!token) return false
  const renew = async () => {
    if (csrfToken() !== token) return false
    const result = await fetch(BASE + '/auth/refresh', {
      signal: lifetime.signal,
      method: 'POST',
      headers: { 'X-Sada-Client': 'web', 'X-CSRF-Token': token },
    }).catch(() => {
      throw new ApiError(0, 'NETWORK', translateError('NETWORK'))
    })
    if (!result.ok && ![401, 403].includes(result.status))
      throw new ApiError(result.status, 'NETWORK', translateError('NETWORK'))
    return result.ok && token === csrfToken()
  }
  // Serialize rotation across tabs, and coalesce parallel 401 responses within one tab.
  const serialized = async (): Promise<boolean> =>
    navigator.locks ? await navigator.locks.request('sada-session', renew) : renew()
  if (pending?.token === token) return pending.task
  const task = serialized().finally(() => {
    if (pending?.task === task) pending = undefined
  })
  pending = { token, task }
  return task
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  headers.set('X-Sada-Client', 'web')
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type'))
    headers.set('Content-Type', 'application/json')
  const csrf = csrfToken()
  if (boundToken && boundToken !== csrf) {
    window.dispatchEvent(new Event('session-expired'))
    throw new DOMException('Session changed', 'AbortError')
  }
  const signal = init.signal ?? lifetime.signal
  if (csrf) headers.set('X-CSRF-Token', csrf)
  const send = async () => {
    if (csrf !== csrfToken()) throw new DOMException('Session changed', 'AbortError')
    try {
      const response = await fetch(BASE + path, { ...init, headers, signal, credentials: 'same-origin' })
      if (csrf !== csrfToken() && !path.startsWith('/auth/'))
        throw new DOMException('Session changed', 'AbortError')
      return response
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') throw error
      throw new ApiError(0, 'NETWORK', translateError('NETWORK'))
    }
  }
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
    if (
      res.status === 401 &&
      (!csrfToken() || csrf === csrfToken()) &&
      (
        await res
          .clone()
          .json()
          .catch(() => null)
      )?.code === 'UNAUTHORIZED'
    )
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
    throw new ApiError(res.status, 'NETWORK', translateError('NETWORK'))
  }
  if (!res.ok) {
    throw new ApiError(res.status, body?.code ?? 'HTTP_ERROR', translateError(body?.code, body?.message))
  }
  return { data: body as T, status: res.status }
}
