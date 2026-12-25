import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useAuth } from '@/app/AuthProvider'
import { useConfirm } from '@/shared/components/Dialog'
import { Failure } from '@/shared/components/Feedback'
import { api } from '@/shared/api/client'
import { useInvalidate } from '@/shared/api/queries'
import { Directory, Recipient } from './BeneficiaryPicker'
import { BeneficiaryForm, type Saved } from './BeneficiaryForm'
export default function Beneficiaries() {
  useTranslation()
  const { user } = useAuth()
  const [editing, setEditing] = useState<Saved | null>()
  const [message, setMessage] = useState('')
  const [error, setError] = useState<Error>()
  const [revision, refresh] = useState(0)
  const confirm = useConfirm()
  const invalidate = useInvalidate()
  function updated(text: string) {
    setError(undefined)
    setMessage(text)
    refresh((v) => v + 1)
    void invalidate('beneficiaries')
  }
  async function remove(item: Saved) {
    if (!(await confirm(tr('Remove beneficiary?'), item.nickname + ' · ' + item.full_name))) return
    try {
      await api('/beneficiaries/' + item.beneficiary_id, { method: 'DELETE' })
      updated(tr('Beneficiary removed'))
    } catch (e) {
      setError(e as Error)
    }
  }
  return (
    <>
      <div className="section-head">
        <h1>{tr('Beneficiaries')}</h1>
        <button className="btn" onClick={() => setEditing(null)}>
          <Plus size={18} />
          {tr('Add beneficiary')}
        </button>
      </div>
      <p className="lead">
        {tr('Save a recipient for your next transfer. Every transfer still requires verification.')}
      </p>
      {message && <p role="status">{message}</p>}
      {error && <Failure error={error} />}
      <Directory key={revision}>
        {(item) => (
          <article key={item.beneficiary_id} className="card">
            <div className="recipient">
              <Recipient item={item} />
            </div>
            <div className="actions">
              {user?.permissions.includes('transfers.create') && (
                <Link className="btn" to="/transfers/new" state={{ beneficiary: item.beneficiary_id }}>
                  {tr('Transfer')}
                </Link>
              )}
              <button className="btn secondary" onClick={() => setEditing(item)}>
                {tr('Edit nickname')}
              </button>
              <button className="btn secondary" onClick={() => remove(item)}>
                {tr('Remove')}
              </button>
            </div>
          </article>
        )}
      </Directory>
      {editing !== undefined && (
        <BeneficiaryForm
          item={editing ?? undefined}
          finish={(saved) => {
            setEditing(undefined)
            if (saved) updated(tr('Beneficiary saved'))
          }}
        />
      )}
    </>
  )
}
