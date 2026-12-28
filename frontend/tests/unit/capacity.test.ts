import type { App } from 'vue'
import type { ActualProblem, Balance } from '@/lib/api'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { actualProblemText, actualRequest, capacityMath, emptyActual, targetText } from '@/lib/capacity'
import { asText } from '@/lib/formula'
import StationBalance from '@/screens/StationBalance.vue'
import { setSession } from '@/lib/session'
import { sessionAs } from './sessionFixture'

// The stations screen offers its hand moves by the session's role (lib/session.ts): a Creator here, who may move steps
// by hand and may not see rates, so no cost view asks for any.
beforeEach(() => setSession(sessionAs('creator')))
afterEach(() => setSession(null))

// Capacity and the balance measures on the page (SPEC S1, S2, Expectations): what it sends of an actual result, how it
// words the backend's refusals and the target, and the math view it builds from the backend's figures. The capacity
// below is the backend's answer (backend/app/capacity.py) for K-14's line, two stations of 0.3 and 0.33 min, one
// operator each, 576 min available, demand 1588, 80%, with an actual result of 1000 pieces in 1152 minutes worked and
// off-standard items of 10 and 20 min; backend/tests/test_capacity.py works the same line through the real backend,
// and tests/e2e/capacity.spec.ts the round trip.

vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => ({ setOption: () => {}, dispose: () => {}, resize: () => {}, containPixel: () => true, convertFromPixel: (_f: unknown, p: number[]) => p, getZr: () => ({ on: () => {}, setCursorStyle: () => {} }) }),
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const station = (number: number, op: string, minutes: string, name: string) => ({
  number,
  op_ids: [op],
  allowed_min: minutes,
  operators: [{ name, rate_pct: '100', operator_min: minutes, operator_min_value: Number(minutes), steps_operator: [{ op_id: op, grade: null, pct: '100', operator_min: minutes, operator_min_value: Number(minutes) }] }],
  cycle_min: minutes,
  cycle_min_value: Number(minutes),
  steps_cycle: [{ op_id: op, cycle_min: minutes, cycle_min_value: Number(minutes) }],
  over_target: true,
  over_by_min: '0.01',
  // Waiting from the slowest station, 0.33: (0.33) − (0.3) at station 1, none at station 2.
  waiting_min: number === 1 ? '0.03' : '0',
  waiting_min_value: number === 1 ? 0.03 : 0,
  people: 1,
  machine_tools: [],
})

