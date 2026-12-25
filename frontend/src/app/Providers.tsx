import { QueryClientProvider } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { AuthProvider } from './AuthProvider'
import { createClient } from '@/shared/api/queries'
import { Boundary, Offline } from '@/shared/components/Feedback'

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(createClient)
  return (
    <Boundary>
      <QueryClientProvider client={client}>
        <AuthProvider>
          <Offline />
          {children}
        </AuthProvider>
      </QueryClientProvider>
    </Boundary>
  )
}
