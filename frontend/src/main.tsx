import React from 'react'
import ReactDOM from 'react-dom/client'
import { Calls } from './pages/Calls'
import { Recover } from './components/SessionControls'
import { Admin } from './pages/Admin'
import { Activity, Profile } from './pages/Profile'
import { Navigate, BrowserRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth'
import { Gate, Shell } from './components/Layout'
import { Login, Register } from './pages/Auth'
import { Home } from './pages/Home'
import { CaseReview, ReviewQueue } from './pages/Review'
import { NewTicket, TicketsList } from './pages/Support'
import { NewTransfer, TransfersList, Receipt } from './pages/Transfers'
import './styles/global.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/recover" element={<Recover />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route element={<Shell />}>
            <Route path="/calls" element={<Calls />} />
            <Route path="/profile" element={<Profile />} />
            <Route element={<Gate roles={['CUSTOMER']} />}>
              <Route path="/activity" element={<Activity />} />
              <Route path="/" element={<Home />} />
              <Route path="/transfers" element={<TransfersList />} />
              <Route path="/transfers/:id" element={<Receipt />} />
              <Route path="/transfers/new" element={<NewTransfer />} />
              <Route path="/support" element={<TicketsList />} />
              <Route path="/support/new" element={<NewTicket />} />
            </Route>
            <Route element={<Gate roles={['SYSTEM_ADMIN']} />}>
              <Route path="/admin" element={<Navigate to="/admin/settings" replace />} />
              <Route path="/admin/:section" element={<Admin />} />
            </Route>
            <Route element={<Gate roles={['REVIEW_EMPLOYEE', 'SYSTEM_ADMIN']} />}>
              <Route path="/review" element={<ReviewQueue />} />
              <Route path="/review/:id" element={<CaseReview />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </React.StrictMode>,
)
