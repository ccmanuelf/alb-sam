// npm run test:browser-install and npm run test:e2e: Playwright's own command, with PLAYWRIGHT_BROWSERS_PATH=0, so
// the browser it installs and the one the tests run stay inside node_modules, as before, on every platform (setting
// the variable in front of the command, as the scripts did, works in a POSIX shell only, not in Windows' cmd or
// PowerShell). The arguments pass through unchanged.
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'

const cli = createRequire(import.meta.url).resolve('@playwright/test/cli')
const child = spawn(process.execPath, [cli, ...process.argv.slice(2)], {
  env: { ...process.env, PLAYWRIGHT_BROWSERS_PATH: '0' },
  stdio: 'inherit',
})
child.on('error', (error) => {
  console.error(`Could not start Playwright: ${error.message}. Run npm ci first.`)
  process.exit(1)
})

// Ctrl-C in a terminal reaches Playwright too, which then stops its browsers and the backend it started: wait for it
// rather than leave first. A second SIGINT would make it skip that.
process.on('SIGINT', () => {})
// A plain kill reaches only this process, so pass it on.
process.on('SIGTERM', () => child.kill('SIGTERM'))

// Exit the way Playwright did: with its code, or by the same signal, as scripts/backend.js does for the backend.
child.on('exit', (code, signal) => {
  if (!signal)
    process.exit(code)
  process.removeAllListeners(signal)
  process.kill(process.pid, signal)
})
