import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useState } from 'react'
import { type User } from '@/shared/api/client'
import { useRead } from '@/shared/api/queries'
import { useFields } from '@/shared/hooks/forms'
import { Pagination } from '@/shared/components/Feedback'
import { useAuth } from '@/app/AuthProvider'
import { useDebounced } from '@/shared/hooks/debounce'
import { useAdmin } from './useAdmin'
import { roles as roleSchema } from '@/shared/validation/forms'
import type { Action } from './useAdmin'
const roles = {
  get CUSTOMER() {
    return tr('Customer')
  },
  get REVIEW_EMPLOYEE() {
    return tr('Reviewer')
  },
  get SYSTEM_ADMIN() {
    return tr('Administrator')
  },
}
export function Users() {
  useTranslation()

  const { user } = useAuth()
  const [page, setPage] = useState(0)
  const [filter, setFilter] = useState('')
  const {
    data = [],
    notice,
    save,
    busy,
  } = useAdmin(
    useRead(
      '/admin/users',
      {},
      {
        query: new URLSearchParams({ limit: '51', offset: String(page * 50), search: useDebounced(filter) }),
      },
    ),
  )
  return (
    <div className="card">
      {notice}
      <label className="field">
        {tr('Search by name or email')}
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
            <th>{tr('User')}</th>
            <th>{tr('Roles')}</th>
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
                <RolesForm u={u} save={save} busy={busy || user?.user_id === u.user_id} />{' '}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pagination busy={busy} more={data.length > 50} page={page} onPage={setPage} />
    </div>
  )
}

function RolesForm({
  u,
  save,
  busy,
}: {
  u: Pick<User, 'user_id' | 'roles' | 'full_name'>
  save: Action
  busy: boolean
}) {
  useTranslation()

  const form = useFields(roleSchema)
  return (
    <form
      className="actions"
      onSubmit={form.handleSubmit(({ role }) =>
        save('users/' + u.user_id + '/roles', u.full_name + ' → ' + role.join(', '), role),
      )}
    >
      {form.formState.errors.role && <p role="alert">{tr('Select at least one role')}</p>}
      {Object.entries(roles).map(([key, name]) => (
        <label key={key}>
          <input
            type="checkbox"
            {...form.register('role')}
            value={key}
            defaultChecked={u.roles.includes(key)}
          />
          {name}
        </label>
      ))}
      <button disabled={busy} className="btn secondary">
        {tr('Save roles')}
      </button>
    </form>
  )
}
