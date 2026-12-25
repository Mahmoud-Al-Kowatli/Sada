import React from 'react'
import ReactDOM from 'react-dom/client'
import './locales'
import { Providers } from './app/Providers'
import { Router, createRouter } from './app/Router'
import './styles/global.css'
const router = createRouter()
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Providers>
      <Router router={router} />
    </Providers>
  </React.StrictMode>,
)
