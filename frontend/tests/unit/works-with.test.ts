import type { App } from 'vue'
import type { Balance, FrontDoorAnswer } from '@/lib/api'
import type { CoreGroup } from '@/lib/coreApps'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import WorksWith from '@/components/shared/WorksWith.vue'
import { i18n } from '@/i18n'
import { CORE_APPS } from '@/lib/coreApps'
import en from '@/locales/en.json'
import es from '@/locales/es.json'
import { setSession } from '@/lib/session'
import CalculatorPanel from '@/screens/CalculatorPanel.vue'
import SequenceList from '@/screens/SequenceList.vue'
import { SOLO } from './sessionFixture'
import yes from './fixtures/front-door-yes.json'

// "Works with" (the owner's rule of 2027-01-01, SPEC): each core app suggests the others, with what each adds and the
// file to bring or take. The released apps link to their public repositories; the planned ones have no link. The
// front door's whole list is checked in tests/unit/front-door.test.ts, and on the real page in
// tests/e2e/front-door.spec.ts.

const RELEASED: Record<string, string> = {
  sequenceBuilder: 'https://github.com/ccmanuelf/sequence-builder',
  cuttingRoom: 'https://github.com/ccmanuelf/cutting-room-calculator',
  panelHarness: 'https://github.com/ccmanuelf/panel-harness-calculator',
}
const PLANNED = ['vsmBuilder', 'layoutBuilder', 'lineSimulator']

let app: App | null = null

afterEach(() => {
  app?.unmount()
  app = null
  document.body.innerHTML = ''
  i18n.global.locale.value = 'en'
})

function render(locale: 'en' | 'es', groups?: CoreGroup[]) {
  i18n.global.locale.value = locale
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(WorksWith, groups ? { groups } : {}) })
  app.use(i18n).mount(host)
  return host
}

describe('works with the other apps', () => {
  it('lists the chain in order: the Sequence builder before, the three planned apps after, the two calculators optional', () => {
    expect(CORE_APPS.map(app => [app.key, app.group])).toEqual([
      ['sequenceBuilder', 'before'],
      ['vsmBuilder', 'after'],
      ['layoutBuilder', 'after'],
      ['lineSimulator', 'after'],
      ['cuttingRoom', 'optional'],
      ['panelHarness', 'optional'],
    ])
  })

  for (const [locale, messages] of [['en', en], ['es', es]] as const) {
    it(`names each app with what it adds and its file, links each released one and marks each planned one, in ${locale}`, () => {
      const host = render(locale)
      const works = messages.works
      expect(host.querySelector('[data-testid="works-with"] p')?.textContent?.trim()).toBe(works.heading)
      expect(host.querySelector('[data-testid="works-lead"]')?.textContent).toBe(works.lead)
      expect(host.querySelector('[data-testid="works-precedence"]')?.textContent).toBe(works.precedence)
      expect([...host.querySelectorAll('[data-group]')].map(group => [group.getAttribute('data-group'), group.querySelector('p')?.textContent])).toEqual([
        ['before', works.group.before],
        ['after', works.group.after],
        ['optional', works.group.optional],
      ])
      for (const app of CORE_APPS) {
        const item = host.querySelector(`[data-app="${app.key}"]`)!
        const words = works.app[app.key]
        expect(item.querySelector('b')?.textContent).toBe(words.name)
        expect(item.textContent).toContain(`${words.name}: ${words.adds} ${words.file}`)
        const links = [...item.querySelectorAll('a')]
        if (app.key in RELEASED) {
          expect(links.map(a => a.getAttribute('href'))).toEqual([RELEASED[app.key]])
          expect(links[0]!.getAttribute('target')).toBe('_blank')
          expect(links[0]!.getAttribute('rel')).toBe('noopener noreferrer')
          expect(links[0]!.getAttribute('aria-label')).toBe(works.getNamed.replace('{name}', words.name))
          expect(links[0]!.textContent).toBe(works.get.replace('{name}', words.name))
          expect(links[0]!.getAttribute('aria-label')!.startsWith(links[0]!.textContent!)).toBe(true)
          expect(item.querySelector('[data-testid="works-planned"]')).toBeNull()
        }
        else {
          expect(PLANNED).toContain(app.key)
          expect(links).toEqual([])
          expect(item.querySelector('[data-testid="works-planned"]')?.textContent?.trim()).toBe(works.planned)
        }
      }
    })
  }

  it('shows only the group its place needs, without the chain line or a group label', () => {
    const host = render('en', ['before'])
    expect([...host.querySelectorAll('[data-app]')].map(item => item.getAttribute('data-app'))).toEqual(['sequenceBuilder'])
    expect(host.querySelector('[data-testid="works-lead"]')).toBeNull()
    expect(host.querySelector('[data-group] p')).toBeNull()
    const after = render('en', ['after'])
    expect([...after.querySelectorAll('[data-app]')].map(item => item.getAttribute('data-app'))).toEqual(PLANNED)
    expect(after.querySelectorAll('a')).toHaveLength(0)
  })

  it('shows the two calculators under calculator capacity, unless the page gives the whole list itself', () => {
    const balance = (yes as unknown as FrontDoorAnswer).balance
    for (const worksWith of [undefined, false]) {
      const host = document.createElement('div')
      document.body.append(host)
      const panel = createApp({ render: () => h(CalculatorPanel, { balance: balance as Balance, ...(worksWith === undefined ? {} : { worksWith }) }) })
      panel.use(i18n).mount(host)
      const apps = [...host.querySelectorAll('[data-app]')].map(item => item.getAttribute('data-app'))
      expect(apps).toEqual(worksWith === false ? [] : ['cuttingRoom', 'panelHarness'])
      panel.unmount()
    }
  })

  // Beside loading a sequence, the Sequence builder alone, as a plain block: the engineer screens hold more than one
  // partial placement (tests/unit/balance.test.ts), so only the front door's whole list is a landmark.
  it('shows the Sequence builder beside loading a sequence, as a plain block, not a landmark', async () => {
    setSession(SOLO)
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]', { status: 200 })))
    try {
      const host = document.createElement('div')
      document.body.append(host)
      app = createApp(SequenceList)
      app.use(i18n).mount(host)
      for (let i = 0; i < 5; i++) {
        await new Promise(resolve => setTimeout(resolve, 0))
        await nextTick()
      }
      const placements = [...host.querySelectorAll('[data-testid="works-with"]')]
      expect(placements.map(block => [block.tagName, [...block.querySelectorAll('[data-app]')].map(item => item.getAttribute('data-app'))])).toEqual([
        ['DIV', ['sequenceBuilder']],
      ])
      expect(placements[0]!.hasAttribute('aria-labelledby')).toBe(false)
      expect(host.querySelectorAll('aside')).toHaveLength(0)
    }
    finally {
      vi.unstubAllGlobals()
      setSession(null)
    }
  })

  it('makes the whole list one landmark, named by its heading', () => {
    const host = render('en')
    const landmark = host.querySelector('[data-testid="works-with"]')!
    expect(landmark.tagName).toBe('ASIDE')
    expect(document.getElementById(landmark.getAttribute('aria-labelledby')!)?.textContent?.trim()).toBe(en.works.heading)
  })
})
