import type { Balance } from '@/lib/api'
import type { App } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { chartAction, flagText, fractionValue, refusalText, segmentOf, stackedChart } from '@/lib/balance'
import { layerAt } from '@/lib/stack'
import StationBalance from '@/screens/StationBalance.vue'
import { setSession } from '@/lib/session'
import { sessionAs } from './sessionFixture'

// The stations screen offers its hand moves by the session's role (lib/session.ts): a Creator here, who may move steps
// by hand and may not see rates, so no cost view asks for any.
beforeEach(() => setSession(sessionAs('creator')))
afterEach(() => setSession(null))

// What the stations screen shows of the backend's balance, and what it sends. The balance below is made up from the
// backend's answer for the shared example file product-2-v1 at a target cycle of 0.80 min, with its step per bundle,
// S30, taken out, so each station holds the per-piece steps alone (backend/tests/test_guide.py runs the whole file
// through the real backend); the page's round trip to the real API is checked in tests/e2e/stations.spec.ts.

// jsdom has no canvas, so ECharts is replaced here; what it really draws is checked in the browser tests. The fake
// plot maps a click's x to the column and its y to the value, one to one, so a test can click "column 1, at 0.3".
const zrHandlers = vi.hoisted(() => ({} as Record<string, (event: { offsetX: number, offsetY: number }) => void>))
vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => ({
    setOption: () => {},
    dispose: () => {},
    resize: () => {},
    containPixel: () => true,
    convertFromPixel: (_finder: unknown, point: number[]) => point,
    getZr: () => ({
      on: (name: string, handler: (event: { offsetX: number, offsetY: number }) => void) => {
        zrHandlers[name] = handler
      },
      setCursorStyle: () => {},
    }),
  }),
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const balance: Balance = {
  sequence: { key: 'product-2', version: 1 },
  takt: {
    inputs: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 80, bundle_pieces: 12, packout_pieces: null },
    available_min: 60,
    takt_min: 1,
    efficiency: 0.8,
    target_cycle_min: 0.8,
    pitch_min: null,
    decimals: { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 },
    exact: { available_min: '60', takt_min: '1', efficiency: '4/5', target_cycle_min: '4/5' },
  },
  settings: { personal_fatigue_percent: 15, machine_delay_percent: 5 },
  steps: [
    { op_id: 'S10', step: 10, operation: 'Match front and back', kind: 'manual', basic_time_min: 0.2, time_basis: 'per_piece', allowed_min: '0.23', bundle_allowed_min: null, weight_min: '1.01', rank: 1, crew_size: 1, machine_tool: null, machine_run_min: '0' },
    { op_id: 'S20', step: 20, operation: 'Sew side seams', kind: 'machine_held', basic_time_min: 0.5, time_basis: 'per_piece', allowed_min: '0.6', bundle_allowed_min: null, weight_min: '0.6', rank: 2, crew_size: 1, machine_tool: 'Lockstitch', machine_run_min: '0' },
    { op_id: 'S25', step: 25, operation: 'Sew label', kind: 'machine_held', basic_time_min: 0.15, time_basis: 'per_piece', allowed_min: '0.18', bundle_allowed_min: null, weight_min: '0.18', rank: 3, crew_size: 1, machine_tool: 'Lockstitch', machine_run_min: '0' },
  ],
  stations: [
    { number: 1, op_ids: ['S10', 'S25'], allowed_min: '0.41', operators: [{ name: null, rate_pct: '100', operator_min: '0.41', operator_min_value: 0.41, steps_operator: [{ op_id: 'S10', grade: null, pct: '100', operator_min: '0.23', operator_min_value: 0.23 }, { op_id: 'S25', grade: null, pct: '100', operator_min: '0.18', operator_min_value: 0.18 }] }], cycle_min: '0.41', cycle_min_value: 0.41, steps_cycle: [{ op_id: 'S10', cycle_min: '0.23', cycle_min_value: 0.23 }, { op_id: 'S25', cycle_min: '0.18', cycle_min_value: 0.18 }], over_target: false, over_by_min: '0', waiting_min: '0.19', waiting_min_value: 0.19, people: 1, machine_tools: ['Lockstitch'] },
    { number: 2, op_ids: ['S20'], allowed_min: '0.6', operators: [{ name: null, rate_pct: '100', operator_min: '0.6', operator_min_value: 0.6, steps_operator: [{ op_id: 'S20', grade: null, pct: '100', operator_min: '0.6', operator_min_value: 0.6 }] }], cycle_min: '0.6', cycle_min_value: 0.6, steps_cycle: [{ op_id: 'S20', cycle_min: '0.6', cycle_min_value: 0.6 }], over_target: false, over_by_min: '0', waiting_min: '0', waiting_min_value: 0, people: 1, machine_tools: ['Lockstitch'] },
  ],
  flags: [],
  bundle_pieces: 12,
  moved: null,
  people_total: 2,
  machines: [{ machine_tool: 'Lockstitch', op_ids: ['S20', 'S25'], allowed_min: '0.78', run_min: '0', piece_min: '0.78', needed: '0.975', whole: 1 }],
  machine_inputs: { demand_pieces: '60', available_min: '60', efficiency: '0.8' },
  grades: [{ name: 'A', pct: 100 }, { name: 'B', pct: 60 }, { name: 'C', pct: 40 }],
  operators: [],
  grades_dropped: [],
  capacity: {
    stations: [
      { number: 1, operators: [{ name: null, operator_min: '0.41' }], people: 1, cycle_min: '0.41', per_hour: '146.34', forecast_per_hour: '117.07', forecast_per_shift: '117.07' },
      { number: 2, operators: [{ name: null, operator_min: '0.6' }], people: 1, cycle_min: '0.6', per_hour: '100', forecast_per_hour: '80', forecast_per_shift: '80' },
    ],
    line: { bottleneck: 2, bottleneck_operators: [null], bottleneck_cycle_min: '0.6', bottleneck_people: 1, per_hour: '100', per_shift: '100', theoretical_per_hour: '118.81', balance_efficiency_pct: '84.17', forecast_per_hour: '80', forecast_per_shift: '80', per_operator_per_hour: '50', per_operator_per_shift: '50', demand_per_hour: '60', demand_per_shift: '60', covers_pct: '133.33', short: false, gap_per_hour: '0', gap_per_shift: '0' },
    reason: null,
    inputs: { available_min: '60', hours: '1', efficiency: '0.8', demand_pieces: '60', operators: 2, labour_min: '1.01' },
    actual: null,
  },
}

