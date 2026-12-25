import { useEffect, useState } from 'react'
import { NavLink, Navigate, useParams } from 'react-router-dom'
import { api, fmtDate, fmtMoney, type User } from '../api/client'
import { useAuth } from '../auth'

const sections: Record<string, string> = {
  settings: 'إعدادات المخاطر',
  users: 'المستخدمون والصلاحيات',
  audit: 'سجل التدقيق',
  ledger: 'دفتر الأستاذ',
  models: 'تقييم النماذج',
  receipts: 'محاكي المؤسسة',
}
const captions: Record<string, string> = {
  'risk.audio_threshold': 'عتبة المراجعة الصوتية',
  'risk.audio_alert_threshold': 'عتبة التنبيه الصوتي',
  'risk.large_amount_review': 'مبلغ التحويل الكبير',
  'risk.new_destination_review_amount': 'مبلغ المراجعة لمستفيد جديد',
  'risk.repeated_attempts_window_min': 'نافذة المحاولات بالدقائق',
  'risk.repeated_attempts_count': 'عدد المحاولات',
  'account.default_daily_limit': 'الحد اليومي للحسابات الجديدة',
  'audio.retention_days': 'الاحتفاظ بالصوت بالأيام',
}
type Settings = { settings: Record<string, string> }
type EventRow = {
  audit_id: string
  actor_name: string | null
  entity_type: string
  entity_id: string
  event_type: string
  event_details: string
  created_at: string
}
type Tx = {
  ledger_tx_id: string
  transaction_type: string
  status: string
  reversal_of_id: string | null
  posted_at: string
  entries: { account_id: string; entry_type: string; amount: string }[]
}
type Report = {
  model_version: string
  conditions: { condition: string; eer: number; auc: number; confusion_matrix: number[][] }[]
}

function useAdmin<T>(path: string) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const load = async () => setData((await api<T>('/admin/' + path)).data)
  useEffect(() => {
    let active = true
    setError('')
    setData(undefined)
    api<T>('/admin/' + path)
      .then(({ data }) => {
        if (active) setData(data)
      })
      .catch((e) => {
        if (active) setError(e.message)
      })
    return () => {
      active = false
    }
  }, [path])
  async function save(url: string, body?: unknown) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await api('/admin/' + url, { method: body ? 'PUT' : 'POST', body: JSON.stringify(body) })
      setMessage('تم الحفظ وتسجيل الإجراء في سجل التدقيق')
      await load()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const notice = (
    <div aria-live="polite">
      {error ? (
        <p className="error">{error}</p>
      ) : message ? (
        <p className="verified">{message}</p>
      ) : !data ? (
        'جارٍ التحميل…'
      ) : null}
    </div>
  )
  return { data, notice, save, busy }
}

function SettingsPanel() {
  const { data, notice, save, busy } = useAdmin<Settings>('settings')
  return (
    <>
      {notice}
      <p className="hint">
        عتبة المراجعة أقل من عتبة التنبيه. القيم الصوتية بين 0 و1. يُحفظ كل إعداد بشكل مستقل.
      </p>
      <div className="grid grid-2">
        {Object.entries(data?.settings ?? {}).map(([key, value]) => (
          <form
            key={key + value}
            className="card"
            onSubmit={(e) => {
              e.preventDefault()
              save('settings', { key, value: new FormData(e.currentTarget).get('value') })
            }}
          >
            <label className="field">
              {captions[key] ?? key}
              <input
                dir="ltr"
                name="value"
                type="number"
                required
                defaultValue={value}
                min={key.startsWith('risk.audio') ? 0 : 0.01}
                step="any"
              />
            </label>
            <button className="btn secondary" disabled={busy}>
              حفظ
            </button>
          </form>
        ))}
      </div>
    </>
  )
}

