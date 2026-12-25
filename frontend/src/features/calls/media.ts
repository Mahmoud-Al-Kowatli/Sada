import { api } from '@/shared/api/client'
export type Session = {
  peer: RTCPeerConnection
  stream: MediaStream
  id?: string
  context?: AudioContext
  timer?: number
}
export async function localSignal(peer: RTCPeerConnection) {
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

export async function analyse(s: Session) {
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
