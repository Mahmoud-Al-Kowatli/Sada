import { defineConfig } from '@playwright/test'
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'
const baseURL = 'http://127.0.0.1:55162'
export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 75000,
  expect: { timeout: 10000 },
  reporter: 'list',
  use: {
    baseURL,
  },
  projects: [
    {
      name: 'chromium',
      use: {
        browserName: 'chromium',
        channel: process.platform === 'win32' ? 'chrome' : undefined,
        launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
      },
    },
    { name: 'firefox', testMatch: /compatibility\.spec\.ts$/, use: { browserName: 'firefox' } },
    { name: 'webkit', testMatch: /compatibility\.spec\.ts$/, use: { browserName: 'webkit' } },
  ],
  webServer: [
    {
      command: python + ' -m scripts.browser_test_server',
      cwd: '../backend',
      url: 'http://127.0.0.1:58062/ready',
      stderr: 'pipe',
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --strictPort --port 55162',
      url: baseURL,
      env: { VITE_API_PROXY: 'http://127.0.0.1:58062' },
    },
  ],
})
