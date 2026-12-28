import type { ChildProcess } from 'node:child_process'
import type { AddressInfo } from 'node:net'
import type { Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// Team mode and roles through the real wiring (SPEC S7, D5, AC7), as in the Sequence builder's
// frontend/tests/e2e/team.spec.ts (main 621b14c): the Admin turns team mode on, creates a Reader, a Creator and a
// PowerUser, and each signs in and sees only their controls, in English on a desktop and in Spanish at 390 px. Team
// mode changes the whole install, so these tests run on a backend of their own, with its own empty database, started
// the way the README starts it (`npm run backend`); every other browser test runs in solo mode on the shared one. The
// web server for the other tests has already built frontend/dist, which this backend serves.
const script = fileURLToPath(new URL('../../scripts/backend.js', import.meta.url))
const ADMIN = { name: 'boss', password: 'boss-pass-phrase-1' }
const READER = { name: 'line-reader', password: 'reader-pass-phrase-1' }
const CREATOR = { name: 'line-creator', password: 'creator-pass-phrase-1' }
const POWERUSER = { name: 'line-planner', password: 'planner-pass-phrase-1' }
const SAMPLE = 'Basic t-shirt (sample)'

let started: ChildProcess | undefined
let folder = ''
let base = ''

async function freePort() {
  const server = createServer()
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve))
  const { port } = server.address() as AddressInfo
  await new Promise(resolve => server.close(resolve))
  return port
}

async function answers(url: string) {
  try {
    return (await fetch(`${url}/api/health`)).ok
  }
  catch {
    return false
  }
}

test.describe.configure({ mode: 'serial' })

test.beforeAll(async () => {
  folder = mkdtempSync(join(tmpdir(), 'alb-sam-team-'))
  const port = await freePort()
  base = `http://127.0.0.1:${port}`
  // Its own process group, so the end of the run stops uvicorn too.
  started = spawn(process.execPath, [script], {
    env: { ...process.env, BACKEND_PORT: String(port), ALB_SAM_DB: join(folder, 'team.db') },
    detached: true,
    stdio: 'ignore',
  })
  await expect.poll(() => answers(base), { timeout: 20_000 }).toBe(true)
})

test.afterAll(() => {
  try {
    if (started?.pid)
      process.kill(-started.pid, 'SIGTERM')
  }
  catch {
    // The group has already gone: nothing is left to stop.
  }
  started = undefined
  rmSync(folder, { recursive: true, force: true })
})

const WORDS = {
  en: { name: 'Account name', password: 'Password', submit: 'Sign in', open: `Open ${SAMPLE}, version 1` },
  es: { name: 'Nombre de la cuenta', password: 'Contraseña', submit: 'Iniciar sesión', open: `Abrir ${SAMPLE}, versión 1` },
}

async function signIn(page: Page, account: { name: string, password: string }, lang: 'en' | 'es') {
  const form = page.getByTestId('sign-in')
  await expect(form).toBeVisible()
  await form.getByLabel(WORDS[lang].name, { exact: true }).fill(account.name)
  await form.getByLabel(WORDS[lang].password, { exact: true }).fill(account.password)
  await form.getByRole('button', { name: WORDS[lang].submit, exact: true }).click()
  await expect(page.getByTestId('sign-in')).toHaveCount(0)
  await expect(page.getByTestId('front-door')).toBeVisible()
}

async function signOut(page: Page) {
  await page.getByTestId('sign-out').click()
  await expect(page.getByTestId('sign-in')).toBeVisible()
}

// The engineer screens, with the sample opened: its steps show for every role.
async function openSample(page: Page, lang: 'en' | 'es') {
  await page.getByTestId('to-engineer').click()
  await expect(page.getByTestId('sequence-table')).toBeVisible()
  await page.getByRole('button', { name: WORDS[lang].open, exact: true }).click()
  await expect(page.getByTestId('step-table')).toBeVisible()
}

const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)

