import { test, vi, expect } from 'vitest'
import { connectManaged, type Managed } from '@/features/calls/managed'
import { api } from '@/shared/api/client'
const mocks = vi.hoisted(() => ({
  disconnect: vi.fn(),
  publishTrack: vi.fn(),
  connect: vi.fn(),
  events: new Map<string, (...args: unknown[]) => void>(),
}))
vi.mock('livekit-client', () => ({
  RoomEvent: { Disconnected: 'disconnected', TrackSubscribed: 'track' },
  Track: { Source: { Microphone: 'microphone' }, Kind: { Audio: 'audio' } },
  Room: class {
    connect = mocks.connect
    disconnect = mocks.disconnect
    localParticipant = { publishTrack: mocks.publishTrack }
    on(name: string, callback: (...args: unknown[]) => void) {
      mocks.events.set(name, callback)
    }
  },
}))
vi.mock('@/shared/api/client', () => ({ api: vi.fn() }))
const access = { status: 200, data: { id: 'example', url: 'ws://localhost', token: 'test' } }
const managed = (): Managed => ({ stream: { getAudioTracks: () => ['voice'] } as unknown as MediaStream })
test('managed calls publish microphone only, subscribe to the opposite peer and stop on disconnect', async () => {
  const play = vi.fn(),
    state = vi.fn(),
    score = vi.fn(),
    ended = vi.fn()
  const session = managed()
  vi.mocked(api)
    .mockResolvedValueOnce(access)
    .mockResolvedValueOnce({ status: 200, data: { score: { level: 'high' } } })
  await connectManaged(session, 'example', () => true, play, state, score, ended)
  clearTimeout(session.timer)
  expect(mocks.publishTrack).toHaveBeenCalledWith('voice', { source: 'microphone' })
  expect(score).toHaveBeenCalledWith({ level: 'high' })
  const track = { kind: 'audio', mediaStreamTrack: 'input' }
  const subscribe = mocks.events.get('track')!
  subscribe(track, null, { identity: 'agent' })
  expect(play).not.toHaveBeenCalled()
  subscribe(track, null, { identity: 'customer' })
  expect(play).toHaveBeenCalledWith('input')
  mocks.events.get('disconnected')!()
  expect(ended).toHaveBeenCalledOnce()
})
test('late grants are released, failed heartbeats close the call', async () => {
  const fn = vi.fn(),
    ended = vi.fn()
  vi.mocked(api).mockResolvedValueOnce(access).mockResolvedValueOnce({ status: 204, data: null })
  await connectManaged(managed(), undefined, () => false, fn, fn, fn, ended)
  expect(api).toHaveBeenLastCalledWith('/media/rooms/example', { method: 'DELETE' })
  vi.mocked(api).mockResolvedValueOnce(access).mockRejectedValueOnce(new Error())
  await connectManaged(managed(), undefined, () => true, fn, fn, fn, ended)
  expect(ended).toHaveBeenCalledOnce()
})
