import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useRead } from '@/shared/api/queries'
import { useFields } from '@/shared/hooks/forms'
import { useAdmin } from './useAdmin'
import { setting } from '@/shared/validation/forms'
import type { Action } from './useAdmin'
const captions: Record<string, string> = {
  get 'risk.audio_threshold'() {
    return tr('Audio review threshold')
  },
  get 'risk.audio_alert_threshold'() {
    return tr('Audio alert threshold')
  },
  get 'risk.large_amount_review'() {
    return tr('Large transfer amount')
  },
  get 'risk.new_destination_review_amount'() {
    return tr('Review amount for new recipients')
  },
  get 'risk.repeated_attempts_window_min'() {
    return tr('Attempt window in minutes')
  },
  get 'risk.repeated_attempts_count'() {
    return tr('Attempt count')
  },
  get 'account.default_daily_limit'() {
    return tr('Daily limit for new accounts')
  },
  get 'audio.retention_days'() {
    return tr('Audio retention in days')
  },
}
export function SettingsPanel() {
  useTranslation()

  const { data, notice, save, busy } = useAdmin(useRead('/admin/settings', {}, {}))
  return (
    <>
      {notice}
      <p className="hint">
        {tr(
          'The review threshold must be below the alert threshold. Audio values range from 0 to 1. Save each setting separately.',
        )}
      </p>
      <div className="grid grid-2">
        {Object.entries(data?.settings ?? {}).map(([key, value]) => (
          <SettingForm key={key + value} name={key} value={value} save={save} busy={busy} />
        ))}
      </div>
    </>
  )
}

function SettingForm({
  name,
  value,
  save,
  busy,
}: {
  name: string
  value: string
  save: Action
  busy: boolean
}) {
  useTranslation()

  const form = useFields(setting, { value })
  return (
    <form
      className="card"
      onSubmit={form.handleSubmit(({ value }) =>
        save('settings', (captions[name] ?? name) + ' → ' + value, { key: name, value }),
      )}
    >
      <label className="field">
        {captions[name] ?? name}
        <input
          dir="ltr"
          {...form.register('value')}
          type="number"
          required
          defaultValue={value}
          min={name.startsWith('risk.audio') ? 0 : 0.01}
          step="any"
        />
      </label>
      {form.formState.errors.value && <p role="alert">{tr('Check your input')}</p>}
      <button className="btn secondary" disabled={busy}>
        {tr('Save')}
      </button>
    </form>
  )
}