test('in English: the Admin turns team mode on and creates three accounts, who each see only their controls', async ({ page }) => {
  await page.goto(`${base}/`)
  await expect(page.getByTestId('session')).toHaveText('Solo mode · Admin')
  await page.getByTestId('load-samples').click()
  await expect(page.getByTestId('front-pick')).toBeVisible()
  await page.getByTestId('to-engineer').click()

  const team = page.getByTestId('team-panel')
  await expect(team.locator('input[type="password"]')).toHaveCount(0)
  await team.getByRole('button', { name: 'Set up team mode', exact: true }).click()
  await team.getByLabel('Your account name', { exact: true }).fill(ADMIN.name)
  await team.getByLabel('Your password', { exact: true }).fill(ADMIN.password)
  await team.getByLabel('Repeat the password', { exact: true }).fill(ADMIN.password)
  await team.getByRole('button', { name: 'Turn team mode on', exact: true }).click()
  await expect(team.getByTestId('team-on-confirm')).toContainText('you sign in as boss, an Admin')
  await team.getByRole('button', { name: 'Yes, turn it on', exact: true }).click()
  await expect(page.getByTestId('session')).toHaveText('Team mode · boss · Admin')

  for (const [account, role] of [[READER, 'Reader'], [CREATOR, 'Creator'], [POWERUSER, 'PowerUser']] as const) {
    await team.getByLabel('Account name', { exact: true }).fill(account.name)
    await team.getByLabel('Role', { exact: true }).selectOption({ label: role })
    await team.getByLabel('Password', { exact: true }).fill(account.password)
    await team.getByRole('button', { name: 'Create the account', exact: true }).click()
    await expect(team.getByTestId('team-message')).toHaveText(`Account ${account.name} created, as ${role}.`)
  }
  await expect(team.locator('[data-account]')).toHaveCount(4)
  await signOut(page)

  // The Reader opens and reviews: the front door and the loaded sequences, no loading, no scenario, no accounts.
  await signIn(page, READER, 'en')
  await expect(page.getByTestId('session')).toHaveText('Team mode · line-reader · Reader')
  await openSample(page, 'en')
  await expect(page.getByRole('heading', { name: 'Load a sequence', exact: true })).toHaveCount(0)
  await expect(page.getByTestId('takt')).toHaveCount(0)
  await expect(page.getByTestId('reader-note')).toBeVisible()
  await expect(page.getByTestId('team-panel')).toHaveCount(0)
  // The page hides it; the backend refuses it anyway.
  expect((await page.request.post(`${base}/api/takt`, { data: {} })).status()).toBe(403)
  expect((await page.request.get(`${base}/api/rate-card`)).status()).toBe(403)
  await signOut(page)

  // The Creator also loads, sets the scenario and balances, and never sees rates.
  await signIn(page, CREATOR, 'en')
  await openSample(page, 'en')
  await expect(page.getByRole('heading', { name: 'Load a sequence', exact: true })).toBeVisible()
  await expect(page.getByTestId('takt')).toBeVisible()
  await expect(page.getByTestId('reader-note')).toHaveCount(0)
  await expect(page.getByTestId('team-panel')).toHaveCount(0)
  expect((await page.request.get(`${base}/api/rate-card`)).status()).toBe(403)
  await signOut(page)

  // The PowerUser also reads the rate card; the accounts stay the Admin's.
  await signIn(page, POWERUSER, 'en')
  expect((await page.request.get(`${base}/api/rate-card`)).status()).toBe(200)
  expect((await page.request.get(`${base}/api/accounts`)).status()).toBe(403)
  await openSample(page, 'en')
  await expect(page.getByTestId('takt')).toBeVisible()
  await expect(page.getByTestId('team-panel')).toHaveCount(0)
  await signOut(page)
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('in Spanish: each account signs in and sees only its controls, and no screen scrolls sideways', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto(`${base}/`)
    await expect(page.getByTestId('session')).toHaveText('Modo de equipo')
    expect(await sideways(page)).toBeLessThanOrEqual(0)

    await signIn(page, READER, 'es')
    await expect(page.getByTestId('session')).toHaveText('Modo de equipo · line-reader · Lector')
    expect(await sideways(page)).toBeLessThanOrEqual(0)
    await openSample(page, 'es')
    await expect(page.getByRole('heading', { name: 'Cargar una secuencia', exact: true })).toHaveCount(0)
    await expect(page.getByTestId('reader-note')).toBeVisible()
    expect(await sideways(page)).toBeLessThanOrEqual(0)
    await signOut(page)

    await signIn(page, CREATOR, 'es')
    await openSample(page, 'es')
    await expect(page.getByRole('heading', { name: 'Takt y línea objetivo', exact: true })).toBeVisible()
    expect(await sideways(page)).toBeLessThanOrEqual(0)
    await signOut(page)

    await signIn(page, ADMIN, 'es')
    await page.getByTestId('to-engineer').click()
    const team = page.getByTestId('team-panel')
    await expect(team.getByRole('heading', { name: 'Modo de equipo y cuentas', exact: true })).toBeVisible()
    await expect(team.locator('[data-account]')).toHaveCount(4)
    expect(await sideways(page)).toBeLessThanOrEqual(0)
  })
})
