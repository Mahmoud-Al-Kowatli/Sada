import { useCallback, useState, useRef, type ReactNode } from 'react'
import { lazy, Suspense } from 'react'
import { createContext, useContext } from 'react'
const Confirmation = lazy(() => import('./Confirmation'))
export type Prompt = { title: string; detail: string; resolve: (value: boolean) => void }
const context = createContext<(title: string, detail: string) => Promise<boolean>>(async () => false)
export const useConfirm = () => useContext(context)
export function DialogProvider({ children }: { children: ReactNode }) {
  const [prompt, set] = useState<Prompt>()
  const opener = useRef<HTMLElement | null>(null)
  function finish(value: boolean) {
    prompt?.resolve(value)
    set(undefined)
  }
  const ask = useCallback(
    (title: string, detail: string) =>
      new Promise<boolean>((resolve) => {
        opener.current = document.activeElement as HTMLElement
        set({ title, detail, resolve })
      }),
    [],
  )
  return (
    <context.Provider value={ask}>
      {children}
      {prompt && (
        <Suspense fallback={null}>
          <Confirmation prompt={prompt} finish={finish} opener={opener.current} />
        </Suspense>
      )}
    </context.Provider>
  )
}
