import { test, expect, vi, beforeAll, afterAll, afterEach, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import i18n from '@/locales'
import { Router, createRouter } from '@/app/Router'
import { Providers } from '@/app/Providers'
const account = {
  account_id: 'a',
  account_number: '000012345678',
  available_balance: '1000.10',
  frozen_balance: '50',
  daily_limit: '5000',
  daily_used: '0.01',
  currency: 'SAR',
}
const date = '2026-01-02T14:05:00Z'
const transfer = {
  transfer_id: 'tx',
  reference: 'TR-42',
  source_account_number: account.account_number,
  source_name: 'Sam',
  destination_account_number: '123456',
  destination_name: 'Ola',
  amount: '50.00',
  status: 'HELD',
  triggered_rules: ['NEW_DESTINATION'],
  created_at: date,
  completed_at: date,
  case_reference: 'CASE-1',
}
const ticket = {
  ticket_id: 't',
  request_type: 'RAISE_LIMIT',
  requested_limit: '6000',
  description: 'limit increase',
  consent_at: date,
  reference: 'SUP-1',
  status: 'SUBMITTED',
  assessment_status: 'PENDING',
  created_at: date,
}
const review = {
  ...account,
  case_id: 'c',
  reference: 'CASE-1',
  customer_name: 'Sam',
  subject_reference: 'TR-42',
  subject_type: 'TRANSFER',
  triggered_rules: ['AUDIO_HIGH_SUSPICION'],
  transfer,
  ticket,
  status: 'OPEN',
  timeline: [{ at: date, event: 'OPENED', actor: 'Agent' }],
  audio_available: true,
  assessment: { spoof_score: '0.7', threshold: '0.5', model_version: 'stub', has_external_id: true },
  spoof_score: '0.7',
}
const customer = {
  user_id: 'u',
  email: 'sam@example.com',
  full_name: 'Sam User',
  roles: ['CUSTOMER'],
  permissions: ['accounts.view', 'transfers.view_own', 'transfers.create', 'tickets.manage', 'calls.start'],
}
const staff = {
  ...customer,
  roles: ['SYSTEM_ADMIN', 'REVIEW_EMPLOYEE'],
  permissions: [
    'settings.update',
    'users.manage',
    'security.view',
    'audit.view',
    'ledger.view',
    'ledger.reverse',
    'reports.export',
    'cases.view',
    'cases.claim',
    'cases.decide',
    'evidence.read',
    'calls.answer',
  ],
}
const routers: ReturnType<typeof createRouter>[] = []
const root = '*/api/v1'
const get = (path: string, data: object) => http.get(root + path, () => HttpResponse.json(data))
const notice = {
  notification_id: 'n',
  event_type: 'SENT',
  category: 'financial',
  priority: 'normal',
  resource_type: 'transfer',
  resource_id: 'tx',
  payload: { reference: 'TR-43', amount: '12.00', currency: 'SAR' },
  created_at: date,
  read_at: null,
}
const server = setupServer(
  get('/notifications/unread-count', { count: 1 }),
  http.get(root + '/notifications', ({ request }) =>
    HttpResponse.json({ items: request.url.includes('limit=3') ? [] : [notice], next_cursor: null }),
  ),
  get('/accounts', [account]),
  get('/accounts/a/transfers', [transfer]),
  get('/accounts/lookup/123456', { display_name: 'Ola' }),
  get('/transfers/tx', { transfer, posting: 'posted', reversal: 'rev', explanation: 'held' }),
  get('/tickets', [ticket]),
  get('/tickets/t', { ...ticket, assessment_status: 'DONE' }),
  get('/auth/sessions', [
    { session_id: 's1', device: 'Chrome', created_at: date, current: true },
    { session_id: 's2', device: 'Firefox', created_at: date, current: false },
  ]),
  get('/cases', [review]),
  get('/cases/submitted', [ticket]),
  get('/cases/c', review),
  get('/admin/stats', { open_cases: 1 }),
  get('/admin/settings', { settings: { 'risk.audio_threshold': '0.6' } }),
  get('/admin/users', [{ ...customer, user_id: 'other' }]),
  get('/admin/audit', [
    { audit_id: 'log', actor_name: 'Sam', event_type: 'LOGGED_IN', created_at: date, entity_type: 'USER' },
  ]),
  get('/admin/ledger', [
    {
      ledger_tx_id: 'item',
      posted_at: date,
      status: 'POSTED',
      entries: [{ entry_type: 'DEBIT', amount: '50', account_id: 'a' }],
    },
  ]),
  get('/admin/receipts', [{ event_id: 'receipt', kind: 'TEST_EVENT', subject_id: 'a', received_at: date }]),
  get('/admin/model-reports', [
    {
      model_version: '=demo',
      conditions: [
        {
          condition: 'phone',
          eer: 0.01,
          auc: 0.95,
          confusion_matrix: [
            [1, 2],
            [3, 4],
          ],
        },
      ],
    },
  ]),
  get('/media/config', { enabled: false }),
  get('/calls', [{ id: 'call', name: 'Caller' }]),
  http.post(root + '/transfers/precheck', () =>
    HttpResponse.json({ otp_id: 'same', destination_name: 'Ola', duplicate_warning: true }),
  ),
  http.post(root + '/auth/totp/enroll', () =>
    HttpResponse.json({ uri: 'otpauth://totp/test?secret=ABCDEF' }),
  ),
  http.post(root + '/auth/*', () => HttpResponse.json({})),
  http.put(root + '/auth/password', () => new HttpResponse(null, { status: 204 })),
  http.delete(root + '/auth/sessions/s2', () => new HttpResponse(null, { status: 204 })),
  http.put(root + '/admin/*', () => new HttpResponse(null, { status: 204 })),
  http.post(root + '/admin/ledger/item/reverse', () => HttpResponse.json({})),
  http.post(root + '/cases/submitted/t/claim', () => HttpResponse.json(review)),
  http.post(root + '/cases/c/decision', () => HttpResponse.json({})),
  http.get(
    root + '/cases/c/audio',
    () => new HttpResponse(new ArrayBuffer(2), { headers: { 'Content-Type': 'audio/wav' } }),
  ),
  http.get(
    root + '/cases/c/heatmap',
    () => new HttpResponse(new ArrayBuffer(2), { headers: { 'Content-Type': 'image/png' } }),
  ),
)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
beforeEach(async () => {
  await i18n.changeLanguage('en')
  Object.defineProperty(URL, 'createObjectURL', {
    value: vi.fn((file: Blob) =>
      file.type?.startsWith('text/') || file.type === 'application/json' ? 'blob:export' : 'blob:audio',
    ),
    configurable: true,
  })
  Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), configurable: true })
})
afterEach(() => {
  for (const router of routers.splice(0)) router.dispose()
  server.resetHandlers()
  document.cookie = 'sada_csrf=;path=/;max-age=0'
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})
function mount(path: string, as = customer) {
  server.use(get('/auth/me', as))
  if (!['/login', '/register', '/recover'].includes(path)) document.cookie = 'sada_csrf=csrf;path=/'
  history.replaceState(null, '', path)
  const router = createRouter()
  routers.push(router)
  return render(
    <Providers>
      <Router router={router} />
    </Providers>,
  )
}
const fill = (input: HTMLElement, value: string) => fireEvent.change(input, { target: { value } })
const button = (name: string | RegExp) => screen.findByRole('button', { name })
const click = async (name: string | RegExp) => fireEvent.click(await button(name))
async function approve() {
  const modal = await screen.findByRole('dialog')
  fireEvent.click(within(modal).getByText('Confirm'))
}
test('login errors and success, dashboard, activity, logout', async () => {
  let attempts = 0
  server.use(
    http.post(root + '/auth/login', () =>
      ++attempts === 1
        ? HttpResponse.json({ code: 'BAD_CREDENTIALS' }, { status: 401 })
        : HttpResponse.json({}),
    ),
  )
  mount('/login')
  fill(await screen.findByLabelText('Email'), 'sam@example.com')
  fill(screen.getByLabelText('Password'), 'secret')
  await click('Sign in')
  expect(await screen.findByRole('alert')).toHaveTextContent('Check')
  document.cookie = 'sada_csrf=test;path=/'
  await click('Sign in')
  expect(await screen.findByText('1,000.10')).toBeVisible()
  expect(screen.getByText(/4,999.99/)).toBeVisible()
  fireEvent.click(screen.getByText('Notifications'))
  expect(await screen.findByText(/Outgoing transfer/)).toBeVisible()
  await click('Sign out')
  expect(await screen.findByText('Welcome to SADA')).toBeVisible()
})
test('registration validates matching passwords and routes to the new account', async () => {
  mount('/register')
  fill(await screen.findByLabelText('Full name'), 'Sam User')
  fill(screen.getByLabelText('Email'), customer.email)
  fill(screen.getByLabelText('Password'), 'Hello#123')
  fill(screen.getByLabelText('Confirm password'), 'Hello#124')
  fireEvent.click(screen.getByRole('checkbox'))
  await click('Create personal account')
  expect(await screen.findByRole('alert')).toHaveTextContent('match')
  fill(screen.getByLabelText('Confirm password'), 'Hello#123')
  await click('Create personal account')
  expect(await screen.findByText('TR-42')).toBeInTheDocument()
})
test('forgot and reset validate a proof and clear the fields', async () => {
  mount('/recover')
  fill(await screen.findByLabelText('Email'), customer.email)
  await click('Request recovery code')
  await screen.findByText(/15 minutes/)
  fill(screen.getByLabelText('Recovery code'), 't'.repeat(45))
  fill(screen.getByLabelText('New password'), 'Secret#123')
  await click('Update password')
  await screen.findByText(/Password updated/)
})
test('payment validation, OTP paste, invalid code, lost response and idempotent manual retry', async () => {
  const keys: string[] = []
  server.use(
    http.post(root + '/transfers', ({ request }) => {
      keys.push(request.headers.get('Idempotency-Key')!)
      if (keys.length === 1) return HttpResponse.json({ code: 'INVALID_OTP' }, { status: 400 })
      if (keys.length === 2) return HttpResponse.error()
      return HttpResponse.json(transfer, { status: 202 })
    }),
  )
  mount('/transfers/new')
  fill(await screen.findByLabelText('Recipient number'), '١٢٣٤٥٦')
  fill(screen.getByLabelText('Transfer amount'), '0.001')
  fill(screen.getByLabelText('Note to recipient'), 'note')
  await waitFor(() => expect(screen.getByText('Continue to verification')).toBeEnabled())
  await click('Continue to verification')
  await screen.findByText(/two decimal/)
  fill(screen.getByLabelText('Transfer amount'), '٥٠٫٠٠')
  await click('Continue to verification')
  const first = await screen.findByLabelText('Verification digit 1')
  expect(await button(/Confirm transfer/)).toBeDisabled()
  fill(first, '1')
  fireEvent.keyDown(screen.getByLabelText('Verification digit 2'), { key: 'Backspace' })
  expect(first).toHaveFocus()
  fireEvent.paste(first, { clipboardData: { getData: () => '١٢٣٤٥٦' } })
  await click(/Confirm transfer/)
  await screen.findByText(/Invalid verification code/)
  fill(first, '123456')
  await click(/Confirm transfer/)
  await screen.findByText(/Result unconfirmed/)
  expect(keys).toHaveLength(2)
  await click(/Confirm transfer/)
  await screen.findByText('Transfer under review')
  expect(keys).toEqual(['same', 'same', 'same'])
  fireEvent.click(screen.getByText('Transfer details'))
  expect(await screen.findByText('posted')).toBeVisible()
  expect(screen.getByText('rev')).toBeVisible()
})
test('history page, filters, pagination, empty and permission guard', async () => {
  server.use(
    http.get(root + '/accounts/a/transfers', ({ request }) => {
      const p = new URL(request.url).searchParams
      return HttpResponse.json(
        p.get('direction') || p.get('offset') === '25'
          ? []
          : Array.from({ length: 26 }, (_, i) => ({
              ...transfer,
              transfer_id: String(i),
              reference: 'item' + i,
            })),
      )
    }),
  )
  mount('/transfers', { ...customer, permissions: ['accounts.view', 'transfers.view_own'] })
  await screen.findByText('item24')
  expect(screen.queryByText('item25')).toBeNull()
  expect(screen.queryByText(/New internal/)).toBeNull()
  await click('Next')
  await screen.findByText('No transfers yet.')
  await click('Previous')
  await screen.findByText('item24')
  fill(screen.getByLabelText('Direction'), 'incoming')
  await screen.findByText('No transfers yet.')
  fill(screen.getByLabelText('Start date'), '2024-01-01')
  fill(screen.getByLabelText('End date'), '2025-01-01')
})
test('forbidden page avoids rendering administrator data', async () => {
  mount('/admin/users')
  expect(await screen.findByText('TR-42')).toBeVisible()
  expect(location.pathname).toBe('/')
})
test('session expiry and offline banner', async () => {
  mount('/')
  await screen.findByText('TR-42')
  const online = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  act(() => {
    window.dispatchEvent(new Event('offline'))
  })
  expect(screen.getByText(/Offline/)).toBeVisible()
  online.mockReturnValue(true)
  act(() => {
    window.dispatchEvent(new Event('online'))
    window.dispatchEvent(new Event('session-expired'))
  })
  await screen.findByText('Welcome to SADA')
  expect(screen.queryByText('TR-42')).toBeNull()
})
test('retry failed account load', async () => {
  let down = true
  server.use(http.get(root + '/accounts', () => (down ? HttpResponse.error() : HttpResponse.json([account]))))
  mount('/')
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to reach')
  down = false
  await click('Try again')
  await screen.findByText('TR-42')
})
test('administration, cancel then save, role changes, filters, ledger and exports', async () => {
  const user = userEvent.setup()
  mount('/admin/settings', staff)
  fill(await screen.findByRole('spinbutton'), '0.7')
  await click('Save')
  await screen.findByRole('dialog')
  await user.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  await click('Save')
  await approve()
  await screen.findByText(/Saved and recorded/)
  fireEvent.click(screen.getByText('Users and permissions'))
  await screen.findByText(customer.email)
  fireEvent.click(screen.getByLabelText('Reviewer'))
  await click('Save roles')
  await approve()
  await screen.findByText(/Saved and recorded/)
  fireEvent.click(screen.getByText('Audit log'))
  await screen.findByText('Sam')
  fill(screen.getByRole('searchbox'), 'none')
  expect(screen.getByText('No results')).toBeVisible()
  fireEvent.click(screen.getByText('General ledger'))
  await click('Reverse posting')
  await approve()
  await screen.findByText(/Saved and recorded/)
  fireEvent.click(screen.getByText('Institution simulator'))
  await screen.findByText('TEST_EVENT')
  fireEvent.click(screen.getByText('Model evaluation'))
  const download = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  await click('Download CSV')
  await click('Download JSON')
  expect(download).toHaveBeenCalledTimes(2)
})

