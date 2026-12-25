import { Room, RoomEvent, Track } from 'livekit-client'
import { api, type Schema } from '@/shared/api/client'
import { tr } from '@/locales'
export type Managed = { stream: MediaStream; id?: string; room?: Room; timer?: number }

export async function connectManaged(
  session: Managed,
  id: string | undefined,
  live: () => boolean,
  play: (track: MediaStreamTrack) => void,
  state: (v: string) => void,
  score: (v: Schema['ScoreOut']) => void,
  ended: () => void,
) {
  const { data } = await api<Schema['RoomAccess']>(id ? '/media/rooms/' + id + '/claim' : '/media/rooms', {
    method: 'POST',
    body: id ? undefined : JSON.stringify({ consent: true }),
  })
  const path = '/media/rooms/' + data.id
  if (!live()) {
    await api(path, { method: 'DELETE' })
    return
  }
  session.id = data.id
  const room = new Room()
  session.room = room
  room.on(RoomEvent.Disconnected, () => {
    if (live()) ended()
  })
  room.on(RoomEvent.TrackSubscribed, (track, _, participant) => {
    if (live() && track.kind === Track.Kind.Audio && participant.identity === (id ? 'customer' : 'agent')) {
      play(track.mediaStreamTrack)
      state(tr('Call connected'))
    }
  })
  state(tr(id ? 'Connecting…' : 'Waiting for an agent'))
  await room.connect(data.url, data.token)
  if (!live()) {
    await room.disconnect()
    return
  }
  await room.localParticipant.publishTrack(session.stream.getAudioTracks()[0], {
    source: Track.Source.Microphone,
  })
  async function tick() {
    if (!live()) return
    try {
      const result = await api<Schema['RoomStatus']>(path + '/heartbeat', { method: 'POST' })
      if (!live()) return
      if (id && result.data.score) score(result.data.score)
      session.timer = window.setTimeout(tick, 2000)
    } catch {
      if (live()) ended()
    }
  }
  void tick()
}
