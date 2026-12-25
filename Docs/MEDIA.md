# Live support media

The existing direct peer demonstration is available when SADA_MEDIA_URL is unset. It keeps in-process signaling and browser-supplied samples. To use shared rooms, enable LiveKit on all API replicas and run at least one media supervisor. In this mode the API disables the direct-call endpoints.

## Local verification

1. From the repository root run `docker compose -f docker-compose.media.yml up -d`. The pinned LiveKit image and example credentials are for loopback only.
2. From backend run `uv sync --locked --extra media`. From frontend run `npm ci`, install Playwright Chromium if needed and run `npm run test:media`. Let the ordinary browser suite finish first since it uses the same local ports.
3. The separate Playwright project starts an isolated test API, a supervisor in the test process and two browser contexts with synthetic microphones. It waits for both received tracks and an actual server-scored window with the scorer offline. It verifies that no browser sample upload occurred and that hanging up closes the other side.
4. Stop the example server with `docker compose -f docker-compose.media.yml down`.

## Running a shared deployment

Set SADA_MEDIA_URL to the browser-visible WSS endpoint. Set SADA_MEDIA_INTERNAL_URL if the supervisor needs another address. Set a dedicated SADA_MEDIA_KEY and SADA_MEDIA_SECRET for the API and supervisor. Keep the secret on the server. Apply revision 0010 and run `uv run --locked --extra media python -m scripts.media` from backend with the same PostgreSQL URL, key, secret, AI endpoint and thresholds as the API. The supervisor should be managed separately from HTTP workers. Use an external LiveKit installation with authenticated signaling and suitable ICE/TURN connectivity. See [LiveKit network configuration](https://docs.livekit.io/transport/self-hosting/ports-firewall/) and [room grants](https://docs.livekit.io/home/server/generating-tokens/).

Customer consent precedes membership. A user lock serializes competing starts. A room lock protects agent claims. Room grants are scoped to one random room and role, with a 60-second admission token. Participants publish microphone tracks only. A hidden read-only monitor subscribes only to the customer's microphone after a claim. PostgreSQL stores short-lived membership, lease, current score and timing. It stores no voice, SDP or admission token. The browser sends a heartbeat every two seconds. Unrefreshed membership expires after 35 seconds. The supervisor deletes ended rooms and retires matching rows. Run the supervisor even if scoring is unavailable.

Samples are mono 16 kHz signed 16-bit PCM. Each complete four-second window contains 128,000 bytes. One assessment at a time is allowed per track. Windows arriving during a slow request are discarded. A worker lease lasts 15 seconds. The worker checks ownership before assessment and again before recording the result. Scores older than 15 seconds appear unavailable and are only shown to the handling agent. The AI service's own retention and model behavior require separate review. Live scores do not authorize account changes or payments.

A multi-replica API may share PostgreSQL and one media deployment. The local test exercises a single SFU. External NAT, TURN, regional failover, provider capacity and trained-model performance require independent testing. The LiveKit browser library is loaded only when joining a managed call.
