import { useState } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'
import { tr } from '@/locales'
import { useFields } from '@/shared/hooks/forms'
import { useDebounced } from '@/shared/hooks/debounce'
import { digits } from '@/shared/utilities/money'
import { api, type Schema } from '@/shared/api/client'
import { useInvalidate, useRead } from '@/shared/api/queries'
import { transfer } from '@/shared/validation/forms'
import { Failure } from '@/shared/components/Feedback'
export type Saved = Schema['BeneficiaryOut']
const schema = z.object({ account_number: transfer.shape.dest, nickname: z.string().trim().min(1).max(80) })
export function BeneficiaryForm({
  item,
  number = '',
  finish,
}: {
  item?: Saved
  number?: string
  finish: (saved: boolean) => void
}) {
  useTranslation()
  const form = useFields(schema, {
    account_number: item?.account_number ?? number,
    nickname: item?.nickname ?? '',
  })
  const value = form.watch('account_number')
  const stable = useDebounced(value)
  const lookup = useRead(
    '/accounts/lookup/{account_number}',
    { account_number: stable },
    { enabled: !item && stable === value && transfer.shape.dest.safeParse(value).success, fresh: 0 },
  )
  const verified =
    item?.full_name ??
    (stable === value && !lookup.isFetching && !lookup.error ? lookup.data?.display_name : undefined)
  const [error, setError] = useState<Error>()
  const busy = form.formState.isSubmitting
  const invalidate = useInvalidate()
  const save = form.handleSubmit(async (data) => {
    try {
      await api(item ? '/beneficiaries/' + item.beneficiary_id : '/beneficiaries', {
        method: item ? 'PATCH' : 'POST',
        body: JSON.stringify(item ? { nickname: data.nickname } : data),
      })
      void invalidate('beneficiaries')
      finish(true)
    } catch (e) {
      setError(e as Error)
    }
  })
  return (
    <Dialog.Root
      open
      onOpenChange={() => {
        if (!busy) finish(false)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content className="card modal">
          <Dialog.Title>{item ? tr('Edit nickname') : tr('Add beneficiary')}</Dialog.Title>
          <Dialog.Description>
            {tr('Check the account holder before saving. Only you can see the nickname.')}
          </Dialog.Description>
          <form onSubmit={save}>
            <div className="field">
              <label htmlFor="recipient">{tr('Recipient number')}</label>
              <input
                id="recipient"
                className="mono"
                inputMode="numeric"
                required
                minLength={6}
                maxLength={34}
                readOnly={!!item || !!number}
                disabled={busy}
                value={value}
                onChange={(e) => {
                  setError(undefined)
                  form.setValue('account_number', digits(e.target.value.replace(/\s/g, '')))
                }}
              />
              {verified && (
                <strong role="status">
                  <bdi>{verified}</bdi> · {item?.currency ?? lookup.data?.currency}
                </strong>
              )}
              {lookup.error && stable === value && <Failure error={lookup.error} retry={lookup.refetch} />}
            </div>
            <div className="field">
              <label htmlFor="nickname">{tr('Private nickname')}</label>
              <input
                id="nickname"
                dir="auto"
                required
                disabled={busy}
                maxLength={80}
                {...form.register('nickname')}
              />
            </div>
            {form.formState.errors.nickname && <p role="alert">{tr('Enter a nickname')}</p>}
            {error && <Failure error={error} />}
            <div className="actions">
              <button className="btn" disabled={busy || !verified}>
                {tr('Confirm and save')}
              </button>
              <button type="button" disabled={busy} className="btn secondary" onClick={() => finish(false)}>
                {tr('Cancel')}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
export function SaveRecipient({ number }: { number: string }) {
  const [open, setOpen] = useState(false)
  const [done, setDone] = useState(false)
  return done ? (
    <p role="status">{tr('Beneficiary saved')}</p>
  ) : (
    <>
      <button className="btn secondary" onClick={() => setOpen(true)}>
        {tr('Add beneficiary')}
      </button>
      {open && (
        <BeneficiaryForm
          number={number}
          finish={(saved) => {
            setOpen(false)
            setDone(saved)
          }}
        />
      )}
    </>
  )
}
