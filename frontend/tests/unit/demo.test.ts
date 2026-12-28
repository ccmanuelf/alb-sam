import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h } from 'vue'
import App from '@/App.vue'
import { i18n } from '@/i18n'
import { api, FRESH_HEADER } from '@/lib/api'
import { setSession } from '@/lib/session'
import { sessionAs, SOLO } from './sessionFixture'

// The public demo on the page (SPEC D1; backend/app/demo.py), mounted with Vue in jsdom. Only fetch is replaced, by a
// stand-in that answers by method and path; the backend's private copy per visitor is tested over HTTP in
// backend/tests/test_demo.py. The lines show at the top of every screen only while the session says demo, in the
// page's language; a fresh copy in place of a discarded one is said, and the screens open again on it.

const settle = () => new Promise(resolve => setTimeout(resolve, 30))
const text = (host: HTMLElement, id: string) => host.querySelector(`[data-testid="${id}"]`)?.textContent?.replace(/\s+/g, ' ').trim() ?? null
const DEMO = sessionAs('admin', 'solo', null, true)

function backend(session: unknown, sequences: () => Response) {
  return vi.fn(async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${path}`
    if (key === 'GET /api/health')
      return new Response(JSON.stringify({ status: 'ok' }))
    if (key === 'GET /api/session')
      return new Response(JSON.stringify(session))
    if (key === 'GET /api/sequences')
      return sequences()
    return new Response(JSON.stringify({ detail: `no answer for ${key}` }), { status: 404 })
  })
}
const plain = () => new Response(JSON.stringify([]))

let unmount: (() => void) | undefined
afterEach(() => {
  unmount?.()
  unmount = undefined
  vi.unstubAllGlobals()
  setSession(null)
  i18n.global.locale.value = 'en'
  document.body.innerHTML = ''
})

async function mount(fetched: ReturnType<typeof backend>) {
  vi.stubGlobal('fetch', fetched)
  const host = document.createElement('div')
  document.body.append(host)
  const app = createApp({ render: () => h(App) }).use(i18n)
  app.mount(host)
  unmount = () => app.unmount()
  await settle()
  return host
}

describe('the public demo', () => {
  it('says on every screen that nothing is kept, and where what a visitor loads goes', async () => {
    const host = await mount(backend(DEMO, plain))
    expect(text(host, 'demo-line')).toBe('Public demo: nothing is kept. Run and export as many times as you like.')
    expect(text(host, 'demo-sent')).toBe('What you load or type goes to this demo\'s server; other visitors don\'t see it.')
    expect(text(host, 'demo-fresh')).toBeNull()
    // Above the screens, so the engineer screens and the guide show it too.
    host.querySelector<HTMLButtonElement>('[data-testid="guide-open"]')!.click()
    await settle()
    expect(host.querySelector('[data-testid="user-guide"]')).not.toBeNull()
    expect(text(host, 'demo-line')).toBe('Public demo: nothing is kept. Run and export as many times as you like.')
  })

  it('is worded in Spanish too, with usted', async () => {
    i18n.global.locale.value = 'es'
    const host = await mount(backend(DEMO, plain))
    expect(text(host, 'demo-line')).toBe('Demostración pública: no se guarda nada. Calcule y exporte cuantas veces quiera.')
    expect(text(host, 'demo-sent')).toBe('Lo que cargue o escriba se envía al servidor de esta demostración; otros visitantes no lo ven.')
  })

  it('shows no demo line on an install', async () => {
    const host = await mount(backend(SOLO, plain))
    expect(host.querySelector('[data-testid="front-door"]')).not.toBeNull()
    expect(text(host, 'demo-line')).toBeNull()
  })

  it('says plainly when the visitor\'s copy was discarded and started fresh, and reads the fresh copy', async () => {
    let calls = 0
    const fetched = backend(DEMO, () => {
      calls++
      return new Response(JSON.stringify([]), calls === 1 ? { headers: { [FRESH_HEADER]: '1' } } : {})
    })
    const host = await mount(fetched)
    await settle()
    expect(text(host, 'demo-fresh')).toBe('Your earlier copy of the demo was discarded, so this is a fresh one with the two sample sequences. A copy is discarded after 30 minutes without use, and when the demo restarts.')
    // The front door opened again on the fresh copy, and read its sequences again; told once, it stays.
    expect(calls).toBe(2)
    expect(host.querySelector('[data-testid="front-door"]')).not.toBeNull()
    i18n.global.locale.value = 'es'
    await settle()
    expect(text(host, 'demo-fresh')).toBe('Su copia anterior de la demostración se descartó, así que esta es una nueva con las dos secuencias de muestra. Una copia se descarta tras 30 minutos sin uso, y cuando la demostración se reinicia.')
  })

  it('says in the page\'s own words when the demo is full, even before the session is read, and stops once it answers', async () => {
    let full = true
    const busy = () => new Response(JSON.stringify({ detail: 'The public demo is full right now; try again in a few minutes.', demo_full: true }), { status: 503 })
    const fetched = vi.fn(async (path: string) => {
      if (path === '/api/health')
        return new Response(JSON.stringify({ status: 'ok' }))
      if (full)
        return busy()
      return new Response(JSON.stringify(path === '/api/session' ? DEMO : []))
    })
    i18n.global.locale.value = 'es'
    const host = await mount(fetched)
    expect(text(host, 'demo-full')).toBe('La demostración pública está llena en este momento; intente de nuevo en unos minutos.')
    expect(text(host, 'demo-line')).toBeNull()
    i18n.global.locale.value = 'en'
    await settle()
    expect(text(host, 'demo-full')).toBe('The public demo is full right now; try again in a few minutes.')
    // Once the demo answers again, the line goes.
    full = false
    await api.sequences()
    await settle()
    expect(text(host, 'demo-full')).toBeNull()
  })
})
