import type { Balance, Cost, SequenceRow, TaktResult } from '@/lib/api'
import type { App } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { bundleMath, flagText, modelSummary, perBundleText } from '@/lib/balance'
import { asText } from '@/lib/formula'
import { mathSteps, problemText } from '@/lib/takt'
import en from '@/locales/en.json'
import es from '@/locales/es.json'
import SequenceList from '@/screens/SequenceList.vue'
import StationBalance from '@/screens/StationBalance.vue'
import { setSession } from '@/lib/session'
import { SOLO } from './sessionFixture'

// The engineer screens and the front door show each control by the session's role (lib/session.ts), as the app reads it
// at its start: solo mode's one user, Admin, here.
beforeEach(() => setSession(SOLO))
afterEach(() => setSession(null))

// Bundles and waiting, each model on its own, and pitch, as the page shows the backend's answers (SPEC S4, S5, AC5,
// AC6). The balance below is the backend's answer for the shared example file product-2-v1 at a target cycle of
// 0.80 min and a bundle size of 12 (backend/app/balance.py, worked from the file; backend/tests/test_guide.py runs
// the same through the real routes); the round trip in the browser is in tests/e2e/bundles.spec.ts.

vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => ({ setOption: () => {}, dispose: () => {}, resize: () => {}, containPixel: () => false, convertFromPixel: () => [0, 0], getZr: () => ({ on: () => {}, setCursorStyle: () => {} }) }),
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const product2: Balance = {"sequence": {"key": "product-2", "version": 1}, "takt": {"inputs": {"shift_min": 60.0, "breaks_min": 0.0, "downtime_min": 0.0, "demand_pieces": 60.0, "efficiency_pct": 80.0, "bundle_pieces": 12, "packout_pieces": null}, "available_min": 60.0, "takt_min": 1.0, "efficiency": 0.8, "target_cycle_min": 0.8, "pitch_min": null, "decimals": {"available_min": 2, "takt_min": 2, "efficiency": 4, "target_cycle_min": 2, "pitch_min": 2}, "exact": {"available_min": "60", "takt_min": "1", "efficiency": "4/5", "target_cycle_min": "4/5"}}, "settings": {"personal_fatigue_percent": 15, "machine_delay_percent": 5}, "steps": [{"op_id": "S10", "step": 10, "operation": "Match front and back", "kind": "manual", "basic_time_min": 0.2, "time_basis": "per_piece", "allowed_min": "0.23", "bundle_allowed_min": null, "weight_min": "1.125", "rank": 1, "crew_size": 1, "machine_tool": null, "machine_run_min": "0"}, {"op_id": "S20", "step": 20, "operation": "Sew side seams", "kind": "machine_held", "basic_time_min": 0.5, "time_basis": "per_piece", "allowed_min": "0.6", "bundle_allowed_min": null, "weight_min": "0.715", "rank": 2, "crew_size": 1, "machine_tool": "Lockstitch", "machine_run_min": "0"}, {"op_id": "S25", "step": 25, "operation": "Sew label", "kind": "machine_held", "basic_time_min": 0.15, "time_basis": "per_piece", "allowed_min": "0.18", "bundle_allowed_min": null, "weight_min": "0.295", "rank": 3, "crew_size": 1, "machine_tool": "Lockstitch", "machine_run_min": "0"}, {"op_id": "S30", "step": 30, "operation": "Tie and pass bundle", "kind": "bundle_handling", "basic_time_min": 1.2, "time_basis": "per_bundle", "allowed_min": "0.115", "bundle_allowed_min": "1.38", "weight_min": "0.115", "rank": 4, "crew_size": 1, "machine_tool": null, "machine_run_min": "0"}], "bundle_pieces": 12, "stations": [{"number": 1, "op_ids": ["S10", "S25"], "allowed_min": "0.41", "operators": [{"name": null, "rate_pct": "100", "operator_min": "0.41", "operator_min_value": 0.41, "steps_operator": [{"op_id": "S10", "grade": null, "pct": "100", "operator_min": "0.23", "operator_min_value": 0.23}, {"op_id": "S25", "grade": null, "pct": "100", "operator_min": "0.18", "operator_min_value": 0.18}]}], "cycle_min": "0.41", "cycle_min_value": 0.41, "steps_cycle": [{"op_id": "S10", "cycle_min": "0.23", "cycle_min_value": 0.23}, {"op_id": "S25", "cycle_min": "0.18", "cycle_min_value": 0.18}], "over_target": false, "over_by_min": "0", "people": 1, "machine_tools": ["Lockstitch"], "waiting_min": "0.305", "waiting_min_value": 0.305}, {"number": 2, "op_ids": ["S20", "S30"], "allowed_min": "0.715", "operators": [{"name": null, "rate_pct": "100", "operator_min": "0.715", "operator_min_value": 0.715, "steps_operator": [{"op_id": "S20", "grade": null, "pct": "100", "operator_min": "0.6", "operator_min_value": 0.6}, {"op_id": "S30", "grade": null, "pct": "100", "operator_min": "0.115", "operator_min_value": 0.115}]}], "cycle_min": "0.715", "cycle_min_value": 0.715, "steps_cycle": [{"op_id": "S20", "cycle_min": "0.6", "cycle_min_value": 0.6}, {"op_id": "S30", "cycle_min": "0.115", "cycle_min_value": 0.115}], "over_target": false, "over_by_min": "0", "people": 1, "machine_tools": ["Lockstitch"], "waiting_min": "0", "waiting_min_value": 0.0}], "flags": [], "moved": null, "people_total": 2, "machines": [{"machine_tool": "Lockstitch", "op_ids": ["S20", "S25"], "allowed_min": "0.78", "run_min": "0", "piece_min": "0.78", "needed": "0.975", "whole": 1}], "machine_inputs": {"demand_pieces": "60", "available_min": "60", "efficiency": "0.8"}, "grades": [{"name": "A", "pct": 100}, {"name": "B", "pct": 60}, {"name": "C", "pct": 40}], "operators": [], "grades_dropped": [], "capacity": {"stations": [{"number": 1, "operators": [{"name": null, "operator_min": "0.41"}], "people": 1, "cycle_min": "0.41", "per_hour": "146.34", "forecast_per_hour": "117.07", "forecast_per_shift": "117.07"}, {"number": 2, "operators": [{"name": null, "operator_min": "0.715"}], "people": 1, "cycle_min": "0.715", "per_hour": "83.92", "forecast_per_hour": "67.13", "forecast_per_shift": "67.13"}], "line": {"bottleneck": 2, "bottleneck_operators": [null], "bottleneck_cycle_min": "0.715", "bottleneck_people": 1, "per_hour": "83.92", "per_shift": "83.92", "theoretical_per_hour": "106.67", "balance_efficiency_pct": "78.67", "forecast_per_hour": "67.13", "forecast_per_shift": "67.13", "per_operator_per_hour": "41.96", "per_operator_per_shift": "41.96", "demand_per_hour": "60", "demand_per_shift": "60", "covers_pct": "111.89", "short": false, "gap_per_hour": "0", "gap_per_shift": "0"}, "reason": null, "inputs": {"available_min": "60", "hours": "1", "efficiency": "0.8", "demand_pieces": "60", "operators": 2, "labour_min": "1.125"}, "actual": null}} as Balance

