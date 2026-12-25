export async function encode(blob: Blob, context: AudioContext) {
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