// The operators the page staffs the two stations with after the first answer, as it sends them.
const staffedTwo = {
  grades: [{ name: 'A', pct: 100 }, { name: 'B', pct: 60 }, { name: 'C', pct: 40 }],
  operators: [{ name: 'Operator 1', rate_pct: 100, station: 1, grades: {} }, { name: 'Operator 2', rate_pct: 100, station: 2, grades: {} }],
}

const t = (locale: 'en' | 'es') => (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })

// The screen mounted by a test, unmounted after it, so a timer it set can't ask after the test ends.
let mounted: App | null = null

afterEach(() => {
  mounted?.unmount()
  mounted = null
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

describe('the stations chart', () => {
  it('stacks each station\'s steps as layers, one bar per station, and draws stations past the target as bad', () => {
    const past = { ...balance, stations: [{ ...balance.stations[0]!, over_target: true }, balance.stations[1]!] }
    const chart = stackedChart(past, t('en'), 'en')
    expect(chart.labels).toEqual(['Station 1', 'Station 2'])
    expect(chart.series.map(series => series.data)).toEqual([[0.23, 0.6], [0.18, null]])
    expect(chart.series.map(series => series.names)).toEqual([['S10', 'S20'], ['S25', null]])
    expect(chart.badIndexes).toEqual([0])
    expect(chart.lines.map(line => [line.label, line.value, line.style])).toEqual([['Takt 1.00 min', 1, 'dashed'], ['Target cycle 0.80 min', 0.8, 'solid']])
  })
})

describe('the target line on the stations chart', () => {
  it('is drawn at the exact target the backend flags stations against, labelled with the shown one', () => {
    // 480 min at 85%, 500 a shift (backend/tests/test_takt.py): target 0.816 min exact, shown 0.82.
    const at500 = { ...balance, takt: { ...balance.takt, takt_min: 0.96, target_cycle_min: 0.82, exact: { available_min: '480', takt_min: '24/25', efficiency: '17/20', target_cycle_min: '102/125' } } }
    const target = stackedChart(at500, t('en'), 'en').lines[1]!
    expect([target.label, target.value]).toEqual(['Target cycle 0.82 min', 0.816])
    expect(fractionValue('480')).toBe(480)
  })
})

describe('the stations chart, as the place to move a step', () => {
  // Station 1 holds S10 (0.23, bottom) and S25 (0.18 above it); station 2 holds S20 (0.6).
  it('finds the segment under a point by the stacked heights, bottom to top', () => {
    const { series } = stackedChart(balance, t('en'), 'en')
    expect([0.1, 0.3, 0.45, 0.5, -0.1].map(value => layerAt(series, 0, value))).toEqual([0, 1, null, null, null])
    expect(layerAt(series, 1, 0.59)).toBe(0)
  })

  it('selects a step on a click on its segment, and does nothing on a click where no segment is', () => {
    expect(chartAction(balance, null, 0, 1)).toEqual({ kind: 'select', opId: 'S25' })
    expect(chartAction(balance, null, 1, 0)).toEqual({ kind: 'select', opId: 'S20' })
    expect(chartAction(balance, null, 0, null)).toEqual({ kind: 'none' })
  })

  it('with a step selected, moves it to the station clicked, anywhere in its column, or to a new one', () => {
    expect(chartAction(balance, 'S25', 1, 0)).toEqual({ kind: 'move', opId: 'S25', to: 2 })
    expect(chartAction(balance, 'S25', 1, null)).toEqual({ kind: 'move', opId: 'S25', to: 2 })
    expect(chartAction(balance, 'S20', 0, 1)).toEqual({ kind: 'move', opId: 'S20', to: 1 })
    // The new-station column stands after the last station.
    expect(chartAction(balance, 'S20', 2, null)).toEqual({ kind: 'move', opId: 'S20', to: 3 })
  })

  it('clears the selection on a second click on the step, and switches to another step of the same station', () => {
    expect(chartAction(balance, 'S25', 0, 1)).toEqual({ kind: 'clear' })
    expect(chartAction(balance, 'S25', 0, 0)).toEqual({ kind: 'select', opId: 'S10' })
    expect(chartAction(balance, 'S25', 0, null)).toEqual({ kind: 'none' })
  })

  it('treats a selected step no longer in any station as no selection', () => {
    expect(chartAction(balance, 'S99', 1, 0)).toEqual({ kind: 'select', opId: 'S20' })
    expect(segmentOf(balance, 'S99')).toBeNull()
  })

  it('draws the selected step\'s segment selected and adds the new-station column while a step is selected', () => {
    const plain = stackedChart(balance, t('en'), 'en')
    expect(plain.labels).toEqual(['Station 1', 'Station 2'])
    expect(plain.selectedSegment).toBeNull()
    const picked = stackedChart(balance, t('es'), 'es', 'S25')
    expect(picked.labels).toEqual(['Estación 1', 'Estación 2', 'Estación nueva'])
    expect(picked.selectedSegment).toEqual({ column: 0, layer: 1 })
    expect(picked.series.map(series => series.data)).toEqual([[0.23, 0.6, null], [0.18, null, null]])
    // Each segment's tooltip text is the backend's figure in the page's decimal mark.
    expect(picked.series.map(series => series.texts)).toEqual([['0,23', '0,6', null], ['0,18', null, null]])
  })
})

describe('the stations words', () => {
  it('words a flag and a refused move in plain words, naming the steps, in each language', () => {
    const flag = { reason: 'station_past_target' as const, station: 1, cycle_min: '1.01', over_by_min: '0.21' }
    expect(flagText(flag, balance, t('en'), 'en')).toBe('Station 1 is at 1.01 min, past the target cycle line at 0.80 min by 0.21 min.')
    expect(flagText(flag, balance, t('es'), 'es')).toBe('La estación 1 está en 1,01 min, pasa la línea del ciclo objetivo de 0,80 min por 0,21 min.')
    const problem = { reason: 'follower_earlier' as const, op_id: 'S10', station: 2, other: 'S25', other_station: 1, to: 2 }
    expect(refusalText(problem, t('en'))).toBe('S10 cannot go to station 2: S25, which must follow it, is in station 1.')
    expect(refusalText(problem, t('es'))).toBe('S10 no puede ir a la estación 2: S25, que debe ir después, está en la estación 1.')
  })
})

function moves(sent: { path: string, body: unknown }[]) {
  return sent.filter(item => (item.body as { move?: unknown }).move)
}

async function settle() {
  for (let i = 0; i < 5; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

describe('the stations screen', () => {
  it('proposes against the scenario, then sends its stations with a move, and shows a refusal naming both steps', async () => {
    const sent: { path: string, body: unknown }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body))
      sent.push({ path, body })
      if (body.move?.op_id === 'S10')
        return new Response(JSON.stringify({ move_refused: [{ reason: 'follower_earlier', op_id: 'S10', station: 2, other: 'S25', other_station: 1, to: 2 }] }), { status: 422 })
      return new Response(JSON.stringify(balance), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)

    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle()
    expect(sent[0]).toEqual({ path: '/api/balance', body: { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs, skill: { operators: [] } } })
    expect([...host.querySelectorAll('[data-testid="station-total"]')].map(el => el.textContent)).toEqual(['Station 1: 0.41 min', 'Station 2: 0.6 min'])
    expect([...host.querySelectorAll('[data-testid="station-waiting"]')].map(el => el.textContent)).toEqual(['Waits 0.19 min per piece', 'Waits 0 min per piece'])
    // No step per bundle here: no share under a step, no bundle size line.
    expect(host.querySelector('[data-testid="per-bundle"]')).toBeNull()
    expect(host.querySelector('[data-testid="bundle-size"]')).toBeNull()

    const [step, to] = [...host.querySelectorAll<HTMLSelectElement>('[data-testid="move-form"] select')] as [HTMLSelectElement, HTMLSelectElement]
    step.value = 'S10'
    step.dispatchEvent(new Event('change'))
    await settle()
    // Station 1 holds S10, so it is not offered; a new station is.
    expect([...to.options].map(option => option.textContent)).toEqual(['Choose…', 'Station 2', 'A new station'])
    to.value = '2'
    to.dispatchEvent(new Event('change'))
    await settle()
    host.querySelector<HTMLFormElement>('[data-testid="move-form"]')!.requestSubmit()
    await settle()
    // Moves only: the page also asks again, without a move, once it has staffed the stations (lib/staffing.ts).
    expect(moves(sent)[0]).toEqual({ path: '/api/balance/stations', body: {
      sequence: { key: 'product-2', version: 1 },
      scenario: balance.takt.inputs,
      stations: [['S10', 'S25'], ['S20']],
      move: { op_id: 'S10', to: 2 },
      skill: staffedTwo,
    } })
    expect(host.querySelector('[data-testid="move-refusal"] li')!.textContent).toBe('S10 cannot go to station 2: S25, which must follow it, is in station 1.')
  })

  it('shows the no-step-links warning with the stations, in each language, and the stations still come', async () => {
    // The backend's flag for a sequence of more than one step where none has a predecessor (backend/app/balance.py).
    const loose: Balance = { ...balance, flags: [{ reason: 'no_step_links' }] }
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(loose), { status: 200 })))
    const shown: Record<string, string[]> = {}
    for (const locale of ['en', 'es'] as const) {
      i18n.global.locale.value = locale
      const host = document.createElement('div')
      document.body.append(host)
      mounted = createApp(StationBalance, { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs })
      mounted.use(i18n).mount(host)
      host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
      await settle()
      expect(host.querySelectorAll('[data-testid="station-total"]')).toHaveLength(2)
      shown[locale] = [...host.querySelectorAll('[data-testid="balance-flags"] li')].map(li => li.textContent ?? '')
      mounted.unmount()
      mounted = null
      host.remove()
    }
    expect(shown).toEqual({
      en: ['This sequence has no step links, so stations may break the build order. Add the links in the Sequence builder.'],
      es: ['Esta secuencia no tiene enlaces entre pasos, así que las estaciones pueden romper el orden de armado. Agregue los enlaces (predecesores) en el Sequence builder.'],
    })
    // The line is flagText's, which takes nothing from the balance for this flag.
    expect(flagText({ reason: 'no_step_links' }, balance, t('en'), 'en')).toBe(shown.en![0])
  })

  it('moves a step by two clicks on the chart, through the same route, and Escape clears a selection', async () => {
    const sent: { path: string, body: unknown }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      sent.push({ path, body: JSON.parse(String(init?.body)) })
      return new Response(JSON.stringify(balance), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle()
    const selection = () => host.querySelector('[data-testid="chart-selection"]')!.textContent!.trim()
    const click = async (column: number, value: number) => {
      zrHandlers.click!({ offsetX: column, offsetY: value })
      await settle()
    }

    // S25 sits in station 1 from 0.23 to 0.41: a click at 0.3 selects it, and the list marks its row.
    await click(0, 0.3)
    expect(selection()).toBe('S25 selected, in station 1: click another station\'s bar, or New station, to move it there. Escape, or a click on it again, clears the selection.')
    expect(host.querySelector('tr.chosen td')!.textContent).toBe('S25')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await settle()
    expect(selection()).toBe('To move a step on the chart, click its segment, then another station\'s bar or New station.')
    expect(host.querySelector('tr.chosen')).toBeNull()
    expect(moves(sent)).toHaveLength(0)

    // Selected again, then a click anywhere in station 2's column moves it there, through the stations route.
    await click(0, 0.3)
    await click(1, 0.9)
    expect(moves(sent)[0]).toEqual({ path: '/api/balance/stations', body: {
      sequence: { key: 'product-2', version: 1 },
      scenario: balance.takt.inputs,
      stations: [['S10', 'S25'], ['S20']],
      move: { op_id: 'S25', to: 2 },
      skill: staffedTwo,
    } })
    expect(selection()).toBe('To move a step on the chart, click its segment, then another station\'s bar or New station.')

    // To a new station: with S20 selected, the column after the last station.
    await click(1, 0.3)
    await click(2, 0.1)
    expect((moves(sent)[1]!.body as { move: unknown }).move).toEqual({ op_id: 'S20', to: 3 })
  })

  // The hand moves follow the session answer's edit_balance (POST /api/balance/stations, a Creator's in
  // backend/app/access.py). A Reader may see the stations and not change them: no move form, no chart moves, no
  // balance file to load back.
  it('shows a Reader the stations and offers no hand move, on the chart or the form', async () => {
    setSession(sessionAs('reader'))
    const sent: { path: string, body: unknown }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      sent.push({ path, body: JSON.parse(String(init?.body)) })
      return new Response(JSON.stringify(balance), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle()
    expect([...host.querySelectorAll('[data-testid="station-total"]')].map(el => el.textContent)).toEqual(['Station 1: 0.41 min', 'Station 2: 0.6 min'])
    expect(host.querySelector('[data-testid="move-form"]')).toBeNull()
    expect(host.querySelector('[data-testid="chart-selection"]')).toBeNull()
    expect(host.querySelector('[data-testid="balance-file-load"]')).toBeNull()
    zrHandlers.click!({ offsetX: 0, offsetY: 0.3 })
    await settle()
    zrHandlers.click!({ offsetX: 1, offsetY: 0.9 })
    await settle()
    expect(host.querySelector('tr.chosen')).toBeNull()
    expect(moves(sent)).toHaveLength(0)
  })
})

// "Works with" on the stations screen (components/shared/WorksWith.vue): two partial placements, the calculators under
// calculator capacity and the planned apps under the balance file, each a plain block, so the screen holds no two
// landmarks with the same name.
describe('the other apps on the stations screen', () => {
  it('shows the calculators and the planned apps as plain blocks, not landmarks', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(balance), { status: 200 })))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'product-2', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle()
    const placements = [...host.querySelectorAll('[data-testid="works-with"]')]
    expect(placements.map(block => [block.tagName, [...block.querySelectorAll('[data-app]')].map(item => item.getAttribute('data-app'))])).toEqual([
      ['DIV', ['cuttingRoom', 'panelHarness']],
      ['DIV', ['vsmBuilder', 'layoutBuilder', 'lineSimulator']],
    ])
    expect(placements.every(block => !block.hasAttribute('aria-labelledby'))).toBe(true)
    expect(host.querySelectorAll('aside')).toHaveLength(0)
  })
})