test('session list, revoke a device, request verification and enroll a factor', async () => {
  mount('/profile')
  await screen.findByText('Chrome')
  await click('End session')
  await waitFor(() => expect(screen.getByText('End session')).toBeEnabled())
  fireEvent.click(screen.getByText('Verify email'))
  await click('Request verification code')
  await screen.findByText(/Email verification code requested/)
  fireEvent.click(screen.getByText(/Authenticator app ·/))
  fill(screen.getByLabelText('Confirm password'), 'password')
  await click('Set up authenticator app')
  await screen.findByText('ABCDEF')
  await userEvent.type(screen.getByLabelText('Confirm password'), 'newpassword')
  fill(screen.getByLabelText('Authenticator app code'), '123456')
  await click('Enable authentication')
  await screen.findByText('Welcome to SADA')
})
test('password change only signs out on success', async () => {
  let fail = true
  server.use(
    http.put(root + '/auth/password', () =>
      fail
        ? HttpResponse.json({ code: 'BAD_CREDENTIALS' }, { status: 400 })
        : new HttpResponse(null, { status: 204 }),
    ),
  )
  mount('/profile')
  fill(await screen.findByLabelText('Current password'), 'wrong')
  fill(screen.getByLabelText('New password'), 'Password#12')
  await click('Change password')
  expect(await screen.findByRole('alert')).toHaveTextContent('Check')
  fail = false
  fill(screen.getByLabelText('Current password'), 'correct')
  await click('Change password')
  await screen.findByText('Welcome to SADA')
})
test('queue claim, evidence, reason required and decision confirmation', async () => {
  let claimed = false
  server.use(
    http.post(root + '/cases/c/claim', () => {
      claimed = true
      return HttpResponse.json(review)
    }),
    http.get(root + '/cases/c', () =>
      HttpResponse.json({ ...review, assigned_reviewer_id: claimed ? 'u' : null }),
    ),
  )
  mount('/review', staff)
  await click('Claim request')
  await click('Claim case')
  const reason = await screen.findByLabelText('Decision rationale')
  expect(await button('Accept')).toBeDisabled()
  await click(/Listen/)
  await click('Request map from model')
  await screen.findByRole('img')
  expect(document.querySelector('audio')).toHaveAttribute('src', 'blob:audio')
  fill(reason, 'validated details')
  await click('Accept')
  await screen.findByRole('dialog')
  await click('Cancel')
  expect(reason).toHaveValue('validated details')
  await click('Reject')
  await approve()
  await screen.findByText('Review each case in context')
  expect(vi.mocked(URL.revokeObjectURL).mock.calls.filter(([url]) => url === 'blob:audio')).toHaveLength(2)
})
test('another reviewer cannot act or play protected evidence', async () => {
  server.use(
    get('/cases/c', { ...review, status: 'IN_REVIEW', assigned_reviewer_id: 'other', assessment: null }),
  )
  mount('/review/c', { ...staff, permissions: ['cases.view'] })
  expect(await button(/Claimed by another reviewer/)).toBeDisabled()
  expect(screen.queryByText(/Listen/)).toBeNull()
})
test('support request upload validates files, confirms consent, polls, tracks ticket', async () => {
  server.use(http.post(root + '/tickets', () => HttpResponse.json(ticket)))
  mount('/support/new')
  const kind = await screen.findByLabelText('Request type')
  fill(kind, 'RELEASE_HELD')
  await screen.findByText(/TR-42/)
  fill(kind, 'UPDATE_CONTACT')
  fill(screen.getByLabelText('New phone number'), '+966500000000')
  fill(kind, 'RAISE_LIMIT')
  fill(screen.getByLabelText('Requested daily limit in SAR'), '٦٠٠٠')
  fill(screen.getByLabelText('Request description'), 'Please raise the limit')
  const attach = (name: string) =>
    fireEvent.change(screen.getByLabelText('Upload recording'), {
      target: { files: [new File(['data'], name)] },
    })
  attach('bad.txt')
  await screen.findByText(/Select a valid/)
  attach('clip.wav')
  await click('Delete and record again')
  attach('audio.flac')
  expect(await button('Submit securely')).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox'))
  await click('Submit securely')
  await screen.findByText(/DONE/)
  await click('Track ticket')
  await waitFor(() => expect(screen.getByRole('table')).toHaveTextContent('SUP-1'))
})
test('recording permission errors and microphone cancellation release tracks', async () => {
  const stop = vi.fn()
  let grant: () => void = () => {}
  const getUserMedia = vi
    .fn()
    .mockRejectedValueOnce(new Error('denied'))
    .mockImplementation(
      () =>
        new Promise((resolve) => {
          grant = () => resolve({ getTracks: () => [{ stop }] })
        }),
    )
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
  mount('/support/new')
  await click('Start recording')
  await screen.findByText(/Microphone unavailable/)
  await click('Start recording')
  await click('Cancel microphone request')
  await act(async () => grant())
  expect(stop).toHaveBeenCalledOnce()
})
test.each([true, false])('call lifecycle and cleanup (agent %s)', async (agent) => {
  const stop = vi.fn(),
    close = vi.fn()
  Object.defineProperty(navigator, 'mediaDevices', {
    value: { getUserMedia: async () => ({ getTracks: () => [{ stop }], getAudioTracks: () => [{ stop }] }) },
    configurable: true,
  })
  class Peer {
    iceGatheringState = 'complete'
    localDescription = { sdp: 'offer' }
    connectionState = 'connected'
    onconnectionstatechange?: () => void
    setLocalDescription = vi.fn()
    setRemoteDescription = () => {
      this.onconnectionstatechange?.()
    }
    addTrack = vi.fn()
    close = close
  }
  vi.stubGlobal('RTCPeerConnection', Peer)
  server.use(
    http.post(root + '/calls', () => HttpResponse.json({ id: 'call' })),
    http.post(root + '/calls/call/claim', () => HttpResponse.json({ sdp: 'offer' })),
    http.post(root + '/calls/call/answer', () => HttpResponse.json({})),
    get('/calls/call', {
      sdp: 'answer',
      score: { level: 'unknown', value: null, status: 'offline', model: 'v1' },
    }),
    http.delete(root + '/calls/call', () => HttpResponse.json({})),
  )
  mount('/calls', agent ? staff : customer)
  if (agent) {
    await click('Answer call')
    await screen.findByText(/Assessment unavailable/)
  } else {
    fireEvent.click(await screen.findByRole('checkbox'))
    await click('Call support')
    await screen.findByText(/Assessment could not start/)
  }
  await click('End call')
  expect(stop).toHaveBeenCalledOnce()
  expect(close).toHaveBeenCalledOnce()
})
test('failed logout leaves the signed-in user able to retry', async () => {
  server.use(http.post(root + '/auth/logout', () => HttpResponse.error()))
  mount('/')
  await screen.findByText('TR-42')
  await click('Sign out')
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to reach')
  expect(screen.getByText('TR-42')).toBeVisible()
})
test('completed payment renders settlement even after a rejected precheck', async () => {
  let fail = true
  server.use(
    http.post(root + '/transfers/precheck', () =>
      fail
        ? HttpResponse.json({ code: 'INSUFFICIENT_FUNDS' }, { status: 409 })
        : HttpResponse.json({ otp_id: 'approved', destination_name: 'Ola', dev_otp_code: '567890' }),
    ),
    http.post(root + '/transfers', () => HttpResponse.json({ ...transfer, status: 'COMPLETED' })),
  )
  mount('/transfers/new')
  fill(await screen.findByLabelText('Recipient number'), '123456')
  fill(screen.getByLabelText('Transfer amount'), '50.00')
  await waitFor(() => expect(screen.getByText('Continue to verification')).toBeEnabled())
  await click('Continue to verification')
  await screen.findByText(/Insufficient/)
  fail = false
  await click('Continue to verification')
  await screen.findByText('567890')
  fill(screen.getByLabelText('Verification digit 1'), '567890')
  await click(/Confirm transfer/)
  await screen.findByText('Transfer successful')
})

