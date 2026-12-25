import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useOnline } from '@/shared/hooks/network'

export function useNotificationStream() {
  const client = useQueryClient()
  const online = useOnline()
  useEffect(() => {
    if (!online) return
    let stopped = false,
      delay = 1000
    let timer: ReturnType<typeof setTimeout>
    let stream: EventSource | undefined
    const sync = (business = false) => {
      if (stopped) return
      const groups = business
        ? ['notifications', 'accounts', 'tickets', 'transfers', 'cases', 'calls']
        : ['notifications']
      void client.invalidateQueries({ predicate: (q) => groups.includes(String(q.queryKey[0])) })
    }
    const connect = () => {
      if (stopped || !window.EventSource) return
      const source = new EventSource('/api/v1/notifications/stream', { withCredentials: true })
      stream = source
      source.onopen = () => {
        delay = 1000
        sync()
      }
      source.onmessage = () => sync(true)
      const retry = () => {
        source.close()
        if (stopped || stream !== source) return
        stream = undefined
        sync()
        timer = setTimeout(connect, delay)
        delay = Math.min(30000, delay * 2)
      }
      source.onerror = retry
      source.addEventListener('expired', retry)
    }
    connect()
    const fallback = setInterval(() => {
      if (!document.hidden) sync()
    }, 15000)
    return () => {
      stopped = true
      stream?.close()
      clearTimeout(timer)
      clearInterval(fallback)
    }
  }, [client, online])
}
