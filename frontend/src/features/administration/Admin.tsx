import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { NavLink, Navigate, useParams } from 'react-router-dom'
import { Jobs } from './Jobs'
import { SettingsPanel } from './SettingsPanel'
import { Users } from './Users'
import { Audit } from './Audit'
import { Receipts } from './Receipts'
import { Ledger } from './Ledger'
import { Reports } from './Reports'
import { useAuth } from '@/app/AuthProvider'
const required: Record<string, string> = {
  settings: 'settings.update',
  users: 'users.manage',
  ledger: 'ledger.view',
  audit: 'audit.view',
  models: 'reports.export',
  receipts: 'security.view',
  jobs: 'jobs.manage',
}
const sections: Record<string, string> = {
  get settings() {
    return tr('Risk settings')
  },
  get users() {
    return tr('Users and permissions')
  },
  get audit() {
    return tr('Audit log')
  },
  get ledger() {
    return tr('General ledger')
  },
  get models() {
    return tr('Model evaluation')
  },
  get jobs() {
    return tr('Background jobs')
  },
  get receipts() {
    return tr('Institution simulator')
  },
}
export function Admin() {
  useTranslation()

  const { section = 'settings' } = useParams()
  const { user } = useAuth()
  const allowed = (name: string) => user?.permissions.includes(required[name])
  const panels: Record<string, JSX.Element> = {
    settings: <SettingsPanel />,
    users: <Users />,
    audit: <Audit />,
    ledger: <Ledger />,
    models: <Reports />,
    receipts: <Receipts />,
    jobs: <Jobs />,
  }
  if (!Object.prototype.hasOwnProperty.call(panels, section)) return <Navigate to="/admin/settings" replace />
  if (!allowed(section))
    return (
      <p className="error" role="alert">
        {tr('Access denied')}
      </p>
    )
  return (
    <>
      <div className="crumbs">{tr('Operations / Administration')}</div>
      <h1>{sections[section]}</h1>
      <nav className="nav tabs">
        {Object.entries(sections)
          .filter(([key]) => allowed(key))
          .map(([key, label]) => (
            <NavLink key={key} to={'/admin/' + key}>
              {label}
            </NavLink>
          ))}
      </nav>
      {panels[section]}
    </>
  )
}
