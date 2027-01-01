import type { FrontDoorAnswer } from '@/lib/api'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { api } from '@/lib/api'
import { answerLines, frontProblemText, gapText, released, SHIFT_START, verdict } from '@/lib/frontDoor'
import FrontDoor from '@/screens/FrontDoor.vue'
import no from './fixtures/front-door-no.json'
import yes from './fixtures/front-door-yes.json'
import { setSession } from '@/lib/session'
import { SOLO } from './sessionFixture'

// The engineer screens and the front door show each control by the session's role (lib/session.ts), as the app reads it
// at its start: solo mode's one user, Admin, here.
beforeEach(() => setSession(SOLO))
afterEach(() => setSession(null))

// The front door (SPEC S1, AC8): the page words the backend's answer and sends the question as typed. The two answers
// here are the front door route's own for the basic t-shirt sample (backend/tests/test_front_door.py checks they still
// are): 800 pieces with 12 people, no (18 needed, with parallel operators at two stations); 400 pieces with 10
// people, yes. The real round trip runs in tests/e2e/front-door.spec.ts.

// jsdom has no canvas, so ECharts is replaced, as in tests/unit/bundles.test.ts; the chart's own tests are elsewhere.
vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => ({ setOption: () => {}, dispose: () => {}, resize: () => {}, containPixel: () => false, convertFromPixel: () => [0, 0], getZr: () => ({ on: () => {}, setCursorStyle: () => {} }) }),
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const noAnswer = no as unknown as FrontDoorAnswer
const yesAnswer = yes as unknown as FrontDoorAnswer
const t = (locale: 'en' | 'es') => (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })

async function settle() {
  for (let i = 0; i < 6; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
  i18n.global.locale.value = 'en'
})

