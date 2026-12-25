import '@testing-library/jest-dom/vitest'
// Node fetch requires its own AbortSignal rather than jsdom's DOM implementation.
import { transferableAbortController } from 'node:util'
Object.defineProperty(globalThis, 'AbortController', {
  configurable: true,
  value: class {
    constructor() {
      return transferableAbortController()
    }
  },
})
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'
afterEach(() => cleanup())
