import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDate } from '../api/client'
import { useAuth } from '../auth'

type Device = { device: string; session_id: string; current: boolean; created_at: string }
function fields(e: FormEvent<HTMLFormElement>) {
  e.preventDefault()
  return Object.fromEntries(Array.from(new FormData(e.currentTarget)).filter(([, value]) => value !== ''))
}
function PasswordFields({ factor = false }: { factor?: boolean }) {
  return (
    <>
      <label className="field">
        تأكيد كلمة المرور
        <input required type="password" name="password" autoComplete="current-password" />
      </label>
      {factor && (
        <label className="field">
          رمز تطبيق المصادقة
          <input required pattern="[0-9]{6}" name="totp" inputMode="numeric" autoComplete="one-time-code" />
        </label>
      )}
    </>
  )
}
export function SessionControls() {
  const { user, logout } = useAuth()
  const [devices, setDevices] = useState<Device[]>([])
  const [notice, setNotice] = useState('')
  const [secret, setSecret] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => api<Device[]>('/auth/sessions').then(({ data }) => setDevices(data))
  useEffect(() => {
    load().catch((e) => setNotice(e.message))
  }, [])
  async function submit(path: string, values?: Record<string, FormDataEntryValue>) {
    setBusy(true)
    setNotice('')
    try {
      const { data } = await api<{ uri: string } | null>('/auth/' + path, {
        method: path.startsWith('sessions/') ? 'DELETE' : 'POST',
        body: JSON.stringify(values),
      })
      if (path === 'totp/enroll' && data) setSecret(new URL(data.uri).searchParams.get('secret') ?? '')
      else if (path.startsWith('totp/') || path === 'logout-all') logout()
      else if (path === 'email/verify') window.location.reload()
      else if (path.startsWith('sessions/')) await load()
      else
        setNotice(
          path === 'reauth' ? 'تم تأكيد الهوية. يمكنك متابعة الإجراء.' : 'تم طلب رمز التحقق عبر البريد.',
        )
    } catch (e) {
      setNotice((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3>أمان الحساب والجلسات</h3>
      {notice && <p role="status">{notice}</p>}
      <div className="grid grid-2">
        <div>
          {devices.map((s) => (
            <div className="update" key={s.session_id}>
              <bdi className="hint">{s.device}</bdi>
              <span>{fmtDate(s.created_at)}</span>
              {s.current ? (
                <strong>هذه الجلسة</strong>
              ) : (
                <button
                  disabled={busy}
                  className="btn secondary"
                  onClick={() => submit('sessions/' + s.session_id)}
                >
                  إنهاء الجلسة
                </button>
              )}
            </div>
          ))}
          <button className="btn secondary" disabled={busy} onClick={() => submit('logout-all')}>
            تسجيل الخروج من جميع الأجهزة
          </button>
          {user?.roles.includes('SYSTEM_ADMIN') && (
            <form
              onSubmit={(e) => {
                submit('reauth', fields(e))
                e.currentTarget.reset()
              }}
            >
              <h4>تأكيد الهوية للإدارة</h4>
              <PasswordFields factor={user.mfa_enabled} />
              <button className="btn" disabled={busy}>
                تأكيد الهوية
              </button>
            </form>
          )}
        </div>
        <div>
          <details>
            <summary>تطبيق المصادقة · {user?.mfa_enabled ? 'مفعّل' : 'غير مفعّل'}</summary>
            {secret && (
              <p>
                أضف هذا المفتاح إلى تطبيق المصادقة خلال عشر دقائق. احتفظ به سرياً وأدخل الرمز للتفعيل.{' '}
                <bdi>{secret}</bdi>
              </p>
            )}
            <form
              onSubmit={(e) => {
                submit(user?.mfa_enabled ? 'totp/disable' : secret ? 'totp/enable' : 'totp/enroll', fields(e))
                e.currentTarget.reset()
              }}
            >
              <PasswordFields factor={!!secret || user?.mfa_enabled} />
              <p className="hint">بعد تغيير التفعيل ستنتهي جميع الجلسات.</p>
              <button className="btn" disabled={busy}>
                {user?.mfa_enabled ? 'تعطيل المصادقة' : secret ? 'تفعيل المصادقة' : 'إعداد تطبيق المصادقة'}
              </button>
            </form>
          </details>
          {user?.email_verified ? (
            <p>البريد موثّق</p>
          ) : (
            <details>
              <summary>توثيق البريد الإلكتروني</summary>
              <button className="btn secondary" disabled={busy} onClick={() => submit('email/request')}>
                طلب رمز التوثيق
              </button>
              <form onSubmit={(e) => submit('email/verify', fields(e))}>
                <label className="field">
                  رمز البريد
                  <input required autoComplete="off" name="token" />
                </label>
                <button disabled={busy} className="btn">
                  توثيق
                </button>
              </form>
            </details>
          )}
        </div>
      </div>
    </div>
  )
}

export function Recover() {
  const [notice, setNotice] = useState(''),
    [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>, step: 'forgot' | 'reset') {
    const body = JSON.stringify(fields(e))
    const form = e.currentTarget
    setBusy(true)
    try {
      await api('/auth/password/' + step, { method: 'POST', body })
      form.reset()
      setNotice(
        step === 'forgot'
          ? 'إذا كان البريد مسجّلاً وخدمة البريد متاحة سيصلك رمز صالح لمدة 15 دقيقة.'
          : 'تم تحديث كلمة المرور. سجّل الدخول من جديد.',
      )
    } catch (err) {
      setNotice((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="page">
      <h1>استعادة كلمة المرور</h1>
      <p role="status">{notice}</p>
      <div className="grid grid-2">
        <form className="card" onSubmit={(e) => submit(e, 'forgot')}>
          <label className="field">
            البريد الإلكتروني
            <input type="email" name="email" required />
          </label>
          <button className="btn" disabled={busy}>
            طلب رمز الاستعادة
          </button>
        </form>
        <form className="card" onSubmit={(e) => submit(e, 'reset')}>
          <label className="field">
            رمز الاستعادة
            <input required name="token" autoComplete="off" />
          </label>
          <label className="field">
            كلمة المرور الجديدة
            <input type="password" required name="new_password" autoComplete="new-password" />
          </label>
          <label className="field">
            رمز المصادقة عند تفعيله
            <input name="totp" pattern="[0-9]{6}" />
          </label>
          <button className="btn" disabled={busy}>
            تحديث كلمة المرور
          </button>
        </form>
      </div>
      <Link to="/login">العودة لتسجيل الدخول</Link>
    </main>
  )
}
