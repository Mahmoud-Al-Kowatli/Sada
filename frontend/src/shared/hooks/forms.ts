import { useForm, type FieldValues, type DefaultValues, type UseFormProps } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import type { ZodType } from 'zod'
import { useBlocker, useBeforeUnload } from 'react-router-dom'
import { tr } from '@/locales'
import { useConfirm } from '../components/Dialog'
import { useEffect, useCallback } from 'react'
export function useFields<T extends FieldValues>(
  schema: ZodType<T>,
  defaults?: DefaultValues<T>,
  options?: UseFormProps<T>,
) {
  return useForm<T>({ resolver: zodResolver(schema), defaultValues: defaults, ...options })
}
export function useDirtyWarning(dirty: boolean) {
  const confirm = useConfirm()
  const blocked = useBlocker(dirty)
  useEffect(() => {
    if (blocked.state !== 'blocked') return
    let active = true
    void confirm(tr('Discard unsaved changes?'), tr('You have unsaved changes.')).then((leave) => {
      if (active) {
        if (leave) blocked.proceed()
        else blocked.reset()
      }
    })
    return () => {
      active = false
    }
  }, [blocked, confirm])
  useBeforeUnload(
    useCallback(
      (e: BeforeUnloadEvent) => {
        if (dirty) {
          e.preventDefault()
          e.returnValue = true
        }
      },
      [dirty],
    ),
  )
}
