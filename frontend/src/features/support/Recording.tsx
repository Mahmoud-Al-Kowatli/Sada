import { useTranslation } from 'react-i18next'
import { tr } from '@/locales'
import { useEffect, useState, useRef } from 'react'
import { encode } from './encode'
export function Recording({ file, select }: { file: File | null; select: (file: File | null) => void }) {
  useTranslation()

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
          if (!cancelled) setError(tr('Record at least ten seconds and try again.'))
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
      setError(tr('Microphone unavailable. Allow access or upload audio.'))
    }
  }
  return (
    <div className="field">
      <span className="hint">
        {tr('Record 10–60 seconds or upload a 3–60 second WAV or FLAC up to 10 MB.')}
      </span>
      {phase === 'recording' && (
        <>
          <canvas width={500} height={64} ref={canvas} aria-label={tr('Volume')} />
          <button type="button" className="btn reject" disabled={seconds < 10} onClick={() => stop.current()}>
            {tr('Stop recording ·')} {seconds} / 60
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
          {tr('Cancel microphone request')}
        </button>
      )}
      {phase === 'encoding' && <span>{tr('Preparing recording…')}</span>}
      {phase === 'idle' &&
        (file ? (
          <>
            <audio controls src={url} />
            <bdi>{file.name}</bdi>
            <button type="button" className="btn secondary" onClick={() => select(null)}>
              {tr('Delete and record again')}
            </button>
          </>
        ) : (
          <>
            <button className="btn secondary" type="button" onClick={start}>
              {tr('Start recording')}
            </button>
            <input
              aria-label={tr('Upload recording')}
              type="file"
              accept=".wav,.flac"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f && f.size && f.size <= 10485760 && /\.(wav|flac)$/i.test(f.name)) {
                  setError('')
                  select(f)
                } else {
                  setError(tr('Select a valid WAV or FLAC file up to 10 MB'))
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
