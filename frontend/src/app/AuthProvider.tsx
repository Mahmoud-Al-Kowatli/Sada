import { tr } from '@/locales'
import { ApiError } from '@/shared/api/client'
import { useQueryClient } from '@tanstack/react-query'
import { useRef, useCallback } from 'react'
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, csrfToken, bindSession, type User } from '@/shared/api/client'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string, totp?: string) => Promise<User>
  register: (full_name: string, email: string, password: string) => Promise<User>
  logout: () => void
}

const Ctx = createContext<AuthState>(null!)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(!!csrfToken())

  const client = useQueryClient()
  const session = useRef(csrfToken())
  const channel = useRef<BroadcastChannel>()
  const [failed, setFailed] = useState(false)
  const [problem, setProblem] = useState('')
  const reset = useCallback(() => {
    setFailed(false)
    bindSession()
    session.current = undefined
    client.clear()
    setUser(null)
    setLoading(false)
    setProblem('')
  }, [client])
  const loadMe = useCallback(async () => {
    const token = csrfToken()
    const data = await client.fetchQuery({
      queryKey: ['auth', 'me'],
      staleTime: 0,
      queryFn: async ({ signal }) => (await api<User>('/auth/me', { signal })).data,
    })
    if (token !== csrfToken()) throw new DOMException('Session changed', 'AbortError')
    bindSession(token)
    session.current = token
    setUser(data)
    return data
  }, [client])
  useEffect(() => {
    try {
      localStorage.removeItem('sada.token')
    } catch {
      /* storage may be blocked */
    }
    let active = true
    if (csrfToken())
      void loadMe()
        .catch((e) => {
          if (active && session.current && (!(e instanceof ApiError) || e.status !== 401)) setFailed(true)
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    const check = () => {
      if (session.current && session.current !== csrfToken()) reset()
    }
    if (typeof BroadcastChannel !== 'undefined') {
      channel.current = new BroadcastChannel('sada-auth')
      channel.current.onmessage = check
    }
    const expire = () => {
      reset()
      setProblem(tr('Your session ended. Sign in again.'))
    }
    window.addEventListener('session-expired', expire)
    window.addEventListener('focus', check)
    document.addEventListener('visibilitychange', check)
    return () => {
      active = false
      bindSession()
      channel.current?.close()
      window.removeEventListener('session-expired', expire)
      window.removeEventListener('focus', check)
      document.removeEventListener('visibilitychange', check)
    }
  }, [loadMe, reset])
  function changed() {
    reset()
    channel.current?.postMessage('changed')
    return loadMe()
  }
  const login = async (email: string, password: string, totp?: string) => {
    await api('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password, totp: totp || undefined }),
    })
    return changed()
  }
  const register = async (full_name: string, email: string, password: string) => {
    await api('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ full_name, email, password }),
    })
    return changed()
  }
  const logout = async () => {
    if (csrfToken()) {
      try {
        await api('/auth/logout', { method: 'POST' })
      } catch (e) {
        if (csrfToken()) {
          setProblem((e as Error).message)
          return
        }
      }
    }
    reset()
    channel.current?.postMessage('changed')
  }

  if (failed)
    return (
      <main className="page" role="alert">
        <p>{tr('We could not load your session.')}</p>
        <button className="btn" onClick={() => window.location.reload()}>
          {tr('Try again')}
        </button>
      </main>
    )
  return (
    <Ctx.Provider value={{ user, loading, login, register, logout }}>
      {problem && (
        <div className="error" role="alert">
          {problem}
        </div>
      )}
      {children}
    </Ctx.Provider>
  )
}

export const useAuth = () => useContext(Ctx)