test('unsaved money fields survive cancel and warn on browser exit', async () => {
  mount('/transfers/new')
  fill(await screen.findByLabelText('Transfer amount'), '20.50')
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  expect(event.defaultPrevented).toBe(true)
  fireEvent.click(screen.getByText('Home'))
  await click('Cancel')
  expect(screen.getByLabelText('Transfer amount')).toHaveValue('20.50')
  fireEvent.click(screen.getByText('Home'))
  await approve()
  await screen.findByText('TR-42')
})
test('startup network failure is distinct from expiry', async () => {
  server.use(http.get(root + '/auth/me', () => HttpResponse.error()))
  document.cookie = 'sada_csrf=test;path=/'
  history.replaceState(null, '', '/')
  const router = createRouter()
  routers.push(router)
  render(
    <Providers>
      <Router router={router} />
    </Providers>,
  )
  expect(await screen.findByRole('alert')).toHaveTextContent('could not load your session')
  expect(screen.queryByText('Welcome to SADA')).toBeNull()
})
test('changing cookies while another tab is active removes previous data', async () => {
  mount('/')
  await screen.findByText('TR-42')
  document.cookie = 'sada_csrf=changed;path=/'
  act(() => {
    window.dispatchEvent(new Event('focus'))
  })
  await screen.findByText('Welcome to SADA')
  expect(screen.queryByText('TR-42')).toBeNull()
})

