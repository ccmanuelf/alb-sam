import type { Component } from 'vue'
import type { Role, Session } from '@/lib/api'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h } from 'vue'
import App from '@/App.vue'
import { i18n } from '@/i18n'
import { setSession } from '@/lib/session'
import FrontDoor from '@/screens/FrontDoor.vue'
import SequenceList from '@/screens/SequenceList.vue'
import TeamPanel from '@/screens/TeamPanel.vue'
import { SIGNED_OUT, SOLO, sessionAs } from './sessionFixture'

// Team mode and roles on the page (SPEC AC7), mounted with Vue in jsdom, as in the Sequence builder's
// frontend/tests/unit/team.test.ts (main 621b14c), on ALB-SAM's screens. Only fetch is replaced, by a stand-in that
// answers by method and path and records each request; the backend's own guard and its role matrix are in
// backend/tests/test_team.py. The page hides what a role may not use; the backend is the guard.

const settle = () => new Promise(resolve => setTimeout(resolve, 30))
const clean = (element: Element | null) => element?.textContent?.replace(/\s+/g, ' ').trim()

type Answer = unknown | ((init?: RequestInit) => Response | unknown)
// What every stand-in answers unless a test says otherwise.
const DEFAULTS: Record<string, unknown> = { 'GET /api/health': { status: 'ok' } }

function backend(answers: Record<string, Answer>) {
  return vi.fn(async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${path}`
    const answer = key in answers ? answers[key] : DEFAULTS[key]
    if (answer === undefined)
      return new Response(JSON.stringify({ detail: `no answer for ${key}` }), { status: 404 })
    const given = typeof answer === 'function' ? (answer as (init?: RequestInit) => unknown)(init) : answer
    return given instanceof Response ? given : new Response(JSON.stringify(given), { status: 200 })
  })
}
const sent = (fetched: ReturnType<typeof backend>, key: string) => fetched.mock.calls
  .filter(([path, init]) => `${init?.method ?? 'GET'} ${path}` === key)
  .map(([, init]) => JSON.parse(String(init?.body ?? 'null')))

let unmount: (() => void) | undefined
afterEach(() => {
  unmount?.()
  unmount = undefined
  vi.unstubAllGlobals()
  setSession(null)
  i18n.global.locale.value = 'en'
  window.location.hash = ''
  document.body.innerHTML = ''
})

async function mount(component: Component, fetched: ReturnType<typeof backend>, props: Record<string, unknown> = {}) {
  vi.stubGlobal('fetch', fetched)
  const host = document.createElement('div')
  document.body.append(host)
  const app = createApp({ render: () => h(component, props) }).use(i18n)
  app.mount(host)
  unmount = () => app.unmount()
  await settle()
  return host
}

function type(host: HTMLElement, label: string, value: string) {
  const id = [...host.querySelectorAll('label')].find(item => item.textContent?.trim() === label)?.getAttribute('for')
  const input = (id ? host.querySelector(`#${CSS.escape(id)}`) : null) as HTMLInputElement | null
  expect(input, label).not.toBeNull()
  input!.value = value
  input!.dispatchEvent(new Event('input'))
  return input!
}

describe('the sign-in screen of team mode', () => {
  it('is all the app shows until an account signs in, and the backend\'s refusal is shown as said', async () => {
    let signedIn: Session = SIGNED_OUT
    const fetched = backend({
      'GET /api/session': () => signedIn,
      'POST /api/session': (init?: RequestInit) => {
        const body = JSON.parse(String(init?.body))
        if (body.password !== 'reader-pass-phrase-1')
          return new Response(JSON.stringify({ detail: 'the account name or the password is wrong' }), { status: 401 })
        signedIn = sessionAs('reader', 'team', 'line-lead')
        return signedIn
      },
      'DELETE /api/session': () => (signedIn = SIGNED_OUT),
      'GET /api/sequences': [],
    })
    const host = await mount(App, fetched)
    expect(host.querySelector('[data-testid="sign-in"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="front-door"]')).toBeNull()
    expect(clean(host.querySelector('[data-testid="session"]'))).toBe('Team mode')
    expect(host.querySelector('[data-testid="sign-out"]')).toBeNull()

    type(host, 'Account name', ' line-lead ')
    const password = type(host, 'Password', 'wrong-pass-phrase-1')
    expect(password.type).toBe('password')
    expect(password.autocomplete).toBe('current-password')
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="sign-in-submit"]')!.click()
    await settle()
    expect(clean(host.querySelector('[data-testid="sign-in-errors"]'))).toBe('the account name or the password is wrong')
    expect(password.value).toBe('')
    expect(host.querySelector('[data-testid="front-door"]')).toBeNull()

    type(host, 'Password', 'reader-pass-phrase-1')
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="sign-in-submit"]')!.click()
    await settle()
    expect(sent(fetched, 'POST /api/session')).toEqual([{ name: 'line-lead', password: 'wrong-pass-phrase-1' }, { name: 'line-lead', password: 'reader-pass-phrase-1' }])
    expect(host.querySelector('[data-testid="sign-in"]')).toBeNull()
    expect(host.querySelector('[data-testid="front-door"]')).not.toBeNull()
    expect(clean(host.querySelector('[data-testid="session"]'))).toBe('Team mode · line-lead · Reader')

    host.querySelector<HTMLButtonElement>('[data-testid="sign-out"]')!.click()
    await settle()
    expect(sent(fetched, 'DELETE /api/session')).toHaveLength(1)
    expect(host.querySelector('[data-testid="sign-in"]')).not.toBeNull()
  })

  it('is worded in Spanish too, with usted', async () => {
    i18n.global.locale.value = 'es'
    const host = await mount(App, backend({ 'GET /api/session': SIGNED_OUT }))
    expect(clean(host.querySelector('[data-testid="sign-in"] p'))).toBe('Esta instalación está en modo de equipo: inicie sesión con su cuenta.')
  })

  it('comes back when the backend refuses a call for want of a sign-in, a session that expired say', async () => {
    let calls = 0
    const fetched = backend({
      'GET /api/session': () => (calls++ === 0 ? sessionAs('reader') : SIGNED_OUT),
      'GET /api/sequences': new Response(JSON.stringify({ detail: 'sign in first: this install is in team mode' }), { status: 401 }),
    })
    const host = await mount(App, fetched)
    await settle()
    expect(calls).toBe(2)
    expect(host.querySelector('[data-testid="sign-in"]')).not.toBeNull()
  })

  it('never shows in solo mode, whose one user is Admin', async () => {
    const host = await mount(App, backend({ 'GET /api/session': SOLO, 'GET /api/sequences': [] }))
    expect(host.querySelector('[data-testid="sign-in"]')).toBeNull()
    expect(host.querySelector('input[type="password"]')).toBeNull()
    expect(clean(host.querySelector('[data-testid="session"]'))).toBe('Solo mode · Admin')
    expect(host.querySelector('[data-testid="sign-out"]')).toBeNull()
  })
})

