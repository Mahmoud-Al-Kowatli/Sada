import { Suspense, lazy } from 'react'
import {
  Navigate,
  createBrowserRouter,
  createRoutesFromElements,
  RouterProvider,
  Route,
} from 'react-router-dom'
import { Gate, Shell } from './Layout'
const Statements = lazy(() => import('@/features/statements/Statements'))
const Beneficiaries = lazy(() => import('@/features/beneficiaries/Beneficiaries'))
const Login = lazy(() => import('@/features/authentication/Login').then((m) => ({ default: m.Login })))
const Register = lazy(() =>
  import('@/features/authentication/Register').then((m) => ({ default: m.Register })),
)
const Recover = lazy(() => import('@/features/authentication/Recover').then((m) => ({ default: m.Recover })))
const Home = lazy(() => import('@/features/dashboard/Home').then((m) => ({ default: m.Home })))
const TransfersList = lazy(() =>
  import('@/features/transfers/TransfersList').then((m) => ({ default: m.TransfersList })),
)
const Receipt = lazy(() => import('@/features/transfers/Receipt').then((m) => ({ default: m.Receipt })))
const NewTransfer = lazy(() =>
  import('@/features/transfers/NewTransfer').then((m) => ({ default: m.NewTransfer })),
)
const TicketsList = lazy(() =>
  import('@/features/support/TicketsList').then((m) => ({ default: m.TicketsList })),
)
const NewTicket = lazy(() => import('@/features/support/NewTicket').then((m) => ({ default: m.NewTicket })))
const ReviewQueue = lazy(() =>
  import('@/features/reviews/ReviewQueue').then((m) => ({ default: m.ReviewQueue })),
)
const CaseReview = lazy(() =>
  import('@/features/reviews/CaseReview').then((m) => ({ default: m.CaseReview })),
)
const Admin = lazy(() => import('@/features/administration/Admin').then((m) => ({ default: m.Admin })))
const Profile = lazy(() => import('@/features/profile/Profile').then((m) => ({ default: m.Profile })))
const Notifications = lazy(() => import('@/features/notifications/Notifications'))
const TicketDetail = lazy(() => import('@/features/support/TicketDetail'))
const Reconciliation = lazy(() => import('@/features/administration/Reconciliation'))
const Calls = lazy(() => import('@/features/calls/Calls').then((m) => ({ default: m.Calls })))
import { Loading, RetryPage } from '@/shared/components/Feedback'

export function createRouter() {
  return createBrowserRouter(
    createRoutesFromElements(
      <Route errorElement={<RetryPage />}>
        <Route path="/recover" element={<Recover />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<Shell />}>
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/activity" element={<Navigate to="/notifications" replace />} />
          <Route element={<Gate permissions={['ledger.reconcile']} />}>
            <Route path="/reconciliation/:id" element={<Reconciliation />} />
          </Route>
          <Route path="/profile" element={<Profile />} />
          <Route element={<Gate permissions={['calls.start', 'calls.answer']} />}>
            <Route path="/calls" element={<Calls />} />
          </Route>
          <Route element={<Gate permissions={['accounts.view']} />}>
            <Route path="/" element={<Home />} />
            <Route path="/statements" element={<Statements />} />
            <Route path="/accounts/:accountId/statement" element={<Statements />} />
            <Route element={<Gate permissions={['beneficiaries.manage']} />}>
              <Route path="/beneficiaries" element={<Beneficiaries />} />
            </Route>

            <Route element={<Gate permissions={['transfers.view_own']} />}>
              <Route path="/transfers" element={<TransfersList />} />
              <Route path="/transfers/:id" element={<Receipt />} />
            </Route>
            <Route element={<Gate permissions={['transfers.create']} />}>
              <Route path="/transfers/new" element={<NewTransfer />} />
            </Route>
            <Route element={<Gate permissions={['tickets.manage']} />}>
              <Route path="/support" element={<TicketsList />} />
              <Route path="/support/:id" element={<TicketDetail />} />
              <Route path="/support/new" element={<NewTicket />} />
            </Route>
          </Route>
          <Route element={<Gate permissions={['settings.update']} />}>
            <Route path="/admin" element={<Navigate to="/admin/settings" replace />} />
            <Route path="/admin/:section" element={<Admin />} />
          </Route>
          <Route element={<Gate permissions={['cases.view']} />}>
            <Route path="/review" element={<ReviewQueue />} />
            <Route path="/review/:id" element={<CaseReview />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>,
    ),
    { future: { v7_relativeSplatPath: true } },
  )
}
export function Router({ router }: { router: ReturnType<typeof createRouter> }) {
  return (
    <Suspense fallback={<Loading />}>
      <RouterProvider router={router} future={{ v7_startTransition: true }} />
    </Suspense>
  )
}