// The solo Admin may see rates, so each balance's cost view (CostPanel) asks for the rate card and the cost: answered
// here with no card saved and a cost of the route's shape (backend/app/costing.py) that gives no figure, as the cost
// unit tests answer them (tests/unit/cost.test.ts), where the cost view itself is tested.
const noCost: Cost = { card: null, volume_pieces: '60', reason: 'no_rate_card', missing: [], line: null, operators: [], levels: [], cost_per_piece: null, cost_per_piece_exact: null, cost_for_volume: null }
function pricing(path: string): Response | null {
  if (path === '/api/rate-card')
    return new Response(JSON.stringify({ card: null }), { status: 200 })
  if (path === '/api/cost')
    return new Response(JSON.stringify(noCost), { status: 200 })
  return null
}

const t = (locale: 'en' | 'es') => (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })
const words = { roundUp: 'round up of', larger: 'larger of', smaller: 'smaller of' }

let mounted: App | null = null
afterEach(() => {
  mounted?.unmount()
  mounted = null
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

// Waits, a tick at a time, up to 3 s, until the screen shows what the test waits for: the scenario's debounce and
// each answer arrive on timers, which run late on a busy machine.
async function until(ready: () => boolean) {
  for (let waited = 0; !ready() && waited < 3000; waited += 20) {
    await new Promise(resolve => setTimeout(resolve, 20))
    await nextTick()
  }
  expect(ready()).toBe(true)
}

async function settle() {
  for (let i = 0; i < 6; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

describe('a step per bundle in the balance', () => {
  it('words its share under it: allowed minutes per bundle ÷ the bundle size, in each language', () => {
    const s30 = product2.steps.find(step => step.op_id === 'S30')!
    expect(perBundleText(s30, product2, t('en'), 'en')).toBe('1.38 per bundle ÷ 12 pieces')
    expect(perBundleText(s30, product2, t('es'), 'es')).toBe('1,38 por bulto ÷ 12 piezas')
    expect(perBundleText(product2.steps[0]!, product2, t('en'), 'en')).toBe('')
  })

  it('shows the share and the waiting in the math view, every group bracketed, each result the backend\'s', () => {
    const math = bundleMath(product2, t('en'), words)
    expect(math.map(step => step.title)).toEqual(['Steps per bundle, spread over the bundle', 'Waiting at each station'])
    expect(math[0]!.formulas.map(f => [asText(f.formula), asText(f.values)])).toEqual([
      ['Allowed minutes per piece, S30 = ((Allowed minutes per bundle, S30) ÷ (Bundle size, pieces))', '= ((1.38) ÷ (12)) = 0.115'],
    ])
    expect(math[1]!.result).toBe('slowest station 2, 0.715 min')
    expect(math[1]!.formulas.map(f => [asText(f.formula), asText(f.values)])).toEqual([
      ['Waiting per piece, station 1, min = ((Slowest station\'s cycle, min) − (Station 1 cycle, min))', '= ((0.715) − (0.41)) = 0.305'],
      ['Waiting per piece, station 2, min = ((Slowest station\'s cycle, min) − (Station 2 cycle, min))', '= ((0.715) − (0.715)) = 0'],
    ])
  })

  it('has no math view for one station and no step per bundle', () => {
    const one = { ...product2, steps: product2.steps.filter(step => step.bundle_allowed_min === null), stations: product2.stations.slice(0, 1) }
    expect(bundleMath(one, t('en'), words)).toEqual([])
  })

  it('puts the share under the step, the bundle size above, and the waiting beside each station', async () => {
    vi.stubGlobal('fetch', vi.fn(async (path: string) => pricing(path) ?? new Response(JSON.stringify(product2), { status: 200 })))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: product2.sequence, scenario: product2.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await until(() => host.querySelectorAll('[data-testid="station-total"]').length === 2)
    expect([...host.querySelectorAll('[data-testid="station-total"]')].map(el => el.textContent)).toEqual(['Station 1: 0.41 min', 'Station 2: 0.715 min'])
    expect([...host.querySelectorAll('[data-testid="per-bundle"]')].map(el => el.textContent)).toEqual(['1.38 per bundle ÷ 12 pieces'])
    expect(host.querySelector('[data-testid="bundle-size"]')!.textContent).toBe('Steps per bundle are spread over a bundle of 12 pieces (set beside the scenario).')
    expect([...host.querySelectorAll('[data-testid="station-waiting"]')].map(el => el.textContent)).toEqual(['Waits 0.305 min per piece', 'Waits 0 min per piece'])
    expect(host.querySelector('[data-testid="bundle-math"]')).not.toBeNull()
  })
})

// Two models, target cycle 0.80 min: model 1's station 1 is at 0.9 min, past the line; model 2's are 0.6 and 0.6.
// Averaged over the four stations, 0.65 min, within the line: the summary must not say so.
function model(key: string, cycles: number[]): Balance {
  const id = (i: number) => `${key}-${i}`
  const slowest = Math.max(...cycles)
  return {
    ...product2,
    sequence: { key, version: 1 },
    steps: cycles.map((cycle, i) => ({ ...product2.steps[0]!, op_id: id(i), step: 10 * (i + 1), operation: `Step ${i}`, allowed_min: String(cycle), weight_min: String(cycle), rank: i + 1 })),
    stations: cycles.map((cycle, i) => ({
      ...product2.stations[0]!,
      number: i + 1,
      op_ids: [id(i)],
      allowed_min: String(cycle),
      operators: [{ name: null, rate_pct: '100', operator_min: String(cycle), operator_min_value: cycle, steps_operator: [{ op_id: id(i), grade: null, pct: '100', operator_min: String(cycle), operator_min_value: cycle }] }],
      cycle_min: String(cycle),
      cycle_min_value: cycle,
      steps_cycle: [{ op_id: id(i), cycle_min: String(cycle), cycle_min_value: cycle }],
      over_target: cycle > 0.8,
      over_by_min: cycle > 0.8 ? String(Math.round((cycle - 0.8) * 100) / 100) : '0',
      waiting_min: String(Math.round((slowest - cycle) * 100) / 100),
      waiting_min_value: slowest - cycle,
      machine_tools: [],
    })),
    flags: cycles.flatMap((cycle, i) => (cycle > 0.8 ? [{ reason: 'station_past_target' as const, station: i + 1, cycle_min: String(cycle), over_by_min: String(Math.round((cycle - 0.8) * 100) / 100) }] : [])),
    machines: [],
  }
}
const first = model('mix-1', [0.9, 0.5])
const second = model('mix-2', [0.6, 0.6])

describe('each model on its own', () => {
  it('lists the stations past the target line for each model, from its own balance, never averaged', () => {
    const lines = modelSummary([{ name: 'Mix 1', version: 1, balance: first }, { name: 'Mix 2', version: 1, balance: second }, { name: 'Mix 3', version: 2, balance: null }], t('en'))
    expect(lines).toEqual([
      { over: true, text: 'Mix 1, version 1, past the target line: station 1.' },
      { over: false, text: 'Mix 2, version 1: no station past the target line.' },
      { over: false, text: 'Mix 3, version 2: not balanced yet.' },
    ])
    expect(lines.map(line => line.text).join(' ')).not.toContain('0.65')
    expect(modelSummary([{ name: 'Mix 1', version: 1, balance: first }], t('es'))[0]!.text).toBe('Mix 1, versión 1, más allá de la línea objetivo: estación 1.')
    // Several stations past the line read as a list, in either language.
    const several = model('mix-4', [0.9, 0.5, 0.85])
    expect(modelSummary([{ name: 'Mix 4', version: 1, balance: several }], t('en'))[0]!.text).toBe('Mix 4, version 1, past the target line: station 1, station 3.')
    expect(modelSummary([{ name: 'Mix 4', version: 1, balance: several }], t('es'))[0]!.text).toBe('Mix 4, versión 1, más allá de la línea objetivo: estación 1, estación 3.')
  })

  it('plans a second loaded sequence on the same scenario, balanced by its own request, and flags only the overloaded model', async () => {
    const rows: SequenceRow[] = [
      { key: 'mix-1', product_name: 'Mix 1', version: 1, status: 'released', steps: 2, loaded_at: '2026-12-27T00:00:00Z' },
      { key: 'mix-2', product_name: 'Mix 2', version: 1, status: 'released', steps: 2, loaded_at: '2026-12-27T00:00:00Z' },
    ]
    const takt: TaktResult = product2.takt
    const asked: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      if (path === '/api/sequences')
        return new Response(JSON.stringify(rows), { status: 200 })
      if (path.startsWith('/api/sequences/'))
        return new Response(JSON.stringify({ sequence: { key: 'mix-1', product_name: 'Mix 1', version: 1, based_on_version: null, status: 'released' }, phases: [], operations: [] }), { status: 200 })
      if (path === '/api/takt')
        return new Response(JSON.stringify(takt), { status: 200 })
      const priced = pricing(path)
      if (priced)
        return priced
      const body = JSON.parse(String(init?.body))
      asked.push(body.sequence.key)
      return new Response(JSON.stringify(body.sequence.key === 'mix-1' ? first : second), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(SequenceList)
    mounted.use(i18n).mount(host)
    await settle()
    await until(() => Boolean(host.querySelector('[aria-label="Open Mix 1, version 1"]')))
    host.querySelector<HTMLButtonElement>('[aria-label="Open Mix 1, version 1"]')!.click()
    await until(() => Boolean(host.querySelector('[data-testid="add-model"]')))
    // Only the other loaded sequence can be added as another model.
    expect([...host.querySelectorAll('[data-testid="add-model"]')].map(el => el.getAttribute('aria-label'))).toEqual(['Plan Mix 2, version 1, as another model on this scenario'])
    host.querySelector<HTMLButtonElement>('[data-testid="add-model"]')!.click()
    // The scenario, once worked out, is the one both models are balanced on.
    const field = host.querySelector<HTMLInputElement>('[data-testid="takt-form"] input')!
    field.value = '60'
    field.dispatchEvent(new Event('input'))
    await until(() => [...host.querySelectorAll<HTMLButtonElement>('[data-testid="propose"]')].filter(button => !button.disabled).length === 2)
    const balances = [...host.querySelectorAll('[data-testid="balance"]')]
    expect(balances.map(el => el.querySelector('h2')!.textContent)).toEqual(['Stations · Model: Mix 1, version 1', 'Stations · Model: Mix 2, version 1'])
    for (const el of balances)
      el.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await until(() => balances.every(el => el.querySelectorAll('[data-testid="station"]').length === 2) && !host.textContent!.includes('not balanced yet'))
    expect(asked).toEqual(['mix-1', 'mix-2'])
    expect([...host.querySelectorAll('[data-testid="model-line"]')].map(el => el.textContent)).toEqual([
      'Mix 1, version 1, past the target line: station 1.',
      'Mix 2, version 1: no station past the target line.',
    ])
    // Each model's own stations and capacity, in its own screen; the first model's flag stays in the first.
    expect(balances.map(el => el.querySelectorAll('[data-testid="station"]').length)).toEqual([2, 2])
    expect(balances.map(el => Boolean(el.querySelector('[data-testid="balance-flags"]')))).toEqual([true, false])
    expect(balances.map(el => el.querySelectorAll('[data-testid="capacity"]').length)).toEqual([1, 1])
    // Removing the second model leaves the first alone, and the list goes with it.
    host.querySelector<HTMLButtonElement>('[data-testid="remove-model"]')!.click()
    await until(() => host.querySelectorAll('[data-testid="balance"]').length === 1)
    expect(host.querySelector('[data-testid="models"]')).toBeNull()
  })
})

describe('pitch', () => {
  const result: TaktResult = {
    inputs: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 85, bundle_pieces: 12, packout_pieces: 20 },
    available_min: 60,
    takt_min: 1,
    efficiency: 0.85,
    target_cycle_min: 0.85,
    pitch_min: 20,
    decimals: { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 },
    exact: { available_min: '60', takt_min: '1', efficiency: '17/20', target_cycle_min: '17/20' },
  }

  it('adds pitch to the takt math view only once a pack-out quantity is entered, as the guide writes it', () => {
    for (const [locale, messages] of [['en', en], ['es', es]] as const) {
      const steps = mathSteps(result, t(locale), locale, words)
      expect(asText(steps.at(-1)!.formula.formula)).toBe(messages.guide.sections.models.formulas.pitch)
      expect(asText(steps.at(-1)!.formula.values)).toBe('= ((1) × (20)) = 20')
      expect(mathSteps({ ...result, pitch_min: null, inputs: { ...result.inputs, packout_pieces: null } }, t(locale), locale, words)).toHaveLength(4)
    }
  })

  it('words a pack-out quantity or bundle size that is not whole, and a pitch too large, naming each', () => {
    expect(problemText({ input: 'packout_pieces', reason: 'not_whole' }, t('en'), 'en')).toBe('Pack-out quantity, pieces: must be a whole number of pieces.')
    expect(problemText({ input: 'bundle_pieces', reason: 'not_positive' }, t('es'), 'es')).toBe('Tamaño de bulto, piezas: debe ser mayor que 0.')
    expect(problemText({ input: 'pitch_min', reason: 'too_large', limit: 1e13 }, t('en'), 'en')).toContain('Pitch comes out at')
  })
})

describe('a step longer than the target cycle', () => {
  it('says it has its station to itself only when it has', () => {
    const flag = { reason: 'step_longer_than_target' as const, op_id: 'S20', station: 2, allowed_min: '0.6' }
    const atHalf = { ...product2, takt: { ...product2.takt, target_cycle_min: 0.5 } }
    expect(flagText(flag, atHalf, t('en'), 'en')).toBe('S20 alone takes 0.6 min, longer than the target cycle of 0.50 min, in station 2, which holds other steps too.')
    const alone = { ...atHalf, stations: [atHalf.stations[0]!, { ...atHalf.stations[1]!, op_ids: ['S20'] }] }
    expect(flagText(flag, alone, t('es'), 'es')).toBe('S20 toma por sí solo 0,6 min, más que el ciclo objetivo de 0,50 min, así que tiene la estación 2 para él solo.')
  })
})