// One loaded sequence, released, with one step: enough for the engineer screens' controls.
const row = { key: 'tee', product_name: 'Tee', version: 1, status: 'released', steps: 1, loaded_at: '2027-01-05T10:00:00Z' }
const file = {
  sequence: { key: 'tee', product_name: 'Tee', version: 1, based_on_version: null, status: 'released' },
  phases: [],
  operations: [{ op_id: 'S10', step: 10, operation: 'Trim threads', kind: 'manual', basic_time_min: 0.2 }],
}

describe('each role sees only the controls it may use', () => {
  const shown = (host: HTMLElement, ids: string[]) => ids.filter(id => host.querySelector(`[data-testid="${id}"]`) !== null)

  it.each([
    ['reader', ['reader-note']],
    ['creator', ['load', 'takt']],
    ['poweruser', ['load', 'takt']],
    ['admin', ['load', 'takt', 'team-panel']],
  ] as [Role, string[]][])('on the engineer screens, as a %s', async (role, expected) => {
    setSession(sessionAs(role))
    const host = await mount(SequenceList, backend({ 'GET /api/sequences': [row], 'GET /api/sequences/tee/1': file, 'GET /api/accounts': [] }))
    host.querySelector<HTMLButtonElement>('button[aria-label^="Open Tee"]')!.click()
    await settle()
    // Every role opens a loaded sequence and reads its steps.
    expect(host.querySelector('[data-testid="step-table"]')).not.toBeNull()
    const load = host.querySelector('#load-heading') ? ['load'] : []
    expect([...load, ...shown(host, ['takt', 'reader-note', 'team-panel'])]).toEqual(expected)
  })

  it.each([['reader', false], ['creator', true]] as [Role, boolean][])('the samples on the front door, as a %s', async (role, offered) => {
    setSession(sessionAs(role))
    const host = await mount(FrontDoor, backend({ 'GET /api/sequences': [] }))
    expect(host.querySelector('[data-testid="none-released"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="load-samples"]') !== null).toBe(offered)
  })
})

