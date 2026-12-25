import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useEffect, useState, useRef } from 'react'
import { api, type Schema } from '@/shared/api/client'
import { useRead } from '@/shared/api/queries'
import { useAuth } from '@/app/AuthProvider'
import { localSignal, analyse, type Session } from './media'
import type { Managed } from './managed'
type Score = Schema['ScoreOut']
export function useCall() {
  useTranslation()

  const { user } = useAuth()
  const staff = user?.permissions.includes('calls.answer')
  const customer = user?.permissions.includes('calls.start')
  const [consent, setConsent] = useState(false)
  const [state, setState] = useState('')
  const [error, setError] = useState('')
  const [score, setScore] = useState<Score | null>(null)
  const active = useRef<Session | Managed>()
  const generation = useRef(0)
  const player = useRef<HTMLAudioElement>(null)

  function disconnect() {
    generation.current++
    const s = active.current
    active.current = undefined
    if (s) {
      clearTimeout(s.timer)
      if ('peer' in s) {
        s.peer.close()
        void s.context?.close()
      } else void s.room?.disconnect()
      s.stream.getTracks().forEach((t) => t.stop())
      if (s.id)
        void api(('peer' in s ? '/calls/' : '/media/rooms/') + s.id, {
          method: 'DELETE',
          keepalive: true,
        }).catch(() => {})
    }
    if (player.current) player.current.srcObject = null
    setState('')
    setScore(null)
  }
  useEffect(() => {
    window.addEventListener('pagehide', disconnect)
    return () => {
      window.removeEventListener('pagehide', disconnect)
      disconnect()
    }
  }, [])
  const config = useRead('/media/config', {})
  const managed = config.data?.enabled
  const queue = useRead(
    managed ? '/media/rooms' : '/calls',
    {},
    { enabled: !!staff && !state && !!config.data, interval: 3000, fresh: 0 },
  )
  const waiting = queue.data ?? []
  async function begin(id?: string) {
    if (!config.data || (!id && !consent)) return
    const current = ++generation.current
    setError('')
    setState(tr('Preparing microphone…'))
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (current !== generation.current) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      if (managed) {
        const session: Managed = { stream }
        active.current = session
        const { connectManaged } = await import('./managed')
        if (active.current !== session) return
        await connectManaged(
          session,
          id,
          () => active.current === session,
          (track) => {
            if (player.current) player.current.srcObject = new MediaStream([track])
          },
          setState,
          setScore,
          () => {
            disconnect()
            setError(tr('Call ended'))
          },
        )
        return
      }
      let peer: RTCPeerConnection
      try {
        peer = new RTCPeerConnection()
      } catch (e) {
        stream.getTracks().forEach((track) => track.stop())
        throw e
      }
      const s: Session = { peer, stream }
      active.current = s
      const live = () => active.current === s
      peer.ontrack = (e) => {
        if (live() && player.current) player.current.srcObject = new MediaStream([e.track])
      }
      peer.onconnectionstatechange = () => {
        if (!live()) return
        if (peer.connectionState === 'connected') setState(tr('Call connected'))
        if (peer.connectionState === 'failed') {
          disconnect()
          setError(tr('Could not connect the devices'))
        }
      }
      stream.getAudioTracks().forEach((t) => peer.addTrack(t, stream))
      if (id) {
        const { data } = await api<Schema['SignalOut']>('/calls/' + id + '/claim', { method: 'POST' })
        if (!live()) {
          void api('/calls/' + id, { method: 'DELETE' }).catch(() => {})
          return
        }
        s.id = id
        if (!data.sdp) throw new Error(tr('Could not start the call'))
        await peer.setRemoteDescription({ type: 'offer', sdp: data.sdp })
        const sdp = await localSignal(peer)
        if (!live()) return
        setState(tr('Connecting…'))
        await api('/calls/' + id + '/answer', { method: 'POST', body: JSON.stringify({ sdp }) })
      } else {
        const sdp = await localSignal(peer)
        if (!live()) return
        const { data } = await api<Schema['CallOut']>('/calls', {
          method: 'POST',
          body: JSON.stringify({ sdp, consent }),
        })
        if (!live()) {
          void api('/calls/' + data.id, { method: 'DELETE' }).catch(() => {})
          return
        }
        s.id = data.id
        setState(tr('Waiting for an agent'))
      }
      async function poll() {
        if (!live()) return
        try {
          const { data } = await api<Schema['StatusOut'] | Schema['SignalOut']>('/calls/' + s.id)
          if (!live()) return
          if (!id && 'sdp' in data && data.sdp && !peer.remoteDescription) {
            await peer.setRemoteDescription({ type: 'answer', sdp: data.sdp })
            if (live())
              void analyse(s).catch(() => {
                if (live()) setError(tr('Assessment could not start. Your call is still active.'))
              })
          }
          if (id && 'score' in data && data.score) setScore(data.score)
          if (live()) s.timer = window.setTimeout(poll, 1200)
        } catch {
          if (live()) {
            disconnect()
            setError(tr('Call ended'))
          }
        }
      }
      void poll()
    } catch (e) {
      if (current === generation.current) {
        disconnect()
        setError((e as Error).message || tr('Could not start the call'))
      }
    }
  }
  return {
    player,
    state,
    staff,
    customer,
    consent,
    setConsent,
    waiting,
    score,
    begin,
    error,
    disconnect,
    queue,
    config,
  }
}
