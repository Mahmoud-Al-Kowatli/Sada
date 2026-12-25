"""Run with uv run --extra media python -m scripts.media."""

import asyncio
import logging
from uuid import uuid4

from livekit import api, rtc

from app.core.config import get_settings
from app.modules.support.application import live_audio as audio
from app.modules.support.application import rooms


async def consume(track, key, worker):
    stream = rtc.AudioStream(track, sample_rate=16000, num_channels=1, capacity=80)
    pending = bytearray()
    task = None
    try:
        async for event in stream:
            pending.extend(bytes(event.frame.data))
            if len(pending) >= audio.WINDOW:
                # Drop windows when scoring lags. Never queue audio or delay the call.
                if not task or task.done():
                    if task and task.exception():
                        logging.warning("Scoring failed for a live window")
                    task = asyncio.create_task(
                        asyncio.to_thread(audio.score, key, worker, bytes(pending[: audio.WINDOW]))
                    )
                del pending[: audio.WINDOW]
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await stream.aclose()


async def listen(key, worker, url):
    room = rtc.Room()
    tasks = set()
    disconnected = asyncio.Event()

    @room.on("track_published")
    def subscribe(publication, participant):
        if participant.identity == "customer" and publication.source == rtc.TrackSource.SOURCE_MICROPHONE:
            publication.set_subscribed(True)

    @room.on("track_subscribed")
    def track_attached(track, publication, participant):
        if participant.identity == "customer" and publication.source == rtc.TrackSource.SOURCE_MICROPHONE:
            task = asyncio.create_task(consume(track, key, worker))
            tasks.add(task)

            def completed(done):
                tasks.discard(done)
                if not done.cancelled() and done.exception():
                    disconnected.set()

            task.add_done_callback(completed)

    @room.on("disconnected")
    def done(*_):
        disconnected.set()

    try:
        await room.connect(
            url,
            rooms.access(key, "monitor")["token"],
            rtc.RoomOptions(auto_subscribe=False, connect_timeout=8),
        )
        for participant in room.remote_participants.values():
            for pub in participant.track_publications.values():
                subscribe(pub, participant)
        await disconnected.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await room.disconnect()


async def main():
    cfg = get_settings()
    url = cfg.media_internal_url or cfg.media_url
    if not url:
        raise RuntimeError("Missing SADA_MEDIA_URL")
    worker = uuid4()
    tasks = {}
    async with api.LiveKitAPI(url, cfg.media_key, cfg.media_secret) as service:

        async def close(key):
            try:
                await service.room.delete_room(api.DeleteRoomRequest(room=rooms.name(key)))
            except api.TwirpError as exc:
                if exc.code != "not_found":
                    raise
            await asyncio.to_thread(audio.retire, key, worker)

        try:
            while True:
                try:
                    active, closing = await asyncio.to_thread(audio.leases, worker)
                    for key, task in list(tasks.items()):
                        if key not in active or task.done():
                            task.cancel()
                            await asyncio.gather(task, return_exceptions=True)
                            tasks.pop(key)
                    for key in active - set(tasks):
                        tasks[key] = asyncio.create_task(listen(key, worker, url))
                    if closing:
                        await asyncio.wait_for(asyncio.gather(*(close(key) for key in closing)), timeout=5)
                except Exception as exc:
                    logging.warning("Media supervision retry (%s)", type(exc).__name__)
                await asyncio.sleep(2)
        finally:
            for task in tasks.values():
                task.cancel()
            await asyncio.gather(*tasks.values(), return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
