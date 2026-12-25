import * as Dialog from '@radix-ui/react-dialog'
import { tr } from '@/locales'
import { useTranslation } from 'react-i18next'
import type { Prompt } from './Dialog'
export default function Confirmation({
  prompt,
  finish,
  opener,
}: {
  prompt: Prompt
  finish: (v: boolean) => void
  opener: HTMLElement | null
}) {
  useTranslation()
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) finish(false)
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="shade" />
        <Dialog.Content
          className="card modal"
          onCloseAutoFocus={(e) => {
            e.preventDefault()
            opener?.focus()
          }}
        >
          <Dialog.Title>{prompt?.title}</Dialog.Title>
          <Dialog.Description dir="auto">{prompt?.detail}</Dialog.Description>
          <div className="actions">
            <button className="btn secondary" onClick={() => finish(false)}>
              {tr('Cancel')}
            </button>
            <button className="btn" onClick={() => finish(true)}>
              {tr('Confirm')}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
