import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { FormProvider, useFormContext } from 'react-hook-form'
import type { InputHTMLAttributes, ReactNode } from 'react'
import type { ZodType } from 'zod'
import { useFields } from '@/shared/hooks/forms'
type Values = Record<string, string>
export function SecurityForm({
  schema,
  save,
  className,
  children,
  keepOnError,
}: {
  schema: ZodType<Values>
  save: (values: Values) => Promise<unknown>
  className?: string
  children: ReactNode
  keepOnError?: boolean
}) {
  const form = useFields(schema)
  return (
    <FormProvider {...form}>
      <form
        className={className}
        onSubmit={form.handleSubmit(async (values) => {
          const ok = await save(Object.fromEntries(Object.entries(values).filter(([, value]) => !!value)))
          if (!keepOnError || ok !== false) form.reset()
        })}
      >
        {children}
      </form>
    </FormProvider>
  )
}
export function SecurityInput({ name, ...props }: InputHTMLAttributes<HTMLInputElement> & { name: string }) {
  useTranslation()

  const {
    register,
    formState: { errors },
  } = useFormContext()
  return (
    <>
      <input {...props} {...register(name)} aria-invalid={!!errors[name]} />
      {errors[name] && (
        <span className="error" role="alert">
          {tr('Check your input')}
        </span>
      )}
    </>
  )
}