describe('the front door wording', () => {
  it('says no with the people short, the forecast that parallel operators bring to the demand, and the line target, in English', () => {
    expect(verdict(noAnswer, t('en'))).toBe('No')
    // 12 present, 20 needed: the headline is what the 12 make by the line target, not the 20-person balance's forecast.
    expect(gapText(noAnswer, t('en'), 'en')).toBe('The 12 people present can make 715.79 pieces a shift by the line target, 84.21 short of 800. People short: 8.')
    expect(gapText(noAnswer, t('es'), 'es')).toBe('Las 12 personas presentes pueden hacer 715,79 piezas por turno según la meta de línea, 84,21 menos que 800. Personas que faltan: 8.')
    expect(answerLines(noAnswer, t('en'), 'en').map(line => [line.key, line.text, line.short])).toEqual([
      ['people', 'People: the proposed balance needs 20; 12 are present, 8 short.', true],
      ['forecast', 'Pieces: the proposed balance\'s forecast is 801.58 a shift, enough for 800; its slowest station, station 17, takes 0.508992 min a piece.', false],
      ['target', 'Line target of the 12 people present: 715.79 a shift (842.10 at 100%), 84.21 short of 800.', true],
    ])
  })

  it('says the pieces short when the forecast falls short, as it would with the parallel-operator rule reversed', () => {
    // The route's answer for 800 with 18 people from the proposal alone (backend/tests/test_exports.py): enough
    // people, so the headline is the proposed balance's forecast.
    const forecast = { bottleneck: 12, bottleneck_cycle_min: '0.764004', per_shift: '628.27', forecast_per_shift: '534.03', short: true, gap_per_shift: '265.97' }
    const short = { ...noAnswer, people_present: 18, people_needed: 18, people_short: 0, forecast, headline: { basis: 'balance' as const, pieces_per_shift: '534.03', short: true, gap_per_shift: '265.97' } }
    expect(gapText(short, t('en'), 'en')).toBe('The proposed balance\'s 18 people make 534.03 pieces a shift by its forecast, 265.97 short of 800. People short: 0.')
    expect(answerLines(short, t('es'), 'es')[1]!.text).toBe('Piezas: el pronóstico del balanceo propuesto es 534,03 por turno, 265,97 menos que 800; su estación más lenta, la estación 12, toma 0,764004 min por pieza.')
  })

  it('says no with no pieces short when the people present are short but their line target covers the demand', () => {
    // The route's headline for 600 with 13 people, 14 needed (backend/tests/test_front_door.py); the wording only.
    const fewer = { ...noAnswer, people_present: 13, people_needed: 14, people_short: 1, target: { ...noAnswer.target!, demand_per_shift: '600' }, headline: { basis: 'present' as const, pieces_per_shift: '775.44', short: false, gap_per_shift: '0' } }
    expect(gapText(fewer, t('en'), 'en')).toBe('The 13 people present can make 775.44 pieces a shift by the line target, enough for 600. People short: 1.')
    expect(gapText(fewer, t('es'), 'es')).toBe('Las 13 personas presentes pueden hacer 775,44 piezas por turno según la meta de línea, suficiente para 600. Personas que faltan: 1.')
  })

  it('says yes in Spanish with the language\'s decimal mark', () => {
    expect(verdict(yesAnswer, t('es'))).toBe('Sí')
    expect(gapText(yesAnswer, t('es'), 'es')).toBe('9 personas necesarias, y el balanceo propuesto cubre la demanda.')
    expect(answerLines(yesAnswer, t('es'), 'es').map(line => line.text)).toEqual([
      'Personas: el balanceo propuesto necesita 9; hay 10 presentes, suficientes.',
      'Piezas: el pronóstico del balanceo propuesto es 400 por turno, suficiente para 400; su estación más lenta, la estación 1, toma 1,02 min por pieza.',
      'Meta de línea de las 10 personas presentes: 596,49 por turno (701,75 al 100%), suficiente para 400.',
    ])
  })

  it('words the people present as people, and the scenario as its own screen does', () => {
    expect(frontProblemText({ input: 'people_present', reason: 'not_whole' }, t('en'), 'en')).toBe('People present: must be a whole number of people.')
    expect(frontProblemText({ input: 'people_present', reason: 'too_large', limit: 10000 }, t('es'), 'es')).toBe('Personas presentes: debe ser como mucho 10.000.')
    expect(frontProblemText({ input: 'demand_pieces', reason: 'not_positive' }, t('en'), 'en')).toBe('Demand, pieces: must be more than 0.')
  })

  it('offers released sequences only, and exports with the answer\'s own inputs', () => {
    const rows = [
      { key: 'a', product_name: 'A', version: 1, status: 'draft' as const, steps: 1, loaded_at: '' },
      { key: 'b', product_name: 'B', version: 2, status: 'released' as const, steps: 1, loaded_at: '' },
    ]
    expect(released(rows).map(row => row.key)).toEqual(['b'])
    expect(api.frontDoorExportUrl('pdf', noAnswer, 'es')).toBe('/api/front-door/export/pdf?key=sample-basic-t-shirt&version=1&people_present=12&shift_min=480&breaks_min=0&downtime_min=0&demand_pieces=800&efficiency_pct=85&bundle_pieces=12&lang=es')
  })
})

