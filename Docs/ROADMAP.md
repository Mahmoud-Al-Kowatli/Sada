# Roadmap and backlog

See the [Phase 3 completion report](PHASE_3_FINAL.md), the [Phase 3.0–3.4 verification report](PHASE_3.md) and the [software review](SOFTWARE_REVIEW.md) for scope, integration contracts and verification.

Priority: P0 = needed for the minimum deliverable agreed in the proposal · P1 = demo quality · P2 = nice to have.
Each item has acceptance criteria; a PR that closes an item must add/extend tests and update docs.

## P0 — minimum deliverable
- [x] **Browser recording in the sensitive-request screen** (UI 09 "تأكيد صوتي مباشر"): MediaRecorder → WAV (16-bit PCM, 16 kHz) client-side encode → same `POST /tickets`. AC: 10–60 s recording, waveform meter, retry, mic-denied fallback to upload.
- [x] **Admin screens** (UI 15/16/17): settings form (thresholds, daily limit) with audited save; users & roles table; audit log with filters; ledger view with reverse action (admin only, confirmation). AC: all backed by existing `/admin/*` endpoints; role gating in nav.
- [ ] **B0 trained checkpoint + evaluation report** (see AI_SERVICE.md). AC: service runs with `lfcc_resnet18`, `/health` shows the version, evaluation JSON committed under `ai-service/reports/`.
- [x] **Model evaluation screen** (UI 16): reads `ai-service/reports/*.json` via a new `GET /admin/model-reports` proxy. AC: EER/AUC per model and per channel condition, confusion matrix, CSV/JSON export.
- [x] Verify the PostgreSQL schema against migration 0010 with `alembic check`. The CI workflow includes both test suites, backend quality checks and the frontend build.

## P1 — demo quality
- [x] **Live WebRTC call** between customer and support agent (LiveKit or mediasoup), server-side copy of the customer track → 4 s windows → live score on the agent screen. AC: agent sees a 3-colour indicator updating during the call; call unaffected if AI is down. See [the optional LiveKit service and server-side scoring](MEDIA.md). The default local demo still uses direct peer calls.
- [x] **Redis task queue** for assessments (worker + retry), so `POST /tickets` returns immediately with `assessment_status=PENDING` and the UI polls. AC: killing a worker mid-job does not duplicate records.
- [x] **Signed webhooks** (`HMAC-SHA256`, `event_id`, retry ×3) for `case.opened`, `case.decided`, `transfer.held`. Institution simulator page to receive them.
- [ ] **Grad-CAM heatmap** in the case screen (AI_SERVICE.md). The banking API and UI support an optional PNG with the window index. A real model response is still required.
- [x] **Mobile layouts** (UI 18–20): responsive tweaks for home/transfer/support.
- [x] **Profile page** (UI 22): change password (re-auth), contact data change routed as a sensitive request.
- [x] **Customer notifications**: persistent authenticated inbox and live updates. See [delivery rules](NOTIFICATIONS.md).

## P2 — later
- [x] Arabic and English navigation and banking workflows.
- [ ] Multi-account / multi-currency per customer (needs ERD decision on `customer_id` UQ).
- [ ] Loans / deposits / savings goals module.
- [ ] SIP / VoIP provider integration (Asterisk AudioSocket) — documented as future work in the proposal.
- [ ] Speaker-verification cross-check (out of proposal scope; mention only).

## Known gaps / debts
- `preprocess.to_mono_16k` uses linear interpolation; use `librosa.resample` (kaiser_best) once librosa is installed.
- Development echoes OTPs. The HTTPS SMS and email gateway needs live provider validation.
- Set a dedicated `SADA_EVIDENCE_KEY` on fresh installations. Existing deployments need a key migration before changing it.
- Diagram inconsistency to resolve with the team: UC-01 sequence shows the API writing the hold directly while UC-04 routes money through the Ledger Service; the code already routes both through `modules/ledger/application/posting.py` — update the UC-01 diagram.
