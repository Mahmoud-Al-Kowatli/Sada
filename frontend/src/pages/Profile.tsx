import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { api, fmtDate, type Account, type Ticket, type Transfer } from '../api/client'
import { SessionControls } from '../components/SessionControls'
import { Chip } from '../components/Layout'
import { REQUEST_AR } from './Home'

export function Profile() {
  const { user, logout } = useAuth()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    try {
      await api('/auth/password', {
        method: 'PUT',
        body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))),
      })
      logout()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <h1>ملفي الشخصي</h1>
      <div className="grid grid-2">
        <section className="card">
          <h3>{user?.full_name}</h3>
          <p>{user?.email}</p>
          {user?.roles.includes('CUSTOMER') && (
            <>
              <p>
                الهاتف <bdi>{user.contact_phone ?? 'غير مسجّل'}</bdi>
              </p>
              <Link className="btn secondary" to="/support/new?type=UPDATE_CONTACT">
                طلب تحديث بيانات التواصل
              </Link>
            </>
          )}
        </section>
        <form className="card" onSubmit={change}>
          <h3>تغيير كلمة المرور</h3>
          <label className="field">
            كلمة المرور الحالية
            <input type="password" required name="current_password" autoComplete="current-password" />
          </label>
          <label className="field">
            كلمة المرور الجديدة
            <input
              type="password"
              required
              minLength={8}
              maxLength={128}
              name="new_password"
              autoComplete="new-password"
            />
          </label>
          <p className="hint">
            8 أحرف على الأقل مع رقم ورمز. بعد الحفظ ستحتاج إلى تسجيل الدخول من جديد على كل الأجهزة.
          </p>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="btn" disabled={busy}>
            تغيير كلمة المرور
          </button>
        </form>
      </div>
      <SessionControls />
    </>
  )
}

type Update = { reference: string; label: string; status: string; at: string; link: string }
export function Activity() {
  const [rows, setRows] = useState<Update[]>()
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    async function refresh() {
      try {
        const {
          data: [account],
        } = await api<Account[]>('/accounts')
        const [{ data: transfers }, { data: tickets }] = await Promise.all([
          api<Transfer[]>('/accounts/' + account.account_id + '/transfers'),
          api<Ticket[]>('/tickets'),
        ])
        const updates = [
          ...transfers.map((t) => ({
            reference: t.reference,
            label: t.source_account_number === account.account_number ? 'تحويل صادر' : 'تحويل وارد',
            status: t.status,
            at: t.completed_at ?? t.created_at,
            link: '/transfers',
          })),
          ...tickets.map((t) => ({
            reference: t.reference,
            label: REQUEST_AR[t.request_type],
            status: t.status,
            at: t.created_at,
            link: '/support',
          })),
        ]
        if (active) {
          setRows(updates.sort((a, b) => b.at.localeCompare(a.at)))
          setError('')
        }
      } catch (e) {
        if (active) setError((e as Error).message)
      }
    }
    refresh()
    const timer = setInterval(refresh, 15000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])
  return (
    <>
      <h1>الإشعارات</h1>
      <p className="lead">الحالة الحالية لطلباتك وآخر 50 تحويلاً. تُحدّث القائمة كل 15 ثانية.</p>
      {error && <p className="error">{error}</p>}
      <section className="card">
        {rows?.map((r) => (
          <div key={r.reference} className="update">
            <Link to={r.link}>
              {r.label} · <bdi>{r.reference}</bdi>
            </Link>
            <Chip s={r.status} />
            <span className="hint">{fmtDate(r.at)}</span>
          </div>
        ))}
        {rows?.length === 0 && 'لا توجد إشعارات بعد'}
      </section>
    </>
  )
}
