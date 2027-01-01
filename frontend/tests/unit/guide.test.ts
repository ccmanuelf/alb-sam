import type { TaktResult } from '@/lib/api'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp } from 'vue'
import { createI18n } from 'vue-i18n'
import { GUIDE } from '@/lib/guide'
import { asText } from '@/lib/formula'
import { mathSteps } from '@/lib/takt'
import en from '@/locales/en.json'
import es from '@/locales/es.json'
import UserGuide from '@/screens/UserGuide.vue'

// The User Guide (CLAUDE.md › User Guide): both languages hold the same sections, the screen shows every one of them,
// and the formulas the guide writes are the ones the takt screen's math view builds. Its worked examples are run
// through the backend by backend/tests/test_guide.py.

type Guide = typeof en.guide

function shape(guide: Guide) {
  return Object.entries(guide.sections).map(([key, section]) => ({
    key,
    body: Object.keys(section.body),
    formulas: Object.keys('formulas' in section ? section.formulas : {}),
    examples: Object.fromEntries(Object.entries(section.examples).map(([name, example]) => [name, Object.keys(example)])),
  }))
}

const i18n = createI18n({ legacy: false, locale: 'en', messages: { en, es } })

function render(locale: 'en' | 'es') {
  i18n.global.locale.value = locale
  const host = document.createElement('div')
  document.body.append(host)
  const app = createApp(UserGuide)
  app.use(i18n).mount(host)
  return { host, app }
}

afterEach(() => {
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

describe('the user guide', () => {
  it('has the same sections, paragraphs, formulas and examples in English and Spanish', () => {
    expect(shape(es.guide as Guide)).toEqual(shape(en.guide))
    expect(GUIDE.map(section => section.key)).toEqual(['frontDoor', 'load', 'takt', 'stations', 'skill', 'capacity', 'cost', 'bundles', 'models', 'file', 'calculators', 'apps', 'team', 'demo'])
    for (const section of shape(en.guide)) {
      expect(section.body.length).toBeGreaterThan(0)
      for (const fields of Object.values(section.examples))
        expect(fields).toEqual(['given', 'result', 'source'])
    }
  })

  // About 150 words per section (CLAUDE.md › User Guide), counted in English: the title and the body, worked examples
  // and formulas not counted. 160 leaves room for a wording fix without letting a section grow past the feature.
  it('keeps each English section, title and body, at 160 words or fewer', () => {
    for (const [key, section] of Object.entries(en.guide.sections)) {
      const words = [section.title, ...Object.values(section.body)].join(' ').split(/\s+/).filter(Boolean)
      expect(words.length, key).toBeLessThanOrEqual(160)
    }
  })

  it('shows every section, paragraph and example, in each language', () => {
    vi.stubGlobal('scrollTo', () => {})
    for (const [locale, messages] of [['en', en], ['es', es]] as const) {
      const { host, app } = render(locale)
      const sections = [...host.querySelectorAll('[data-testid="guide-section"]')]
      expect(sections.map(section => section.querySelector('h3')?.textContent)).toEqual(
        Object.values(messages.guide.sections).map(section => section.title),
      )
      expect(host.querySelectorAll('[data-testid="guide-example"]')).toHaveLength(
        Object.values(messages.guide.sections).reduce((count, section) => count + Object.keys(section.examples).length, 0),
      )
      const takt = messages.guide.sections.takt
      expect([...host.querySelectorAll('[data-testid="example-result"]')].map(dd => dd.textContent)).toEqual(
        [...Object.values(messages.guide.sections.frontDoor.examples), ...Object.values(messages.guide.sections.load.examples), ...Object.values(takt.examples), ...Object.values(messages.guide.sections.stations.examples), ...Object.values(messages.guide.sections.skill.examples), ...Object.values(messages.guide.sections.capacity.examples), ...Object.values(messages.guide.sections.cost.examples), ...Object.values(messages.guide.sections.bundles.examples), ...Object.values(messages.guide.sections.models.examples), ...Object.values(messages.guide.sections.file.examples), ...Object.values(messages.guide.sections.calculators.examples)].map(example => example.result),
      )
      expect(host.querySelector('#guide-heading')?.textContent).toBe(messages.guide.heading)
      app.unmount()
    }
  })

  it('writes the same formulas, with every group bracketed, as the takt math view builds', () => {
    const result: TaktResult = {
      inputs: { shift_min: 480, breaks_min: 40, downtime_min: 0, demand_pieces: 85, efficiency_pct: 85, bundle_pieces: 12, packout_pieces: null },
      available_min: 440,
      takt_min: 5.18,
      efficiency: 0.85,
      target_cycle_min: 4.4,
      pitch_min: null,
      decimals: { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 },
      exact: { available_min: '440', takt_min: '88/17', efficiency: '17/20', target_cycle_min: '22/5' },
    }
    for (const [locale, messages] of [['en', en], ['es', es]] as const) {
      const t = (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })
      const words = { roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }
      const built = mathSteps(result, t, locale, words).map(step => asText(step.formula.formula))
      expect(Object.values(messages.guide.sections.takt.formulas)).toEqual(built)
    }
  })
})
