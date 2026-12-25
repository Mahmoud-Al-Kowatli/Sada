// Only the microphone branch enters the analyser. The separate WebRTC track continues independently.
class VoiceWindow extends AudioWorkletProcessor {
  constructor() {
    super()
    this.samples = new Int16Array(64000)
    this.position = 0
  }
  process(inputs) {
    const channel = inputs[0][0]
    if (channel)
      for (const v of channel) {
        this.samples[this.position++] = Math.max(-32768, Math.min(32767, Math.round(v * 32768)))
        if (this.position === this.samples.length) {
          this.port.postMessage(this.samples.buffer, [this.samples.buffer])
          this.samples = new Int16Array(64000)
          this.position = 0
        }
      }
    return true
  }
}
registerProcessor('voice-window', VoiceWindow)
