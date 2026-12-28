import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import SequenceList from '@/screens/SequenceList.vue'
import { setSession } from '@/lib/session'
import { SOLO } from './sessionFixture'

// The engineer screens and the front door show each control by the session's role (lib/session.ts), as the app reads it
// at its start: solo mode's one user, Admin, here.
beforeEach(() => setSession(SOLO))
afterEach(() => setSession(null))

// The takt scenario belongs to the opened sequence: opening another one starts it fresh, not with the last one's
// inputs. The real SequenceList and TaktScenario are mounted with Vue; only fetch is replaced, answering with two
// opened sequences as the API gives them (only the fields the page reads). The page's round trip to the real API,
// with the format's example files, is checked in tests/e2e/takt.spec.ts.

function opened(key: string, name: string, version: number) {
  return JSON.stringify({
    sequence: { key, product_name: name, version, based_on_version: null, status: 'released' },
    phases: [],
    operations: [{ op_id: 'op-1', step: 1, operation: 'Sew', kind: 'manual', basic_time_min: 1 }],
  })
}

const files: Record<string, string> = {
  '/api/sequences/product-1/3': opened('product-1', 'Product 1', 3),
  '/api/sequences/product-2/1': opened('product-2', 'Product 2', 1),
}
const rows = [
  { key: 'product-1', product_name: 'Product 1', version: 3, status: 'released', steps: 1 },
  { key: 'product-2', product_name: 'Product 2', version: 1, status: 'released', steps: 1 },
]

async function settle() {
  for (let i = 0; i < 5; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

describe('the takt scenario', () => {
  it('starts fresh when another sequence is opened', async () => {
    vi.stubGlobal('fetch', vi.fn(async (path: string) => {
      const body = path === '/api/sequences' ? JSON.stringify(rows) : files[path] ?? '{}'
      return new Response(body, { status: path in files || path === '/api/sequences' ? 200 : 404 })
    }))
    const host = document.createElement('div')
    document.body.append(host)
    createApp(SequenceList).use(i18n).mount(host)
    await settle()

    const open = (name: string) => host.querySelector<HTMLButtonElement>(`button[aria-label^="Open ${name}"]`)!
    const shift = () => host.querySelector<HTMLInputElement>('[data-testid="takt-form"] input')!

    open('Product 1').click()
    await settle()
    shift().value = '480'
    shift().dispatchEvent(new Event('input'))
    await settle()
    expect(shift().value).toBe('480')

    open('Product 2').click()
    await settle()
    expect(host.querySelector('[data-testid="shown-sequence"] h2')!.textContent).toContain('Product 2')
    expect(shift().value).toBe('')
  })
})