test('returning to edit clears the challenge and a declined payment keeps the form editable', async () => {
  server.use(
    http.post(root + '/transfers', () =>
      HttpResponse.json({ code: 'DAILY_LIMIT_EXCEEDED' }, { status: 422 }),
    ),
  )
  mount('/transfers/new')
  fill(await screen.findByLabelText('Recipient number'), '123456')
  fill(screen.getByLabelText('Transfer amount'), '250')
  await waitFor(() => expect(screen.getByText('Continue to verification')).toBeEnabled())
  await click('Continue to verification')
  await click('Back')
  expect(screen.getByLabelText('Transfer amount')).toHaveValue('250')
  await click('Continue to verification')
  fill(await screen.findByLabelText('Verification digit 1'), '654321')
  await click(/Confirm transfer/)
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Daily limit exceeded'))
  expect(screen.queryByLabelText('Verification digit 1')).toBeNull()
})

const saver = { ...customer, permissions: [...customer.permissions, 'beneficiaries.manage'] }
const beneficiary = {
  beneficiary_id: 'b',
  account_number: '123456',
  full_name: 'Ola',
  nickname: 'Work',
  currency: 'SAR',
}
test('directory searches, saves normalized numbers, renames and removes with consent', async () => {
  let list: (typeof beneficiary)[] = []
  server.use(
    http.get(root + '/beneficiaries', () => HttpResponse.json(list)),
    http.post(root + '/beneficiaries', async ({ request }) => {
      const body = await request.json()
      if (list.length) return HttpResponse.json({ code: 'BENEFICIARY_EXISTS' }, { status: 409 })
      expect(body).toEqual({ account_number: '123456', nickname: 'Work' })
      list = [beneficiary]
      return HttpResponse.json(beneficiary, { status: 201 })
    }),
    http.patch(root + '/beneficiaries/b', () => {
      list = [{ ...beneficiary, nickname: 'Payroll' }]
      return new HttpResponse(null, { status: 204 })
    }),
    http.delete(root + '/beneficiaries/b', () => {
      list = []
      return new HttpResponse(null, { status: 204 })
    }),
  )
  mount('/beneficiaries', saver)
  await screen.findByText('No results')
  await click('Add beneficiary')
  await click('Cancel')
  for (let i = 0; i < 2; i++) {
    await click('Add beneficiary')
    fill(await screen.findByLabelText('Recipient number'), '١٢٣٤٥٦')
    fill(screen.getByLabelText('Private nickname'), ' Work ')
    await waitFor(() => expect(screen.getByText('Confirm and save')).toBeEnabled())
    await click('Confirm and save')
    if (!i) await screen.findByText('Work')
    else {
      await screen.findByText(/already saved/)
      await click('Cancel')
    }
  }
  fill(screen.getByLabelText(/Search by name/), 'Work')
  await screen.findByText('Work')
  await click('Edit nickname')
  fill(await screen.findByLabelText('Private nickname'), 'Payroll')
  await click('Confirm and save')
  await screen.findByText('Payroll')
  await click('Remove')
  await click('Cancel')
  await click('Remove')
  await approve()
  await screen.findByText('Beneficiary removed')
  await screen.findByText('No results')
})
test('saved transfer resolves by ID, clears stale data and rechecks currency before OTP', async () => {
  let currency = 'USD'
  server.use(
    get('/beneficiaries', [beneficiary]),
    get('/beneficiaries/b', beneficiary),
    http.get(root + '/accounts/lookup/123456', () => HttpResponse.json({ display_name: 'Ola', currency })),
  )
  mount('/beneficiaries', saver)
  fireEvent.click(await screen.findByText('Transfer'))
  await screen.findByText(/Account verified/)
  expect(screen.getByLabelText('Recipient number')).toHaveAttribute('readonly')
  await click('New recipient')
  expect(screen.getByLabelText('Recipient number')).toHaveValue('')
  await click('Saved beneficiaries')
  await click(/Work/)
  await screen.findByText(/Account verified/)
  fill(screen.getByLabelText('Transfer amount'), '50')
  await click('Continue to verification')
  await screen.findByText(/recipient changed/)
  currency = 'SAR'
  await click('Continue to verification')
  await screen.findByLabelText('Verification digit 1')
})
test('save after a completed payment without repeating the payment', async () => {
  const post = vi.fn()
  server.use(
    http.post(root + '/transfers', () => {
      post()
      return HttpResponse.json({ ...transfer, status: 'COMPLETED' })
    }),
    http.post(root + '/beneficiaries', () => HttpResponse.json(beneficiary, { status: 201 })),
  )
  mount('/transfers/new', saver)
  fill(await screen.findByLabelText('Recipient number'), '123456')
  fill(screen.getByLabelText('Transfer amount'), '50')
  await screen.findByText(/Account verified/)
  await click('Continue to verification')
  fill(await screen.findByLabelText('Verification digit 1'), '123456')
  await click(/Confirm transfer/)
  await click('Add beneficiary')
  fill(await screen.findByLabelText('Private nickname'), 'Personal')
  await waitFor(() => expect(screen.getByText('Confirm and save')).toBeEnabled())
  await click('Confirm and save')
  await screen.findByText('Beneficiary saved')
  expect(post).toHaveBeenCalledOnce()
})
const statement = {
  start: '2026-01-01',
  end: '2026-01-31',
  opening: '125.50',
  closing: '145.95',
  credits: '40.45',
  debits: '20.00',
  basis: 'OPENING',
  timezone: 'Asia/Riyadh',
  currency: 'SAR',
  period_count: 26,
  count: 26,
  rows: [
    {
      posted_at: date,
      amount: '-20.00',
      type: 'TRANSFER',
      reference: 'TR-2',
      transfer_id: 'tx',
      ledger_tx_id: 'id',
      balance: '105.50',
    },
    {
      posted_at: date,
      amount: '40.45',
      type: 'REVERSAL',
      reference: null,
      ledger_tx_id: 'other',
      balance: '145.95',
    },
  ],
}
test('statements retain full totals, page, handle custom dates, exports and account switch', async () => {
  const download = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  server.use(
    get('/accounts', [account, { ...account, account_id: 'b', account_number: '0000000123' }]),
    get('/accounts/b/statement', { ...statement, rows: [], count: 0 }),
    http.get(root + '/accounts/a/statement', ({ request }) => {
      const search = new URL(request.url).searchParams
      if (search.has('format'))
        return new HttpResponse('file', {
          headers: {
            'Content-Type': search.get('format') === 'csv' ? 'text/csv; charset=utf-8' : 'application/pdf',
          },
        })
      return HttpResponse.json({
        ...statement,
        direction: search.get('direction'),
        rows: search.get('offset') === '25' ? [statement.rows[1]] : statement.rows,
      })
    }),
  )
  mount('/statements')
  expect(await screen.findByText('TR-2')).toHaveAttribute('href', '/transfers/tx')
  await click('Next')
  await waitFor(() => expect(screen.queryByText('TR-2')).toBeNull())
  await click('Previous')
  await screen.findByText('TR-2')
  fill(screen.getByLabelText(/Period/), 'custom')
  fill(screen.getByLabelText('From'), '2026-01-31')
  fill(screen.getByLabelText('To date'), '2026-01-01')
  await click('Apply filters')
  await screen.findByText('Check the date range.')
  fill(screen.getByLabelText('From'), '2026-01-01')
  fill(screen.getByLabelText(/Direction/), 'incoming')
  await click('Apply filters')
  await screen.findByText('TR-2')
  await click('Download CSV')
  await waitFor(() => expect(download).toHaveBeenCalledTimes(1))
  await click('Download PDF')
  await waitFor(() => expect(download).toHaveBeenCalledTimes(2))
  server.use(
    http.get(root + '/accounts/a/statement', () =>
      HttpResponse.json({ code: 'NARROW_PERIOD' }, { status: 422 }),
    ),
  )
  await click('Download CSV')
  await screen.findByText(/shorter period/)
  fill(screen.getByLabelText('Selected account'), 'b')
  await screen.findByText(/No posted entries/)
  expect(location.pathname).toBe('/accounts/b/statement')
})
test('inbox cursors, filtering, mark read, unread, cutoff, recent menu and ticket destination', async () => {
  let read = false
  server.use(
    get('/tickets/t', ticket),
    get('/notifications/unread-count', { count: 120 }),
    http.get(root + '/notifications', ({ request }) => {
      const older = request.url.includes('cursor=')
      const n = {
        ...notice,
        event_type: 'SUBMITTED',
        resource_type: 'ticket',
        resource_id: 't',
        priority: 'urgent',
        read_at: read ? date : null,
      }
      return HttpResponse.json({ items: older ? [notice] : [n], next_cursor: older ? null : 'n' })
    }),
    http.patch(root + '/notifications/n/:verb', ({ params }) => {
      read = params.verb === 'read'
      return new HttpResponse(null, { status: 204 })
    }),
    http.post(root + '/notifications/read-all', () => {
      read = true
      return new HttpResponse(null, { status: 204 })
    }),
  )
  mount('/activity')
  await screen.findByText('99+')
  await click('Next')
  await screen.findByText(/Outgoing transfer/)
  await click('Previous')
  await click('Mark as read')
  await click('Mark as unread')
  await button('Mark as read')
  await click('Mark all as read')
  await button('Mark as unread')
  fill(screen.getByLabelText(/Category/), 'security')
  fireEvent.click(screen.getByLabelText('Unread only'))
  await click(/Recent notifications/)
  await click('Close')
  await click(/Recent notifications/)
  const menu = await screen.findByRole('dialog')
  fireEvent.click(await within(menu).findByText(/Support request submitted/))
  await screen.findByText('limit increase')
})
test('event stream recovers from interruption, refreshes and closes on unmount', async () => {
  const close = vi.fn(),
    refresh = vi.fn()
  const streams: MockStream[] = []
  class MockStream {
    onmessage = () => {}
    onerror = () => {}
    onopen = () => {}
    addEventListener = vi.fn()
    close = close
    constructor() {
      streams.push(this)
    }
  }
  vi.stubGlobal('EventSource', MockStream)
  server.use(
    http.get(root + '/notifications/unread-count', () => {
      refresh()
      return HttpResponse.json({ count: 0 })
    }),
  )
  const screenView = mount('/notifications')
  await screen.findByText(/Outgoing transfer/)
  await waitFor(() => expect(refresh).toHaveBeenCalled())
  const first = streams[0]
  act(() => {
    first.onopen()
    first.onmessage()
    first.onerror()
  })
  expect(close).toHaveBeenCalledOnce()
  await waitFor(() => expect(streams.at(-1)).not.toBe(first), { timeout: 3000 })
  screenView.unmount()
  expect(close).toHaveBeenCalledTimes(2)
})
test('staff reconciliation link displays differences and authorized paging', async () => {
  server.use(
    get('/admin/reconciliations/r', {
      run: { accounts_checked: 3, postings_checked: 5, issue_count: 51 },
      issues: [{ issue_id: 'e', code: 'BALANCE', entity_id: 'a', expected: '50', actual: '0' }],
    }),
  )
  mount('/reconciliation/r', { ...staff, permissions: [...staff.permissions, 'ledger.reconcile'] })
  await screen.findByText(/BALANCE/)
  await click('Next')
  await screen.findByText(/BALANCE/)
})

