import { defineConfig } from '@playwright/test'
import base from './playwright.config'
const servers = base.webServer
if (!Array.isArray(servers)) throw new Error('Test servers required')
export default defineConfig({
  ...base,
  testDir: './media-tests',
  projects: base.projects?.slice(0, 1),
  webServer: [
    {
      ...servers[0],
      env: {
        SADA_MEDIA_URL: 'ws://127.0.0.1:57880',
        SADA_MEDIA_KEY: 'sada-local',
        SADA_MEDIA_SECRET: 'dev-only-sada-livekit-check-0123456789',
      },
    },
    servers[1],
  ],
})
