import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'
import { readPorts } from './ports.js'

// Each run starts from an empty database of its own, in a new temporary folder, and never the one ALB_SAM_DB
// names for everyday use. The folder is made once, here in the main process; the test workers inherit its name, and
// tests/e2e/teardown.ts removes it at the end.
process.env.ALB_SAM_E2E_DB ??= join(mkdtempSync(join(tmpdir(), 'alb-sam-e2e-')), 'e2e.db')
// A backend a test starts by itself (backend-script.spec.ts) inherits this.
process.env.ALB_SAM_DB = process.env.ALB_SAM_E2E_DB

const backend = `http://127.0.0.1:${readPorts().backend}`

export default defineConfig({
  testDir: 'tests/e2e',
  reporter: 'list',
  globalTeardown: './tests/e2e/teardown.ts',
  use: {
    baseURL: backend,
    viewport: { width: 1280, height: 800 },
  },
  webServer: {
    // The real backend serving the real build, started the way the README starts it. It needs backend/.venv: see the
    // README. VITE_TEST_HOOKS=1 adds one thing to this build only: the stations chart tells a test where it draws a
    // column and a value (src/components/shared/ChartCanvas.vue), so a test can click a segment on its canvas. Run
    // `npm run build` again before everyday use, to leave it out.
    command: 'npm run build && npm run backend',
    url: `${backend}/api/health`,
    reuseExistingServer: false,
    env: { ALB_SAM_DB: process.env.ALB_SAM_E2E_DB, VITE_TEST_HOOKS: '1' },
    timeout: 120_000,
  },
})
