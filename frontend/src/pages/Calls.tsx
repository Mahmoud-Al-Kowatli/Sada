import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from '../auth'

type Score = {
  level: 'low' | 'medium' | 'high' | 'unknown'
  value: number | null
  model: string
  status: string
}
type Session = {
  peer: RTCPeerConnection
  stream: MediaStream
  id?: string
  context?: AudioContext
  timer?: number
}
const messages = {
  unknown: 'التقييم غير متاح',
  low: 'اشتباه منخفض',
  medium: 'اشتباه متوسط',
  high: 'اشتباه مرتفع',
}

async function localSignal(peer: RTCPeerConnection) {
  await peer.setLocalDescription()
  if (peer.iceGatheringState !== 'complete')
    await new Promise<void>((resolve) => {
      const timer = window.setTimeout(resolve, 3000)
      peer.onicegatheringstatechange = () => {
        if (peer.iceGatheringState === 'complete') {
          clearTimeout(timer)
          resolve()
        }
      }
    })
  return peer.localDescription!.sdp
}

async function analyse(s: Session) {
  const ctx = (s.context = new AudioContext({ sampleRate: 16000 }))
  await ctx.audioWorklet.addModule('/voice-window.js')
  const node = new AudioWorkletNode(ctx, 'voice-window')
  let busy = false
  node.port.onmessage = async ({ data }) => {
    if (busy || s.peer.connectionState !== 'connected') return
    busy = true
    try {
      await api('/calls/' + s.id + '/sample', {
        method: 'POST',
        body: data,
        headers: { 'Content-Type': 'application/octet-stream' },
      })
    } catch {
      /* Media stays connected when analysis is unavailable. */
    } finally {
      busy = false
    }
  }
  ctx.createMediaStreamSource(s.stream).connect(node).connect(ctx.destination)
  await ctx.resume()
}

export function Calls() {
  const { user } = useAuth()
  const staff = user?.roles.some((r) => r === 'SYSTEM_ADMIN' || r === 'REVIEW_EMPLOYEE')
  const customer = user?.roles.includes('CUSTOMER')
  const [consent, setConsent] = useState(false)
  const [waiting, setWaiting] = useState<{ id: string; name: string }[]>([])
  const [state, setState] = useState('')
  const [error, setError] = useState('')
  const [score, setScore] = useState<Score | null>(null)
  const active = useRef<Session>()
  const generation = useRef(0)
  const player = useRef<HTMLAudioElement>(null)

  function disconnect() {
    generation.current++
    const s = active.current
    active.current = undefined
    if (s) {
      clearTimeout(s.timer)
      s.peer.close()
      s.stream.getTracks().forEach((t) => t.stop())
      void s.context?.close()
      if (s.id) void api('/calls/' + s.id, { method: 'DELETE', keepalive: true }).catch(() => {})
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
  useEffect(() => {
    if (!staff || state) return
    let live = true
    const refresh = () =>
      api<typeof waiting>('/calls')
        .then(({ data }) => {
          if (live) setWaiting(data)
        })
        .catch(() => {
          if (live) setError('تعذر تحديث قائمة الانتظار')
        })
    refresh()
    const timer = setInterval(refresh, 2000)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [state, staff])
  async function begin(id?: string) {
    const current = ++generation.current
    setError('')
    setState('جارٍ تجهيز الميكروفون…')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (current !== generation.current) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      const peer = new RTCPeerConnection()
      const s: Session = { peer, stream }
      active.current = s
      const live = () => active.current === s
      peer.ontrack = (e) => {
        if (live() && player.current) player.current.srcObject = new MediaStream([e.track])
      }
      peer.onconnectionstatechange = () => {
        if (!live()) return
        if (peer.connectionState === 'connected') setState('المكالمة متصلة')
        if (peer.connectionState === 'failed') {
          disconnect()
          setError('تعذر إنشاء اتصال مباشر بين الجهازين')
        }
      }
      stream.getAudioTracks().forEach((t) => peer.addTrack(t, stream))
      if (id) {
        const { data } = await api<{ sdp: string }>('/calls/' + id + '/claim', { method: 'POST' })
        if (!live()) {
          void api('/calls/' + id, { method: 'DELETE' }).catch(() => {})
          return
        }
        s.id = id
        await peer.setRemoteDescription({ type: 'offer', sdp: data.sdp })
        const sdp = await localSignal(peer)
        if (!live()) return
        setState('جارٍ الاتصال…')
        await api('/calls/' + id + '/answer', { method: 'POST', body: JSON.stringify({ sdp }) })
      } else {
        const sdp = await localSignal(peer)
        if (!live()) return
        const { data } = await api<{ id: string }>('/calls', {
          method: 'POST',
          body: JSON.stringify({ sdp, consent }),
        })
        if (!live()) {
          void api('/calls/' + data.id, { method: 'DELETE' }).catch(() => {})
          return
        }
        s.id = data.id
        setState('في انتظار موظف الدعم')
      }
      async function poll() {
        if (!live()) return
        try {
          const { data } = await api<{ sdp?: string; score?: Score }>('/calls/' + s.id)
          if (!live()) return
          if (!id && data.sdp && !peer.remoteDescription) {
            await peer.setRemoteDescription({ type: 'answer', sdp: data.sdp })
            if (live())
              void analyse(s).catch(() => {
                if (live()) setError('تعذر تشغيل التقييم المساعد. المكالمة مستمرة.')
              })
          }
          if (id && data.score) setScore(data.score)
          if (live()) s.timer = window.setTimeout(poll, 1200)
        } catch {
          if (live()) {
            disconnect()
            setError('انتهت المكالمة')
          }
        }
      }
      void poll()
    } catch (e) {
      if (current === generation.current) {
        disconnect()
        setError((e as Error).message || 'تعذر بدء المكالمة')
      }
    }
  }
  return (
    <>
      <h1>الدعم المباشر</h1>
      <p className="lead">
        مكالمة صوتية تجريبية مع موظف الدعم عبر اتصال مباشر. لا تشارك كلمة المرور أو رمز التحقق.
      </p>
      <div className="card">
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {!state && customer && (
          <>
            <label>
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> أوافق
              على مشاركة صوتي مع الموظف وإرسال مقاطع من الميكروفون كل أربع ثوانٍ للتقييم الصوتي أثناء المكالمة.
            </label>
            <div className="actions">
              <button className="btn" disabled={!consent} onClick={() => begin()}>
                اتصال بالدعم
              </button>
            </div>
          </>
        )}
        {!state && staff && (
          <>
            <h3>مكالمات بانتظار الرد</h3>
            {!waiting.length && <p>لا توجد مكالمات حالياً</p>}
            {waiting.map((w) => (
              <div className="update" key={w.id}>
                {w.name}
                <button className="btn" onClick={() => begin(w.id)}>
                  رد على المكالمة
                </button>
              </div>
            ))}
          </>
        )}
        {state && (
          <>
            <h3 role="status">{state}</h3>
            {score && (
              <p
                role="status"
                className={
                  'chip ' +
                  { low: 'COMPLETED', medium: 'HELD', high: 'REJECTED', unknown: 'UNAVAILABLE' }[score.level]
                }
              >
                {messages[score.level]} · {score.value?.toFixed(2) ?? score.status} · {score.model}
              </p>
            )}
            <div className="actions">
              <button className="btn reject" onClick={disconnect}>
                إنهاء المكالمة
              </button>
            </div>
          </>
        )}
        <audio ref={player} autoPlay controls hidden={!state} />
      </div>
    </>
  )
}