test('failed job is only retried after confirmation and queue status refreshes', async () => {
  const job = {
    event_id: 'evt',
    kind: 'case.opened',
    state: 'FAILED',
    failure: 'WEBHOOK_UNAVAILABLE',
    attempts: 4,
    retries: 0,
    due_at: date,
  }
  let pending = false
  server.use(
    http.get(root + '/admin/jobs', ({ request }) =>
      HttpResponse.json({
        items: pending
          ? request.url.includes('FAILED')
            ? []
            : [{ ...job, state: 'PENDING', failure: null }]
          : [job],
        workers: pending ? [{ worker_id: 'one', mode: 'database', healthy: true, seen_at: date }] : [],
        counts: pending ? { PENDING: 1 } : { FAILED: 1 },
      }),
    ),
    http.post(root + '/admin/jobs/evt/retry', () => {
      pending = true
      return new HttpResponse(null, { status: 204 })
    }),
  )
  mount('/admin/jobs', { ...staff, permissions: [...staff.permissions, 'jobs.manage'] })
  await screen.findByText(/No active workers/)
  await click('Retry job')
  expect(pending).toBe(false)
  await approve()
  await screen.findByText(/Database fallback/)
  fill(screen.getByLabelText(/Job status/), '')
  await screen.findByText(/case.opened/)
  expect(screen.queryByText('Retry job')).toBeNull()
})
