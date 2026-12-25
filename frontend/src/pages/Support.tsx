import { useEffect, useState, type FormEvent } from 'react'
import { Recording } from '../components/Recording'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, api, fmtDate, type Account, type Ticket, type Transfer, fmtMoney } from '../api/client'
import { Chip } from '../components/Layout'
import { REQUEST_AR } from './Home'

export function TicketsList() {
  const [error, setError] = useState('')
  const [page, setPage] = useState(0)
  const [rows, setRows] = useState<Ticket[]>([])
  useEffect(() => {
    let current = true
    let timer = 0
    setError('')
    setRows([])
    const load = async () => {
      try {
        const { data } = await api<Ticket[]>('/tickets?limit=51&offset=' + 50 * page)
        if (!current) return
        setRows(data)
        if (data.some((t) => t.assessment_status === 'PENDING')) timer = window.setTimeout(load, 2500)
      } catch {
        if (current) setError('تعذر تحميل الطلبات')
      }
    }
    load()
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [page])
  return (
    <>
      <div className="crumbs">الرئيسية / تذاكر الدعم</div>
      <h1>تذاكر الدعم</h1>
      <p className="lead">طلباتك الحساسة وتحديثاتها في مكان واحد.</p>
      <Link to="/support/new" className="btn">
        طلب دعم حساس جديد
      </Link>
      <div className="card" style={{ marginTop: 24 }}>
        {error && <p className="error">{error}</p>}
        <table>
          <thead>
            <tr>
              <th>رقم التذكرة</th>
              <th>نوع الطلب</th>
              <th>الحالة</th>
              <th>التقييم الصوتي</th>
              <th>تاريخ الطلب</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 50).map((t) => (
              <tr key={t.ticket_id}>
                <td className="mono">{t.reference}</td>
                <td>{REQUEST_AR[t.request_type] ?? t.request_type}</td>
                <td>
                  <Chip s={t.status} />
                  {t.case_reference && <div className="hint mono">{t.case_reference}</div>}
                </td>
                <td className="hint">{t.assessment_status ?? '—'}</td>
                <td>{fmtDate(t.created_at)}</td>
              </tr>
            ))}
            {!rows.length && (
              <tr>
                <td colSpan={5} className="hint">
                  لا توجد طلبات بعد.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        {(page > 0 || rows.length > 50) && (
          <div className="actions">
            <button className="btn secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>
              السابق
            </button>
            <span>{page + 1}</span>
            <button className="btn secondary" disabled={rows.length <= 50} onClick={() => setPage(page + 1)}>
              التالي
            </button>
          </div>
        )}
      </div>
      <div className="card soft" style={{ marginTop: 16 }}>
        <strong>كل طلب يُتابع برقم مرجعي واضح</strong>
        <p className="hint">
          حالة «مُرسل» تعني أن طلبك وصل. حالة «قيد المراجعة» تعني أن موظفاً مختصاً يراجع الأدلة قبل اعتماد أي
          تغيير.
        </p>
      </div>
    </>
  )
}

export function NewTicket() {
  const nav = useNavigate()
  const [acc, setAcc] = useState<Account | null>(null)
  const [params] = useSearchParams()
  const [type, setType] = useState(params.get('type') === 'UPDATE_CONTACT' ? 'UPDATE_CONTACT' : 'RAISE_LIMIT')
  const [value, setValue] = useState('')
  const [held, setHeld] = useState<Transfer[]>([])
  const [desc, setDesc] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [agree, setAgree] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<Ticket | null>(null)

  useEffect(() => {
    api<Account[]>('/accounts')
      .then(async ({ data: [a] }) => {
        setAcc(a)
        const history = await api<Transfer[]>('/accounts/' + a.account_id + '/transfers')
        setHeld(
          history.data.filter((t) => t.status === 'HELD' && t.source_account_number === a.account_number),
        )
      })
      .catch(() => setErr('تعذر تحميل الحساب أو التحويلات'))
  }, [])

  useEffect(() => {
    if (!done || done.assessment_status !== 'PENDING') return
    let active = true
    const timer = window.setTimeout(() => {
      api<Ticket>('/tickets/' + done.ticket_id)
        .then(({ data }) => {
          if (active) setDone(data)
        })
        .catch(() => setErr('تعذّر تحديث الحالة، تابع التذكرة في قائمة الطلبات'))
    }, 2500)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [done])
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!acc || !file) return
    setErr('')
    setBusy(true)
    const fd = new FormData()
    fd.append('account_id', acc.account_id)
    fd.append('request_type', type)
    fd.append('description', desc)
    fd.append('file', file)
    fd.append('consent', String(agree))
    fd.append(
      type === 'RAISE_LIMIT'
        ? 'requested_limit'
        : type === 'UPDATE_CONTACT'
          ? 'requested_phone'
          : 'related_transfer_id',
      value,
    )
    try {
      setDone((await api<Ticket>('/tickets', { method: 'POST', body: fd })).data)
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : 'تعذر الاتصال بالخادم')
    } finally {
      setBusy(false)
    }
  }

  if (done)
    return (
      <div className="card result" style={{ maxWidth: 640, margin: '40px auto' }}>
        <Chip s={done.status} />
        <h1 style={{ marginTop: 12 }}>تم حفظ طلبك وتسجيلك الصوتي</h1>
        <div className="hint">رقم التذكرة</div>
        <div className="ref mono">{done.reference}</div>
        <div className="card warn" style={{ textAlign: 'start' }}>
          <strong>ماذا يحدث الآن؟</strong>
          {err && <p className="error">{err}</p>}
          <p>
            {done.status === 'ASSESSING'
              ? 'جارٍ تقييم التسجيل. يمكنك مغادرة هذه الشاشة ومتابعة التذكرة لاحقاً.'
              : done.status === 'PENDING_REVIEW'
                ? 'طلبك يحتاج إلى مراجعة إضافية من موظف مختص قبل تطبيقه. تابع الحالة في الإشعارات.'
                : 'طلبك وصل وسيُعالج ضمن مسار الدعم المعتاد.'}
          </p>
          <p className="hint">
            التقييم الصوتي: {done.assessment_status ?? '—'}. المؤشر الصوتي مساعد للمراجعة البشرية وليس حكماً
            نهائياً.
          </p>
        </div>
        <div className="actions" style={{ justifyContent: 'center' }}>
          <button className="btn" onClick={() => nav('/support')}>
            متابعة التذكرة
          </button>
          <Link className="btn secondary" to="/">
            العودة للرئيسية
          </Link>
        </div>
      </div>
    )

  return (
    <>
      <div className="crumbs">الرئيسية / تذاكر الدعم</div>
      <h1>طلب دعم حساس</h1>
      <p className="lead">أكّد طلبك صوتياً لحماية التغييرات المهمة على حسابك.</p>
      <div className="grid grid-main">
        <form className="card" onSubmit={submit}>
          <h3>تفاصيل الطلب</h3>
          <div className="field">
            <label>نوع الطلب</label>
            <select
              aria-label="نوع الطلب"
              value={type}
              onChange={(e) => {
                setType(e.target.value)
                setValue('')
                setDesc('')
                setFile(null)
                setAgree(false)
              }}
            >
              {Object.entries(REQUEST_AR).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          {type === 'RAISE_LIMIT' ? (
            <label className="field">
              الحد اليومي المطلوب بالريال
              <input
                type="number"
                required
                step="0.01"
                min={Number(acc?.daily_limit ?? 0) + 0.01}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
              <span className="hint">الحد الحالي {acc && fmtMoney(acc.daily_limit)}</span>
            </label>
          ) : type === 'UPDATE_CONTACT' ? (
            <label className="field">
              رقم الهاتف الجديد
              <input
                dir="ltr"
                type="tel"
                required
                maxLength={16}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
          ) : (
            <label className="field">
              التحويل المعلّق
              <select required value={value} onChange={(e) => setValue(e.target.value)}>
                <option value="">
                  {held.length ? 'اختر التحويل' : 'لا توجد تحويلات معلّقة ضمن آخر 50 تحويلاً'}
                </option>
                {held.map((t) => (
                  <option key={t.transfer_id} value={t.transfer_id}>
                    {t.reference} · {t.destination_name} · {fmtMoney(t.amount)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="field">
            <label>وصف الطلب</label>
            <textarea
              aria-label="وصف الطلب"
              maxLength={2000}
              rows={4}
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              required
              minLength={5}
            />
          </div>
          <h3>التأكيد الصوتي</h3>
          <p className="hint">
            اقرأ «أنا صاحب الحساب، أؤكد طلب {REQUEST_AR[type]} لدى صدى» واذكر تفاصيل التغيير.
          </p>
          <Recording key={type} file={file} select={setFile} />
          <label style={{ fontSize: 13, display: 'flex', gap: 8, marginBottom: 16 }}>
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> أوافق على
            استخدام التسجيل للتحقق من طلبي والاحتفاظ به وفق سياسة الخصوصية
          </label>
          {err && <p className="error">{err}</p>}
          <button className="btn block" disabled={busy || !agree || !file || !acc || !value}>
            إرسال الطلب بأمان
          </button>
        </form>
        <aside>
          <div className="card">
            <h3>صوتك لتأكيد طلبك فقط</h3>
            <p className="hint">
              نسجّل موافقتك على الطلب الحساس ونستخدم إشارات مساعدة لفحص سلامة التسجيل. عند الحاجة، يراجع موظف
              مختص طلبك.
            </p>
            <strong style={{ fontSize: 13 }}>للحصول على تسجيل واضح</strong>
            <ul className="hint">
              <li>اختر مكاناً هادئاً وتحدث بصوت طبيعي.</li>
              <li>لا تذكر كلمة المرور أو رمز التحقق.</li>
            </ul>
          </div>
          <div className="card warn" style={{ marginTop: 16 }}>
            <strong>التسجيل المباشر من المتصفح</strong>
            <p className="hint">
              يتطلب إذن الميكروفون واتصال HTTPS أو تشغيل المنصة محلياً. يمكنك الاستماع قبل الإرسال.
            </p>
          </div>
        </aside>
      </div>
    </>
  )
}
