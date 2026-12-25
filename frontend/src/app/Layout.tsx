import { lazy, Suspense, useState, useRef } from 'react'
import { Menu } from 'lucide-react'
const NotificationBell = lazy(() => import('@/features/notifications/NotificationBell'))
import { Selection } from '@/features/accounts/Selection'
import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { NavLink, Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '@/app/AuthProvider'
import { DialogProvider } from '@/shared/components/Dialog'
import { Language } from '@/shared/components/Language'
export function Gate({ permissions }: { permissions: string[] }) {
  const { user } = useAuth()
  const can = (p: string) => user?.permissions.includes(p)
  if (permissions.some(can)) return <Outlet />
  return <Navigate to={can('accounts.view') ? '/' : can('cases.view') ? '/review' : '/profile'} replace />
}
export function Shell() {
  useTranslation()

  const { user, loading, logout } = useAuth()
  const [expanded, expand] = useState(false)
  const toggle = useRef<HTMLButtonElement>(null)
  if (loading) return <div className="page">{tr('Loading…')}</div>
  if (!user) return <Navigate to="/login" replace />
  const can = (p: string) => user.permissions.includes(p)
  const staff = can('cases.view')
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            {tr('SADA')}
            <small>SADA / DIGITAL BANKING</small>
          </div>
          <button
            ref={toggle}
            className="btn secondary menu-toggle"
            aria-controls="main-menu"
            aria-expanded={expanded}
            onClick={() => expand(!expanded)}
          >
            <Menu size={16} />
            {tr('Menu')}
          </button>
          <nav
            id="main-menu"
            className={'nav ' + (expanded ? 'expanded' : '')}
            onClick={() => expand(false)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                expand(false)
                toggle.current?.focus()
              }
            }}
          >
            {can('accounts.view') && (
              <>
                <NavLink to="/" end>
                  {tr('Home')}
                </NavLink>
                {can('transfers.view_own') && <NavLink to="/transfers">{tr('Transfers')}</NavLink>}
                {can('beneficiaries.manage') && <NavLink to="/beneficiaries">{tr('Beneficiaries')}</NavLink>}
                <NavLink to="/statements">{tr('Account statement')}</NavLink>
                {can('tickets.manage') && <NavLink to="/support">{tr('Support tickets')}</NavLink>}
              </>
            )}
            {can('settings.update') && <NavLink to="/admin">{tr('Administration')}</NavLink>}
            {(can('calls.start') || can('calls.answer')) && (
              <NavLink to="/calls">{tr('Live support')}</NavLink>
            )}
            <NavLink to="/profile">{tr('Profile')}</NavLink>
            {staff && <NavLink to="/review">{tr('Review queue')}</NavLink>}
          </nav>
          <div className="who">
            <strong>{user.full_name}</strong>
            <span>{staff ? user.roles.join(' · ') : tr('Personal account · SAR')}</span>
          </div>
          <div className="inbox-links">
            <NavLink to="/notifications">{tr('Notifications')}</NavLink>
            <Suspense fallback={null}>
              <NotificationBell key={user.user_id} />
            </Suspense>
          </div>
          <Language />
          <button className="btn secondary" onClick={logout}>
            {tr('Sign out')}
          </button>
        </div>
      </header>
      <main className="page" id="content">
        <DialogProvider key={user.user_id}>
          <Selection>
            <Outlet />
          </Selection>
        </DialogProvider>
      </main>
      <footer className="footer">{tr('SADA © 2026 · Digital banking · Academic prototype')}</footer>
    </>
  )
}
