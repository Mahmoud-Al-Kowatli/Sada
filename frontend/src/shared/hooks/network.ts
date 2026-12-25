import { useSyncExternalStore } from 'react'
function subscribe(run: () => void) {
  window.addEventListener('online', run)
  window.addEventListener('offline', run)
  return () => {
    window.removeEventListener('online', run)
    window.removeEventListener('offline', run)
  }
}
export const useOnline = () => useSyncExternalStore(subscribe, () => navigator.onLine)