const balance: Balance = {
  sequence: { key: 'k-14', version: 1 },
  takt: {
    inputs: { shift_min: 576, breaks_min: 0, downtime_min: 0, demand_pieces: 1588, efficiency_pct: 80, bundle_pieces: 12, packout_pieces: null },
    available_min: 576,
    takt_min: 0.36,
    efficiency: 0.8,
    target_cycle_min: 0.29,
    pitch_min: null,
    decimals: { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 },
    exact: { available_min: '576', takt_min: '144/397', efficiency: '4/5', target_cycle_min: '576/1985' },
  },
  settings: { personal_fatigue_percent: 0, machine_delay_percent: 0 },
  steps: [
    { op_id: 'S1', step: 10, operation: 'Step S1', kind: 'manual', basic_time_min: 0.3, time_basis: 'per_piece', allowed_min: '0.3', bundle_allowed_min: null, weight_min: '0.63', rank: 1, crew_size: 1, machine_tool: null, machine_run_min: '0' },
    { op_id: 'S2', step: 20, operation: 'Step S2', kind: 'manual', basic_time_min: 0.33, time_basis: 'per_piece', allowed_min: '0.33', bundle_allowed_min: null, weight_min: '0.33', rank: 2, crew_size: 1, machine_tool: null, machine_run_min: '0' },
  ],
  stations: [station(1, 'S1', '0.3', 'Ana'), station(2, 'S2', '0.33', 'Luis')],
  flags: [],
  bundle_pieces: 12,
  moved: null,
  people_total: 2,
  machines: [],
  machine_inputs: { demand_pieces: '1588', available_min: '576', efficiency: '0.8' },
  grades: [{ name: 'A', pct: 100 }, { name: 'B', pct: 60 }, { name: 'C', pct: 40 }],
  operators: [{ name: 'Ana', rate_pct: 100, station: 1, grades: {} }, { name: 'Luis', rate_pct: 100, station: 2, grades: {} }],
  grades_dropped: [],
  capacity: {
    stations: [
      { number: 1, operators: [{ name: 'Ana', operator_min: '0.3' }], people: 1, cycle_min: '0.3', per_hour: '200', forecast_per_hour: '160', forecast_per_shift: '1536' },
      { number: 2, operators: [{ name: 'Luis', operator_min: '0.33' }], people: 1, cycle_min: '0.33', per_hour: '181.82', forecast_per_hour: '145.45', forecast_per_shift: '1396.36' },
    ],
    line: { bottleneck: 2, bottleneck_operators: ['Luis'], bottleneck_cycle_min: '0.33', bottleneck_people: 1, per_hour: '181.82', per_shift: '1745.45', theoretical_per_hour: '190.48', balance_efficiency_pct: '95.45', forecast_per_hour: '145.45', forecast_per_shift: '1396.36', per_operator_per_hour: '90.91', per_operator_per_shift: '872.73', demand_per_hour: '165.42', demand_per_shift: '1588', covers_pct: '87.93', short: true, gap_per_hour: '19.96', gap_per_shift: '191.64' },
    reason: null,
    inputs: { available_min: '576', hours: '9.6', efficiency: '0.8', demand_pieces: '1588', operators: 2, labour_min: '0.63' },
    actual: { pieces_made: '1000', minutes_worked: '1152', off_standard_items: ['10', '20'], off_standard_min: '30', earned_min: '630', on_standard_min: '1122', on_standard_pct: '56.15', global_pct: '54.69', scenario_pct: '54.69' },
  },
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

describe('what the page sends of an actual result', () => {
  it('sends nothing while every field is blank and no off-standard row is open', () => {
    expect(actualRequest(emptyActual())).toBeUndefined()
    expect(actualRequest({ pieces: ' ', worked: '', off: [] })).toBeUndefined()
  })

  it('sends a blank or a typed word as null, never as 0, once any field is filled or a row is open', () => {
    expect(actualRequest({ pieces: '350', worked: '', off: ['5', 'x'] })).toEqual({ pieces_made: 350, minutes_worked: null, off_standard_min: [5, null] })
    expect(actualRequest({ pieces: '', worked: '', off: [''] })).toEqual({ pieces_made: null, minutes_worked: null, off_standard_min: [null] })
  })
})

describe('the words for the target and a refused actual result', () => {
  it('says the line is short, with the gap per shift and per hour, in each language', () => {
    expect(targetText(balance.capacity.line!, t('en'), 'en')).toBe('The line\'s forecast is 1396.36 pieces a shift (145.45 an hour) against a demand of 1588 (165.42 an hour): short by 191.64 pieces a shift, 19.96 an hour. It covers 87.93% of the demand.')
    expect(targetText(balance.capacity.line!, t('es'), 'es')).toBe('El pronóstico de la línea es de 1396,36 piezas por turno (145,45 por hora) frente a una demanda de 1588 (165,42 por hora): faltan 191,64 piezas por turno, 19,96 por hora. Cubre el 87,93% de la demanda.')
    const met = { ...balance.capacity.line!, short: false, covers_pct: '133.33' }
    expect(targetText(met, t('en'), 'en')).toContain('It covers 133.33% of the demand.')
    expect(targetText(met, t('en'), 'en')).not.toContain('short by')
  })

  it('names the input or the off-standard item, in each language', () => {
    const worked: ActualProblem = { input: 'minutes_worked', index: null, reason: 'not_positive' }
    expect(actualProblemText(worked, t('en'), 'en')).toBe('Minutes worked, all operators together: must be more than 0.')
    expect(actualProblemText(worked, t('es'), 'es')).toBe('Minutos trabajados, todos los operarios juntos: debe ser mayor que 0.')
    const item: ActualProblem = { input: 'off_standard_min', index: 2, reason: 'blank' }
    expect(actualProblemText(item, t('en'), 'en')).toBe('Off-standard item 2, min: enter a number. A blank is not read as 0.')
    const over: ActualProblem = { input: 'off_standard_min', index: null, reason: 'not_below_worked', total: '500.5', worked: '480' }
    expect(actualProblemText(over, t('es'), 'es')).toBe('Los minutos fuera de estándar suman 500,5, que no es menos que los 480 minutos trabajados, así que no quedarían minutos en estándar.')
  })

  it('has a wording for every problem the backend can name', () => {
    for (const locale of ['en', 'es'] as const) {
      for (const reason of ['blank', 'not_a_number', 'negative', 'not_positive', 'too_large', 'not_below_worked'])
        expect(i18n.global.te(`capacity.actual.problem.${reason}`, locale), `${locale} ${reason}`).toBe(true)
      for (const input of ['pieces_made', 'minutes_worked', 'off_standard_min'])
        expect(i18n.global.te(`capacity.actual.field.${input}`, locale), `${locale} ${input}`).toBe(true)
    }
  })
})

describe('the math view', () => {
  it('writes every formula with each group bracketed, split into named steps, with the backend\'s figures', () => {
    const steps = capacityMath(balance, t('en'), words)
    expect(steps.map(step => [step.title, step.result])).toEqual([
      ['Each station\'s output', '2 stations with time to work'],
      ['Output from the slowest station', 'Station 2: 181.82 an hour, 1745.45 a shift'],
      ['Theoretical output and balance efficiency', '95.45%'],
      ['Forecast at planned efficiency', '145.45 an hour, 1396.36 a shift'],
      ['Pieces per operator', '90.91 an hour, 872.73 a shift'],
      ['Against the demand', 'short: covers 87.93%'],
      ['Line efficiency from an actual result', '56.15% on standard, 54.69% global'],
    ])
    const all = steps.flatMap(step => step.formulas.map(f => [asText(f.formula), asText(f.values)]))
    expect(all).toEqual([
      ['Output per hour, station 1 = ((60) ÷ (Station 1 time for its operator, min))', '= ((60) ÷ (0.3)) = 200'],
      ['Output per hour, station 2 = ((60) ÷ (Station 2 time for its operator, min))', '= ((60) ÷ (0.33)) = 181.82'],
      ['Line output per hour = smaller of ((Output per hour, station 1), (Output per hour, station 2))', '= smaller of ((200), (181.82)) = 181.82'],
      ['Line output per shift = ((Line output per hour) × ((Available time, min) ÷ (60)))', '= ((181.82) × ((576) ÷ (60))) = 1745.45'],
      ['Theoretical output per hour = (((60) × (Operators)) ÷ (Labour content per piece, min))', '= (((60) × (2)) ÷ (0.63)) = 190.48'],
      ['Balance efficiency, % = (((Line output per hour) ÷ (Theoretical output per hour)) × (100))', '= (((181.82) ÷ (190.48)) × (100)) = 95.45'],
      ['Forecast per hour = ((Line output per hour) × (Planned efficiency, as a decimal))', '= ((181.82) × (0.8)) = 145.45'],
      ['Forecast per shift = ((Forecast per hour) × ((Available time, min) ÷ (60)))', '= ((145.45) × ((576) ÷ (60))) = 1396.36'],
      ['Pieces per operator per hour = ((Line output per hour) ÷ (Operators))', '= ((181.82) ÷ (2)) = 90.91'],
      ['Pieces per operator per shift = ((Line output per shift) ÷ (Operators))', '= ((1745.45) ÷ (2)) = 872.73'],
      ['Demand per hour = (((Demand, pieces) × (60)) ÷ (Available time, min))', '= (((1588) × (60)) ÷ (576)) = 165.42'],
      ['Covers, % of demand = (((Forecast per shift) ÷ (Demand, pieces)) × (100))', '= (((1396.36) ÷ (1588)) × (100)) = 87.93'],
      ['Gap per hour = ((Demand per hour) − (Forecast per hour))', '= ((165.42) − (145.45)) = 19.96'],
      ['Gap per shift = ((Demand, pieces) − (Forecast per shift))', '= ((1588) − (1396.36)) = 191.64'],
      ['Off-standard minutes = ((Off-standard item 1, min) + (Off-standard item 2, min))', '= ((10) + (20)) = 30'],
      ['Earned minutes = ((Pieces made) × (Labour content per piece, min))', '= ((1000) × (0.63)) = 630'],
      ['On-standard minutes = ((Minutes worked, all operators together) − (Off-standard minutes))', '= ((1152) − (30)) = 1122'],
      ['On-standard efficiency, % = (((Earned minutes) ÷ (On-standard minutes)) × (100))', '= (((630) ÷ (1122)) × (100)) = 56.15'],
      ['Global efficiency, % = (((Earned minutes) ÷ (Minutes worked, all operators together)) × (100))', '= (((630) ÷ (1152)) × (100)) = 54.69'],
      ['Efficiency over the scenario\'s available time, % = (((Earned minutes) ÷ (((Operators) × (Hours available)) × (60))) × (100))', '= (((630) ÷ (((2) × (9.6)) × (60))) × (100)) = 54.69'],
    ])
  })

  it('sums a station\'s parallel operators, each 60 ÷ that operator\'s time', () => {
    // K-11: two operators at a station of 0.823 min, 2 × 60 ÷ 0.823 = 145.81 an hour (the backend's figure).
    const two = { ...balance.capacity.stations[0]!, operators: [{ name: 'Ana', operator_min: '0.823' }, { name: 'Luis', operator_min: '0.823' }], people: 2, cycle_min: '0.4115', per_hour: '145.81' }
    const parallel: Balance = { ...balance, capacity: { ...balance.capacity, stations: [two, balance.capacity.stations[1]!] } }
    const [first] = capacityMath(parallel, t('en'), words)[0]!.formulas
    expect([asText(first!.formula), asText(first!.values)]).toEqual([
      'Output per hour, station 1 = (((60) ÷ (Station 1 time for Ana, min)) + ((60) ÷ (Station 1 time for Luis, min)))',
      '= (((60) ÷ (0.823)) + ((60) ÷ (0.823))) = 145.81',
    ])
  })

  it('leaves out the gap when the line meets the demand, and the line figures when no station has time', () => {
    const met: Balance = { ...balance, capacity: { ...balance.capacity, line: { ...balance.capacity.line!, short: false, gap_per_hour: '0', gap_per_shift: '0' }, actual: null } }
    const names = capacityMath(met, t('en'), words).flatMap(step => step.formulas.map(f => asText(f.formula).split(' = ')[0]))
    expect(names).not.toContain('Gap per hour')
    expect(names).not.toContain('Earned minutes')
    const none: Balance = { ...balance, capacity: { ...balance.capacity, stations: balance.capacity.stations.map(s => ({ ...s, per_hour: null, forecast_per_hour: null, forecast_per_shift: null })), line: null, reason: 'no_station_time', actual: null } }
    expect(capacityMath(none, t('en'), words)).toEqual([])
  })
})

async function settle(ms = 0) {
  await new Promise(resolve => setTimeout(resolve, ms))
  for (let i = 0; i < 5; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

function type(input: HTMLInputElement, value: string) {
  input.value = value
  input.dispatchEvent(new Event('input'))
}

describe('the capacity part of the stations screen', () => {
  it('shows the backend\'s capacity, sends the actual result with the stations and words a refusal by name', async () => {
    const sent: { path: string, body: { actual?: unknown } }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body))
      sent.push({ path, body })
      if (body.actual?.minutes_worked === 0)
        return new Response(JSON.stringify({ actual_refused: [{ input: 'minutes_worked', index: null, reason: 'not_positive' }] }), { status: 422 })
      return new Response(JSON.stringify({ ...balance, capacity: { ...balance.capacity, actual: body.actual ? balance.capacity.actual : null } }), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'k-14', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle(250)

    // With no field filled in, no actual result goes, and the panel shows the backend's figures.
    expect(sent.every(item => item.body.actual === undefined)).toBe(true)
    const text = (id: string) => host.querySelector(`[data-testid="${id}"]`)!.textContent!.trim()
    expect(text('capacity-bottleneck')).toBe('Station 2 (Luis; people: 1): cycle 0.33 min')
    expect(text('capacity-output')).toBe('181.82 pieces an hour; 1745.45 a shift of 576 min')
    expect(text('capacity-forecast')).toBe('145.45 pieces an hour; 1396.36 a shift of 576 min')
    expect(text('capacity-theoretical')).toBe('190.48 pieces an hour')
    expect(text('capacity-balance')).toBe('95.45%')
    expect(text('capacity-per-operator')).toBe('90.91 pieces an hour; 872.73 a shift of 576 min')
    expect(host.querySelector('[data-testid="capacity-target"]')!.getAttribute('role')).toBe('alert')
    expect(text('capacity-target')).toContain('short by 191.64 pieces a shift, 19.96 an hour')
    expect([...host.querySelectorAll('[data-testid="capacity-station"]')].map(row => [...row.querySelectorAll('td')].map(td => td.textContent))).toEqual([
      ['1', '1', '0.3', '200', '160', '1536'],
      ['2', '1', '0.33', '181.82', '145.45', '1396.36'],
    ])
    expect(host.querySelector('[data-testid="actual-figures"]')).toBeNull()

    // An actual result, with two off-standard items: sent with the stations once the typing pauses.
    const form = host.querySelector('[data-testid="actual-form"]')!
    const [pieces, worked] = [...form.querySelectorAll<HTMLInputElement>('input[type="number"]')]
    type(pieces!, '1000')
    type(worked!, '1152')
    host.querySelector<HTMLButtonElement>('[data-testid="add-off-standard"]')!.click()
    await settle()
    host.querySelector<HTMLButtonElement>('[data-testid="add-off-standard"]')!.click()
    await settle()
    const items = [...host.querySelectorAll<HTMLInputElement>('[data-testid="off-standard-row"] input')]
    type(items[0]!, '10')
    type(items[1]!, '20')
    await settle(250)
    expect(sent.at(-1)!.path).toBe('/api/balance/stations')
    expect(sent.at(-1)!.body.actual).toEqual({ pieces_made: 1000, minutes_worked: 1152, off_standard_min: [10, 20] })
    expect(text('actual-earned')).toBe('630 min')
    expect(text('actual-on-standard')).toBe('56.15%')
    expect(text('actual-global')).toBe('54.69%')
    expect(text('actual-scenario')).toBe('54.69%')

    // Minutes worked of 0: the backend refuses it, named; the figures stay those of the last result it took.
    type(worked!, '0')
    await settle(250)
    expect(sent.at(-1)!.body.actual).toEqual({ pieces_made: 1000, minutes_worked: 0, off_standard_min: [10, 20] })
    expect(text('actual-refusal')).toContain('Minutes worked, all operators together: must be more than 0.')
    expect(text('actual-global')).toBe('54.69%')
    expect(host.querySelector('[data-testid="balance-failure"]')).toBeNull()

    // An off-standard row removed goes out of the request.
    type(worked!, '1152')
    host.querySelector<HTMLButtonElement>('[data-testid="off-standard-row"] button')!.click()
    await settle(250)
    expect(sent.at(-1)!.body.actual).toEqual({ pieces_made: 1000, minutes_worked: 1152, off_standard_min: [20] })
    expect(host.querySelector('[data-testid="actual-refusal"]')).toBeNull()
  })
})
