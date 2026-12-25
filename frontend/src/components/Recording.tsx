import { useEffect, useRef, useState } from 'react'

async function encode(blob: Blob, context: AudioContext) {
  const decoded = await context.decodeAudioData(await blob.arrayBuffer())
  const rate = 16000
  const length = Math.min(60 * rate, Math.round(decoded.duration * rate))
  if (length < 10 * rate) throw new Error('short')
  const offline = new OfflineAudioContext(1, length, rate)
  const source = offline.createBufferSource()
  source.buffer = decoded
  source.connect(offline.destination)
  source.start()
  const samples = (await offline.startRendering()).getChannelData(0)
  const wav = new DataView(new ArrayBuffer(44 + 2 * length))
  const tag = (offset: number, text: string) =>
    Array.from(text).forEach((c, i) => wav.setUint8(offset + i, c.charCodeAt(0)))
  const word = (n: number, value: number) => wav.setUint16(n, value, true)
  const size = (n: number, value: number) => wav.setUint32(n, value, true)
  tag(0, 'RIFF')
  size(4, 36 + length * 2)
  tag(8, 'WAVEfmt ')
  size(16, 16)
  word(20, 1)
  word(22, 1)
  size(24, rate)
  size(28, rate * 2)
  word(32, 2)
  word(34, 16)
  tag(36, 'data')
  size(40, length * 2)
  samples.forEach((x, i) =>
    wav.setInt16(44 + 2 * i, Math.max(-32768, Math.min(32767, Math.round(x * 32768))), true),
  )
  return new File([wav.buffer], 'confirmation.wav', { type: 'audio/wav' })
}

export function Recording({ file, select }: { file: File | null; select: (file: File | null) => void }) {
  const [phase, setPhase] = useState<'idle' | 'waiting' | 'recording' | 'encoding'>('idle')
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const [url, setUrl] = useState('')
  const canvas = useRef<HTMLCanvasElement>(null)
  const stop = useRef<() => void>(() => {})
  const dispose = useRef<() => void>(() => {})
  useEffect(() => () => dispose.current(), [])
  useEffect(() => {
    const preview = file ? URL.createObjectURL(file) : ''
    setUrl(preview)
    return () => {
      if (preview) URL.revokeObjectURL(preview)
    }
  }, [file])
  async function start() {
    setPhase('waiting')
    setError('')
    setSeconds(0)
    let stream: MediaStream | undefined,
      context: AudioContext | undefined,
      recorder: MediaRecorder | undefined
    let cancelled = false,
      frame = 0,
      timer = 0
    const release = () => {
      cancelAnimationFrame(frame)
      clearTimeout(timer)
      stream?.getTracks().forEach((track) => track.stop())
    }
    dispose.current = () => {
      cancelled = true
      if (recorder?.state === 'recording') recorder.stop()
      release()
      void context?.close()
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (cancelled) {
        release()
        return
      }
      context = new AudioContext()
      const analyser = context.createAnalyser()
      context.createMediaStreamSource(stream).connect(analyser)
      const points = new Uint8Array(analyser.fftSize)
      const parts: Blob[] = []
      recorder = new MediaRecorder(stream)
      recorder.ondataavailable = (e) => parts.push(e.data)
      recorder.onstop = async () => {
        release()
        if (cancelled) return
        setPhase('encoding')
        try {
          const recording = await encode(new Blob(parts, { type: recorder?.mimeType }), context!)
          if (!cancelled) select(recording)
        } catch {
          if (!cancelled) setError('تعذر تجهيز التسجيل. سجّل عشر ثوانٍ على الأقل ثم أعد المحاولة.')
        } finally {
          void context?.close()
          context = undefined
          if (!cancelled) setPhase('idle')
        }
      }
      recorder.start()
      setPhase('recording')
      stop.current = () => {
        if (recorder?.state === 'recording') recorder.stop()
      }
      timer = window.setTimeout(stop.current, 60000)
      const at = performance.now()
      const draw = () => {
        setSeconds(Math.floor((performance.now() - at) / 1000))
        const ctx = canvas.current?.getContext('2d')
        if (ctx) {
          analyser.getByteTimeDomainData(points)
          ctx.clearRect(0, 0, 500, 64)
          ctx.strokeStyle = '#167965'
          ctx.lineWidth = 2
          ctx.beginPath()
          points.forEach((v, i) => ctx.lineTo((i * 500) / points.length, v / 4))
          ctx.stroke()
        }
        frame = requestAnimationFrame(draw)
      }
      draw()
    } catch {
      if (cancelled) return
      dispose.current()
      setPhase('idle')
      setError('تعذر الوصول إلى الميكروفون. اسمح باستخدامه أو ارفع ملفاً صوتياً.')
    }
  }
  return (
    <div className="field">
      <span className="hint">
        سجّل من 10 إلى 60 ثانية أو ارفع ملف WAV أو FLAC من 3 إلى 60 ثانية حتى 10 MB.
      </span>
      {phase === 'recording' && (
        <>
          <canvas width={500} height={64} ref={canvas} aria-label="مستوى الصوت" />
          <button type="button" className="btn reject" disabled={seconds < 10} onClick={() => stop.current()}>
            إيقاف التسجيل · {seconds} / 60
          </button>
        </>
      )}
      {phase === 'waiting' && (
        <button
          type="button"
          className="btn secondary"
          onClick={() => {
            dispose.current()
            setPhase('idle')
          }}
        >
          إلغاء طلب الميكروفون
        </button>
      )}
      {phase === 'encoding' && <span>جارٍ تجهيز التسجيل…</span>}
      {phase === 'idle' &&
        (file ? (
          <>
            <audio controls src={url} />
            <bdi>{file.name}</bdi>
            <button type="button" className="btn secondary" onClick={() => select(null)}>
              حذف وإعادة التسجيل
            </button>
          </>
        ) : (
          <>
            <button className="btn secondary" type="button" onClick={start}>
              بدء التسجيل
            </button>
            <input
              aria-label="رفع تسجيل"
              type="file"
              accept=".wav,.flac"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f && f.size && f.size <= 10485760 && /\.(wav|flac)$/i.test(f.name)) {
                  setError('')
                  select(f)
                } else {
                  setError('اختر ملف WAV أو FLAC صالحاً حتى 10 MB')
                  e.target.value = ''
                }
              }}
            />
          </>
        ))}
      {error && (
        <span role="alert" className="error">
          {error}
        </span>
      )}
    </div>
  )
}