describe('the Admin\'s team screen', () => {
  const accounts = [
    { id: 1, name: 'boss', role: 'admin', disabled: false, created_at: 'x', changed_at: 'x' },
    { id: 2, name: 'worker', role: 'reader', disabled: false, created_at: 'x', changed_at: 'x' },
  ]

  it('turns team mode on only after the Admin names their own account and password, typed twice, and asks once', async () => {
    setSession(SOLO)
    const fetched = backend({ 'PUT /api/team': sessionAs('admin', 'team', 'boss'), 'GET /api/accounts': accounts.slice(0, 1) })
    const host = await mount(TeamPanel, fetched)
    // Solo mode shows no password box until the Admin chooses to set team mode up.
    expect(host.querySelector('input[type="password"]')).toBeNull()
    host.querySelector<HTMLButtonElement>('[data-testid="team-setup"]')!.click()
    await settle()
    const on = host.querySelector<HTMLButtonElement>('[data-testid="team-on"]')!
    expect(on.disabled).toBe(true)
    type(host, 'Your account name', 'boss')
    type(host, 'Your password', 'boss-pass-phrase-1')
    type(host, 'Repeat the password', 'boss-pass-2')
    await settle()
    expect(clean(host.querySelector('[data-testid="team-mismatch"]'))).toBe('The two passwords differ.')
    expect(on.disabled).toBe(true)
    type(host, 'Repeat the password', 'boss-pass-phrase-1')
    await settle()
    on.click()
    await settle()
    expect(clean(host.querySelector('#team-on-question'))).toBe('Turn team mode on? From then on everyone signs in, and you sign in as boss, an Admin.')
    expect(sent(fetched, 'PUT /api/team')).toEqual([])
    host.querySelector<HTMLButtonElement>('[data-testid="team-on-yes"]')!.click()
    await settle()
    expect(sent(fetched, 'PUT /api/team')).toEqual([{ on: true, name: 'boss', password: 'boss-pass-phrase-1' }])
    expect([...host.querySelectorAll('[data-account]')].map(item => item.getAttribute('data-account'))).toEqual(['boss'])
  })

  it('creates an account, changes a role, resets a password, disables an account and turns team mode off', async () => {
    setSession(sessionAs('admin', 'team', 'boss'))
    const fetched = backend({
      'GET /api/accounts': accounts,
      'POST /api/accounts': { id: 3, name: 'planner', role: 'creator', disabled: false, created_at: 'x', changed_at: 'x' },
      'PUT /api/accounts/2': (init?: RequestInit) => ({ ...accounts[1], ...JSON.parse(String(init?.body)) }),
      'PUT /api/accounts/2/password': accounts[1],
      'PUT /api/team': SOLO,
    })
    const host = await mount(TeamPanel, fetched)
    expect([...host.querySelectorAll('[data-account]')].map(item => item.getAttribute('data-account'))).toEqual(['boss', 'worker'])

    type(host, 'Account name', 'planner')
    host.querySelector<HTMLSelectElement>('[data-testid="account-new"] select')!.value = 'creator'
    host.querySelector<HTMLSelectElement>('[data-testid="account-new"] select')!.dispatchEvent(new Event('change'))
    type(host, 'Password', 'planner-pass-phrase-1')
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="account-create"]')!.click()
    await settle()
    expect(sent(fetched, 'POST /api/accounts')).toEqual([{ name: 'planner', role: 'creator', password: 'planner-pass-phrase-1' }])
    expect(clean(host.querySelector('[data-testid="team-message"]'))).toBe('Account planner created, as Creator.')

    const role = host.querySelector<HTMLSelectElement>('select[aria-label="Role of worker"]')!
    role.value = 'creator'
    role.dispatchEvent(new Event('change'))
    await settle()
    expect(sent(fetched, 'PUT /api/accounts/2')).toEqual([{ role: 'creator' }])

    const fresh = host.querySelector<HTMLInputElement>('input[aria-label="New password for worker"]')!
    fresh.value = 'worker-pass-2'
    fresh.dispatchEvent(new Event('input'))
    await settle()
    host.querySelector<HTMLButtonElement>('button[aria-label="Reset the password of worker"]')!.click()
    await settle()
    expect(sent(fetched, 'PUT /api/accounts/2/password')).toEqual([{ password: 'worker-pass-2' }])
    expect(clean(host.querySelector('[data-testid="team-message"]'))).toBe('The password of worker is reset, and its sessions ended.')

    host.querySelector<HTMLButtonElement>('button[aria-label="Disable worker"]')!.click()
    await settle()
    expect(sent(fetched, 'PUT /api/accounts/2').at(-1)).toEqual({ disabled: true })
    expect(clean(host.querySelector('[data-account="worker"] td:nth-child(3) span'))).toBe('Disabled')

    host.querySelector<HTMLButtonElement>('[data-testid="team-off"]')!.click()
    await settle()
    expect(sent(fetched, 'PUT /api/team')).toEqual([])
    host.querySelector<HTMLButtonElement>('[data-testid="team-off-yes"]')!.click()
    await settle()
    expect(sent(fetched, 'PUT /api/team')).toEqual([{ on: false }])
    expect(host.querySelector('[data-testid="team-setup"]')).not.toBeNull()
  })

  it('offers no way to turn team mode on in the public demo, which stays in solo mode', async () => {
    setSession(sessionAs('admin', 'solo', null, true))
    const host = await mount(TeamPanel, backend({}))
    expect(clean(host.querySelector('[data-testid="team-demo"]'))).toBe('The public demo stays in solo mode.')
    expect(host.querySelector('[data-testid="team-on"]')).toBeNull()
    expect(host.querySelector('[data-testid="team-setup"]')).toBeNull()
  })

  it('shows the backend\'s refusal as said', async () => {
    setSession(sessionAs('admin', 'team', 'boss'))
    const host = await mount(TeamPanel, backend({
      'GET /api/accounts': accounts,
      'PUT /api/accounts/1': new Response(JSON.stringify({ detail: 'boss is the last enabled Admin: make another Admin first' }), { status: 409 }),
    }))
    host.querySelector<HTMLButtonElement>('button[aria-label="Disable boss"]')!.click()
    await settle()
    expect(clean(host.querySelector('[data-testid="team-errors"]'))).toBe('boss is the last enabled Admin: make another Admin first')
  })
})
