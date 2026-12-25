import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, csrfToken, type User } from './api/client'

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

  const loadMe = async () => {
    const { data } = await api<User>('/auth/me')
    setUser(data)
    return data
  }

  useEffect(() => {
    try {
      localStorage.removeItem('sada.token')
    } catch {
      /* no legacy storage */
    }
    if (!csrfToken()) return
    loadMe()
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const reset = () => setUser(null)
    window.addEventListener('session-expired', reset)
    return () => window.removeEventListener('session-expired', reset)
  }, [])

  const login = async (email: string, password: string, totp?: string) => {
    await api('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password, totp: totp || undefined }),
    })
    return loadMe()
  }
  const register = async (full_name: string, email: string, password: string) => {
    await api('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ full_name, email, password }),
    })
    return loadMe()
  }
  const logout = async () => {
    if (csrfToken()) {
      try {
        await api('/auth/logout', { method: 'POST' })
      } catch (e) {
        if (csrfToken()) {
          window.alert((e as Error).message)
          return
        }
      }
    }
    setUser(null)
  }

  return <Ctx.Provider value={{ user, loading, login, register, logout }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