const roles = { CUSTOMER: 'عميل', REVIEW_EMPLOYEE: 'مراجع', SYSTEM_ADMIN: 'مدير' }
function Users() {
  const { user } = useAuth()
  const [page, setPage] = useState(0)
  const [filter, setFilter] = useState('')
  const {
    data = [],
    notice,
    save,
    busy,
  } = useAdmin<User[]>('users?limit=51&offset=' + 50 * page + '&search=' + encodeURIComponent(filter))
  return (
    <div className="card">
      {notice}
      <label className="field">
        بحث بالاسم أو البريد
        <input
          type="search"
          onChange={(e) => {
            setPage(0)
            setFilter(e.target.value)
          }}
        />
      </label>
      <table>
        <thead>
          <tr>
            <th>المستخدم</th>
            <th>الأدوار</th>
          </tr>
        </thead>
        <tbody>
          {data.slice(0, 50).map((u) => (
            <tr key={u.user_id + u.roles.join()}>
              <td>
                {u.full_name}
                <div className="hint">{u.email}</div>
              </td>
              <td>
                <form
                  className="actions"
                  onSubmit={(e) => {
                    e.preventDefault()
                    const selected = new FormData(e.currentTarget).getAll('role')
                    if (window.confirm('تأكيد تعديل صلاحيات ' + u.full_name + '؟'))
                      save('users/' + u.user_id + '/roles', selected)
                  }}
                >
                  {Object.entries(roles).map(([key, name]) => (
                    <label key={key}>
                      <input type="checkbox" name="role" value={key} defaultChecked={u.roles.includes(key)} />
                      {name}
                    </label>
                  ))}
                  <button disabled={busy || user?.user_id === u.user_id} className="btn secondary">
                    حفظ الأدوار
                  </button>
                </form>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {(page > 0 || data.length > 50) && (
        <div className="actions">
          <button className="btn secondary" disabled={busy || page === 0} onClick={() => setPage(page - 1)}>
            السابق
          </button>
          <span>{page + 1}</span>
          <button
            className="btn secondary"
            disabled={busy || data.length <= 50}
            onClick={() => setPage(page + 1)}
          >
            التالي
          </button>
        </div>
      )}
    </div>
  )
}

function Audit() {
  const { data = [], notice } = useAdmin<EventRow[]>('audit?limit=500')
  const [filter, setFilter] = useState(''),
    [event, setEvent] = useState('')
  const rows = data.filter(
    (r) =>
      (!event || r.event_type === event) &&
      [r.actor_name, r.entity_type, r.entity_id, r.event_details]
        .join(' ')
        .toLowerCase()
        .includes(filter.toLowerCase()),
  )
  return (
    <div className="card">
      {notice}
      <div className="grid grid-2">
        <label className="field">
          بحث ضمن أحدث 500 إجراء
          <input type="search" onChange={(e) => setFilter(e.target.value)} />
        </label>
        <label className="field">
          نوع الحدث
          <select onChange={(e) => setEvent(e.target.value)}>
            <option value="">جميع الأحداث</option>
            {Array.from(new Set(data.map((r) => r.event_type))).map((e) => (
              <option key={e}>{e}</option>
            ))}
          </select>
        </label>
      </div>
      <table>
        <thead>
          <tr>
            <th>التوقيت</th>
            <th>المنفّذ</th>
            <th>الحدث</th>
            <th>التفاصيل</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.audit_id}>
              <td>{fmtDate(r.created_at)}</td>
              <td>{r.actor_name ?? 'النظام'}</td>
              <td>{r.event_type}</td>
              <td>
                <details>
                  <summary>{r.entity_type}</summary>
                  <bdi>{r.entity_id}</bdi>
                  <p dir="auto">{r.event_details}</p>
                </details>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>لا توجد نتائج</p>}
    </div>
  )
}

function Receipts() {
  const { data, notice } =
    useAdmin<{ event_id: string; kind: string; subject_id: string; received_at: string }[]>('receipts')
  return (
    <div className="card">
      {notice}
      <p>آخر 100 حدث تحقّق المحاكي من توقيعها. أعد تحميل الصفحة لتحديث القائمة.</p>
      <table>
        <thead>
          <tr>
            <th>الاستلام</th>
            <th>الحدث</th>
            <th>معرّف الحدث</th>
            <th>معرّف السجل</th>
          </tr>
        </thead>
        <tbody>
          {data?.map((e) => (
            <tr key={e.event_id}>
              <td>{fmtDate(e.received_at)}</td>
              <td>{e.kind}</td>
              <td>{e.event_id}</td>
              <td>{e.subject_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {data?.length === 0 && 'لم تصل أحداث بعد'}
    </div>
  )
}
function Ledger() {
  const { data = [], notice, busy, save } = useAdmin<Tx[]>('ledger?limit=500')
  const reversed = new Set(data.map((t) => t.reversal_of_id))
  return (
    <div className="card">
      {notice}
      <p className="hint">آخر 500 قيد. العكس يضيف قيداً مقابلاً ويحفظ الأصل.</p>
      <table>
        <thead>
          <tr>
            <th>القيد</th>
            <th>الحركة</th>
            <th>الإجراء</th>
          </tr>
        </thead>
        <tbody>
          {data.map((t) => (
            <tr key={t.ledger_tx_id}>
              <td>
                {t.transaction_type} · {fmtDate(t.posted_at)}
                <div className="hint mono">{t.ledger_tx_id}</div>
                {t.reversal_of_id && (
                  <>
                    عكس <bdi>{t.reversal_of_id}</bdi>
                  </>
                )}
              </td>
              <td>
                {t.entries.map((e, i) => (
                  <div key={i}>
                    {e.entry_type === 'DEBIT' ? 'مدين' : 'دائن'} <strong>{fmtMoney(e.amount)}</strong>
                    <div className="hint mono">{e.account_id}</div>
                  </div>
                ))}
              </td>
              <td>
                {reversed.has(t.ledger_tx_id)
                  ? 'تم العكس'
                  : !t.reversal_of_id &&
                    t.status === 'POSTED' && (
                      <button
                        className="btn reject"
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm('تأكيد عكس القيد ' + t.ledger_tx_id + ' وإعادة الأموال؟'))
                            save('ledger/' + t.ledger_tx_id + '/reverse')
                        }}
                      >
                        عكس القيد
                      </button>
                    )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!data.length && <p>لا توجد قيود</p>}
    </div>
  )
}

function download(text: string, format: 'csv' | 'json') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob([text], { type: format === 'csv' ? 'text/csv;charset=utf-8' : 'application/json' }),
  )
  a.download = 'sada-models.' + format
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function csvCell(v: string) {
  const safe = /^\s*[=+@-]/.test(v) ? "'" + v : v
  return '"' + safe.replace(/"/g, '""') + '"'
}
function Reports() {
  const { data, notice } = useAdmin<Report[]>('model-reports')
  if (!data?.length)
    return (
      <div className="card">
        {notice}
        {data && 'لا توجد تقارير تقييم صالحة منشورة بعد.'}
      </div>
    )
  const rows = data.flatMap((m) => m.conditions.map((c) => ({ ...c, model: m.model_version })))
  const csv = [
    'model,condition,eer,auc,tn,fp,fn,tp',
    ...rows.map((r) =>
      [csvCell(r.model), csvCell(r.condition), r.eer, r.auc, ...r.confusion_matrix.flat()].join(','),
    ),
  ].join('\r\n')
  return (
    <div className="card">
      {notice}
      <p>تظهر النتائج من تقارير التقييم المنشورة. تعرض المصفوفة عدد العينات لكل فئة.</p>
      <table>
        <thead>
          <tr>
            <th>النموذج</th>
            <th>القناة</th>
            <th>EER</th>
            <th>AUC</th>
            <th>مصفوفة الالتباس</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.model}</td>
              <td>{r.condition}</td>
              <td>{(r.eer * 100).toFixed(2)}%</td>
              <td>{r.auc.toFixed(4)}</td>
              <td dir="ltr">
                TN {r.confusion_matrix[0][0]} · FP {r.confusion_matrix[0][1]}
                <br />
                FN {r.confusion_matrix[1][0]} · TP {r.confusion_matrix[1][1]}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="actions">
        <button className="btn" onClick={() => download(csv, 'csv')}>
          تنزيل CSV
        </button>
        <button className="btn secondary" onClick={() => download(JSON.stringify(data, null, 2), 'json')}>
          تنزيل JSON
        </button>
      </div>
    </div>
  )
}
export function Admin() {
  const { section = 'settings' } = useParams()
  const panels: Record<string, JSX.Element> = {
    settings: <SettingsPanel />,
    users: <Users />,
    audit: <Audit />,
    ledger: <Ledger />,
    models: <Reports />,
    receipts: <Receipts />,
  }
  if (!Object.prototype.hasOwnProperty.call(panels, section)) return <Navigate to="/admin/settings" replace />
  return (
    <>
      <div className="crumbs">مساحة العمليات / الإدارة</div>
      <h1>{sections[section]}</h1>
      <nav className="nav tabs">
        {Object.entries(sections).map(([key, label]) => (
          <NavLink key={key} to={'/admin/' + key}>
            {label}
          </NavLink>
        ))}
      </nav>
      {panels[section]}
    </>
  )
}
