# SADA web application

The web client runs React 18 with strict TypeScript and Vite 5. Start with [main.tsx](../frontend/src/main.tsx). [Router.tsx](../frontend/src/app/Router.tsx) loads screens on demand. [Providers.tsx](../frontend/src/app/Providers.tsx) creates one in-memory QueryClient per application and provides session state, recovery UI and connection status.

## Finding a workflow

| Directory under frontend/src | Responsibility |
| --- | --- |
| app | Authentication lifecycle, permission gates, navigation and route setup |
| features/authentication and features/profile | Registration, login, email recovery, password changes, devices and authenticator enrollment |
| features/accounts, features/dashboard and features/notifications | Shared balance and history reads, customer overview and recent updates |
| features/beneficiaries and features/statements | Saved recipients, selected account, posted movements and bilingual downloads |
| features/transfers | History filters, OTP challenge, payment, result and receipt |
| features/support | Ticket history, request forms, microphone lifecycle, playback and mono PCM encoding |
| features/reviews | Claim queue, case evidence, assessment, audit timeline and confirmed decisions |
| features/administration | Settings, roles, audit search, ledger reversal, model report exports and simulator receipts |
| features/calls | Media capture, peer connection, signaling, worklet samples and call status |
| shared | Typed API access, form validation, reusable UI, network status and precise money helpers |
| locales | Arabic and English catalogs, language initialization and document direction |

Keep cross-feature UI in shared components. The linter prevents shared code from importing the application or feature directories. A feature may compose a reusable domain hook such as `useOverview`. The server owns permissions, account eligibility, limits, ledger entries and decisions.

## API and cache

The browser uses same-origin `/api/v1`. Vite proxies requests to FastAPI. The OpenAPI generator imports the app using the locked Python environment and a test database URL. The checked-in [generated contract](../frontend/src/shared/api/generated.ts) describes request and response types. Run `npm run api:generate` after changing an endpoint and review the diff. The contract check compares regenerated output without writing files. TypeScript describes negotiated data at build time. FastAPI validates the wire data at runtime.

`useRead` accepts typed route templates and encodes parameters. Keys combine the resource group and the full path including pagination and filters. Identical reads share an in-flight request. Reads have a ten-second freshness window by default and pass the abort signal through to fetch. Review and activity screens refresh every 15 seconds. Pending assessment checks use 2.5 seconds and stop at a terminal state. Call queue refreshes are disabled during a call. Background interval refresh is disabled. Active WebRTC signaling runs separately from page polling.

After successful writes, invalidate affected groups. The server response supplies the balance and final transaction status. Authentication and payment secrets stay out of mutation variables and durable storage. Automatic mutation retries are disabled. A 401 explicitly marked UNAUTHORIZED can cause a session refresh and a single authenticated repeat. A bad OTP or an uncertain network result cannot trigger that refresh path.

## Payment safety

1. Normalize Arabic and Persian digits, preserve leading account zeroes and validate a positive two-place decimal string. Decimal.js performs monetary arithmetic. Display strings never become the source of an API amount.
2. Debounce the recipient lookup and ignore results for earlier input. A successful precheck supplies the destination name, duplicate warning and challenge ID.
3. Accept six separate digits or a pasted code. A synchronous submission lock protects the interval before React renders the disabled button.
4. Send the challenge ID as the idempotency key. A lost reply leaves the challenge available for explicit retry. The customer can check history first. FastAPI remains authoritative for replay detection.
5. Display the actual completed or held result and invalidate account and transfer reads. The reviewer confirms an explicit decision. A conflict triggers a fresh case read. No decision is replayed after a conflict.

## Identity, media and localization

The browser sends HttpOnly cookies, the web-client header and the CSRF header. Concurrent refreshes share a promise. Web Locks serialize refresh across tabs where supported. Startup network errors have a retry state. Logout, session expiry and cookie changes clear cached data. BroadcastChannel and focus checks coordinate open tabs. Permission checks limit visible routes and actions. Administrator reauthentication is followed by a separate deliberate action and confirmation.

Recording uses the browser microphone with an upload fallback. The encoder exports mono 16 kHz PCM WAV. Cleanup stops tracks, cancels timers and releases temporary URLs. The call can continue if scoring fails. Direct peer signaling runs on one instance. The optional [shared call service](MEDIA.md) loads the LiveKit client on demand and moves customer microphone sampling to the server.

Arabic RTL is the default. Cairo is served locally from public/fonts/cairo. The four variable weight WOFF2 subsets and stylesheet came from @fontsource-variable/cairo 6.0.0 with the CSS family name shortened to Cairo. Keep the [font license](../frontend/public/fonts/cairo/LICENSE.txt) with the files. The language control switches the document direction, translated interface and date presentation. Only the language preference is stored by the application in localStorage. Identifiers use isolated left-to-right rendering where needed. User names, submitted descriptions, evidence, raw status identifiers and audit data retain their source values.

See [testing](FRONTEND_TESTING.md) for verification and [Phase 3.5](PHASE_3_5.md) for measured results.