describe('the front door screen', () => {
  it('loads the samples in one tap, sends the question with the starting shift and shows the backend\'s answer', async () => {
    let rows: unknown[] = []
    const sent: { path: string, body: unknown }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      sent.push({ path, body: init?.body ? JSON.parse(String(init.body)) : null })
      if (path === '/api/samples') {
        rows = [
          { key: 'sample-basic-t-shirt', product_name: 'Basic t-shirt (sample)', version: 1, status: 'released', steps: 19, loaded_at: '' },
          { key: 'sample-placket-t-shirt', product_name: 'Placket t-shirt (sample)', version: 1, status: 'released', steps: 31, loaded_at: '' },
        ]
        return new Response(JSON.stringify({ loaded: ['sample-basic-t-shirt', 'sample-placket-t-shirt'], present: [] }), { status: 201 })
      }
      if (path === '/api/front-door')
        return new Response(JSON.stringify(no), { status: 200 })
      return new Response(JSON.stringify(rows), { status: 200 })
    }))
    const host = document.createElement('div')
    document.body.append(host)
    createApp(FrontDoor).use(i18n).mount(host)
    await settle()

    expect(host.querySelector('[data-testid="none-released"]')?.textContent).toMatch(/^No released sequence is loaded yet\./)
    // The other core apps and the calculators, the whole list, even before a sequence is loaded (tests/unit/works-with.test.ts).
    expect([...host.querySelectorAll('[data-testid="works-with"] [data-group]')].map(group => group.getAttribute('data-group'))).toEqual(['before', 'after', 'optional'])
    host.querySelector<HTMLButtonElement>('[data-testid="load-samples"]')!.click()
    await settle()
    expect(host.querySelector<HTMLSelectElement>('[data-testid="front-pick"]')!.value).toBe('sample-basic-t-shirt-1')
    expect(host.querySelector('[data-testid="load-samples"]')).toBeNull()
    expect(host.querySelector('[data-testid="shift-summary"]')?.textContent).toBe('Shift 480 min, breaks 0 min, planned downtime 0 min, planned efficiency 85%.')

    const [demand, people] = [...host.querySelectorAll<HTMLInputElement>('[data-testid="front-form"] input')]
    demand!.value = '800'
    demand!.dispatchEvent(new Event('input'))
    people!.value = '12'
    people!.dispatchEvent(new Event('input'))
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="front-ask"]')!.click()
    await settle()

    expect(sent.find(call => call.path === '/api/front-door')!.body).toEqual({
      sequence: { key: 'sample-basic-t-shirt', version: 1 },
      scenario: { ...SHIFT_START, demand_pieces: 800, bundle_pieces: 12, packout_pieces: null },
      people_present: 12,
    })
    expect(host.querySelector('[data-testid="answer-value"]')?.textContent).toBe('No')
    expect([...host.querySelectorAll('[data-testid="front-lines"] li')].map(li => li.getAttribute('data-line'))).toEqual(['people', 'forecast', 'target'])
    expect(host.querySelector('[data-testid="front-chart"]')).not.toBeNull()
    expect([...host.querySelectorAll('[data-testid="front-exports"] [data-export]')].map(el => el.getAttribute('data-export'))).toEqual(['csv', 'xlsx', 'pdf', 'json'])
    expect(host.querySelector('a[data-export="csv"]')?.getAttribute('href')).toBe(api.frontDoorExportUrl('csv', noAnswer, 'en'))
    // One list on the page: the calculator panel under the answer leaves its calculators to the front door's own.
    expect(host.querySelectorAll('[data-testid="works-with"]')).toHaveLength(1)
    expect(host.querySelector('[data-testid="calculators"] [data-testid="works-with"]')).toBeNull()
  })

  it('names each refused input, the people present among them', async () => {
    const rows = [{ key: 'sample-basic-t-shirt', product_name: 'Basic t-shirt (sample)', version: 1, status: 'released', steps: 19, loaded_at: '' }]
    vi.stubGlobal('fetch', vi.fn(async (path: string) => path === '/api/front-door'
      ? new Response(JSON.stringify({ refused: [{ input: 'demand_pieces', reason: 'blank' }, { input: 'people_present', reason: 'blank' }] }), { status: 422 })
      : new Response(JSON.stringify(rows), { status: 200 })))
    const host = document.createElement('div')
    document.body.append(host)
    createApp(FrontDoor).use(i18n).mount(host)
    await settle()
    const pick = host.querySelector<HTMLSelectElement>('[data-testid="front-pick"]')!
    pick.value = 'sample-basic-t-shirt-1'
    pick.dispatchEvent(new Event('change'))
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="front-ask"]')!.click()
    await settle()
    expect([...host.querySelectorAll('[data-testid="front-refusal"] li')].map(li => li.textContent)).toEqual([
      'Demand, pieces: enter a number. A blank is not read as 0.',
      'People present: enter a whole number. A blank is not read as 0.',
    ])
    expect(host.querySelector('[data-testid="answer-value"]')).toBeNull()
  })
})
