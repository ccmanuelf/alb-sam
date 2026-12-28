import type { App } from 'vue'
import type { Balance, SkillProblem } from '@/lib/api'
import type { OperatorRow } from '@/lib/staffing'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { stackedChart } from '@/lib/balance'
import { asText } from '@/lib/formula'
import { clearedText, clearGrade, droppedText, skillProblemText, skillRequest, staffed, staffingMath, withoutDropped } from '@/lib/staffing'
import StationBalance from '@/screens/StationBalance.vue'
import { setSession } from '@/lib/session'
import { sessionAs } from './sessionFixture'

// The stations screen offers its hand moves by the session's role (lib/session.ts): a Creator here, who may move steps
// by hand and may not see rates, so no cost view asks for any.
beforeEach(() => setSession(sessionAs('creator')))
afterEach(() => setSession(null))

// Skill, crews and machines on the page (SPEC S6, D6): what it keeps and sends, how it words the backend's refusals,
// and the math view it builds from the backend's figures. The balance below is the backend's answer for a made-up
// two-station line (backend/tests/test_staffing.py works the same rules through the real backend): Ana at 90% on
// station 1, S10 at grade B; K-06's machine figures on the Lockstitch row. The round trip to the real API is checked
// in tests/e2e/staffing.spec.ts.

vi.mock('echarts/core', () => ({
  use: () => {},
  init: () => ({ setOption: () => {}, dispose: () => {}, resize: () => {}, containPixel: () => true, convertFromPixel: (_f: unknown, p: number[]) => p, getZr: () => ({ on: () => {}, setCursorStyle: () => {} }) }),
}))
vi.mock('echarts/charts', () => ({ BarChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, LegendComponent: {}, MarkAreaComponent: {}, MarkLineComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

const balance: Balance = {
  sequence: { key: 'line', version: 1 },
  takt: {
    inputs: { shift_min: 480, breaks_min: 0, downtime_min: 0, demand_pieces: 400, efficiency_pct: 65, bundle_pieces: 12, packout_pieces: null },
    available_min: 480,
    takt_min: 1.2,
    efficiency: 0.65,
    target_cycle_min: 0.78,
    pitch_min: null,
    decimals: { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 },
    exact: { available_min: '480', takt_min: '6/5', efficiency: '13/20', target_cycle_min: '39/50' },
  },
  settings: { personal_fatigue_percent: 0, machine_delay_percent: 0 },
  steps: [
    { op_id: 'S10', step: 10, operation: 'Join', kind: 'machine_held', basic_time_min: 0.6, time_basis: 'per_piece', allowed_min: '0.6', bundle_allowed_min: null, weight_min: '0.75', rank: 1, crew_size: 2, machine_tool: 'Lockstitch', machine_run_min: '1.25' },
    { op_id: 'S20', step: 20, operation: 'Trim', kind: 'manual', basic_time_min: 0.15, time_basis: 'per_piece', allowed_min: '0.15', bundle_allowed_min: null, weight_min: '0.15', rank: 2, crew_size: 1, machine_tool: null, machine_run_min: '0' },
  ],
  stations: [
    { number: 1, op_ids: ['S10', 'S20'], allowed_min: '0.75', operators: [{ name: 'Ana', rate_pct: '90', operator_min: '1.17', operator_min_value: 7 / 6, steps_operator: [{ op_id: 'S10', grade: 'B', pct: '60', operator_min: '1', operator_min_value: 1 }, { op_id: 'S20', grade: null, pct: '90', operator_min: '0.17', operator_min_value: 1 / 6 }] }], cycle_min: '1.17', cycle_min_value: 7 / 6, steps_cycle: [{ op_id: 'S10', cycle_min: '1', cycle_min_value: 1 }, { op_id: 'S20', cycle_min: '0.17', cycle_min_value: 1 / 6 }], over_target: true, over_by_min: '0.37', waiting_min: '0', waiting_min_value: 0, people: 2, machine_tools: ['Lockstitch'] },
  ],
  flags: [{ reason: 'station_past_target', station: 1, cycle_min: '1.17', over_by_min: '0.37' }],
  bundle_pieces: 12,
  moved: null,
  people_total: 2,
  machines: [{ machine_tool: 'Lockstitch', op_ids: ['S10'], allowed_min: '6', run_min: '1.25', piece_min: '7.25', needed: '9.29', whole: 10 }],
  machine_inputs: { demand_pieces: '400', available_min: '480', efficiency: '0.65' },
  grades: [{ name: 'A', pct: 100 }, { name: 'B', pct: 60 }, { name: 'C', pct: 40 }],
  operators: [{ name: 'Ana', rate_pct: 90, station: 1, grades: { S10: 'B' } }],
  grades_dropped: [],
  capacity: {
    stations: [{ number: 1, operators: [{ name: 'Ana', operator_min: '1.17' }], people: 2, cycle_min: '1.17', per_hour: '102.86', forecast_per_hour: '66.86', forecast_per_shift: '534.86' }],
    line: { bottleneck: 1, bottleneck_operators: ['Ana'], bottleneck_cycle_min: '1.17', bottleneck_people: 2, per_hour: '102.86', per_shift: '822.86', theoretical_per_hour: '160', balance_efficiency_pct: '64.29', forecast_per_hour: '66.86', forecast_per_shift: '534.86', per_operator_per_hour: '51.43', per_operator_per_shift: '411.43', demand_per_hour: '50', demand_per_shift: '400', covers_pct: '133.71', short: false, gap_per_hour: '0', gap_per_shift: '0' },
    reason: null,
    inputs: { available_min: '480', hours: '8', efficiency: '0.65', demand_pieces: '400', operators: 2, labour_min: '1.35' },
    actual: null,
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

describe('what the page sends', () => {
  it('sends a blank or a typed word as null, never as 0, and the rest as numbers', () => {
    const sent = skillRequest([{ name: 'A', pct: '100' }, { name: 'B', pct: '' }], [{ name: 'Ana', rate: 'x', station: 1, grades: { S10: 'A' } }])
    expect(sent).toEqual({ grades: [{ name: 'A', pct: 100 }, { name: 'B', pct: null }], operators: [{ name: 'Ana', rate_pct: null, station: 1, grades: { S10: 'A' } }] })
  })
})

describe('staffing the stations after they change', () => {
  const name = (n: number) => `Operator ${n}`

  it('gives each station with no operator one: first one left with no station, then a new one at 100%', () => {
    const rows: OperatorRow[] = [{ name: 'Ana', rate: 90, station: 1, grades: {} }, { name: 'Luis', rate: 80, station: 2, grades: { S20: 'B' } }]
    // Luis's station was dropped by a move (the backend answers null for it); there are now three stations.
    const next = staffed(rows, rows, [{ name: 'Ana', rate_pct: 90, station: 1, grades: {} }, { name: 'Luis', rate_pct: 80, station: null, grades: {} }], 3, name)
    expect(next.map(row => [row.name, row.rate, row.station])).toEqual([['Ana', 90, 1], ['Luis', 80, 2], ['Operator 1', 100, 3]])
    expect(next[1]!.grades).toEqual({ S20: 'B' })
  })

  it('skips a number another operator\'s name already uses, and changes nothing when every station has one', () => {
    const rows = [{ name: 'Operator 1', rate: 100, station: 2, grades: {} }]
    expect(staffed(rows, rows, [{ name: 'Operator 1', rate_pct: 100, station: 2, grades: {} }], 2, name).map(row => [row.name, row.station])).toEqual([['Operator 1', 2], ['Operator 2', 1]])
    const full = staffed(rows, rows, [{ name: 'Operator 1', rate_pct: 100, station: 1, grades: {} }], 1, name)
    expect(full.map(row => [row.name, row.station])).toEqual([['Operator 1', 1]])
  })

  it('matches each answer to the row that was sent, not to the row now at its place, after an add or a remove', () => {
    const ana: OperatorRow = { name: 'Ana', rate: 100, station: 1, grades: {} }
    const luis: OperatorRow = { name: 'Luis', rate: 100, station: 2, grades: {} }
    const eva: OperatorRow = { name: 'Eva', rate: 100, station: 3, grades: {} }
    const sent = [ana, luis, eva]
    // The move went out with Ana, Luis and Eva; the backend moved Luis to 3 and Eva to 2.
    const answered = [{ name: 'Ana', rate_pct: 100, station: 1, grades: {} }, { name: 'Luis', rate_pct: 100, station: 3, grades: {} }, { name: 'Eva', rate_pct: 100, station: 2, grades: {} }]
    // While it was out, Ana was removed and a new row added at the top.
    const added: OperatorRow = { name: 'Operator 9', rate: 100, station: null, grades: {} }
    const next = staffed([added, luis, eva], sent, answered, 3, name)
    expect(next.map(row => [row.name, row.station])).toEqual([['Operator 9', 1], ['Luis', 3], ['Eva', 2]])
    // A row edited into a new object while the request was out is matched by its name.
    const moved = staffed([ana, { ...luis }, eva], sent, answered, 3, name)
    expect(moved.map(row => [row.name, row.station])).toEqual([['Ana', 1], ['Luis', 3], ['Eva', 2]])
  })
})

describe('grades that no longer apply', () => {
  it('takes off a row the grade the backend dropped, and says so in plain words', () => {
    const rows: OperatorRow[] = [{ name: 'Ana', rate: 100, station: 1, grades: { X: 'A', Y: 'B' } }, { name: 'Luis', rate: 100, station: 2, grades: { Y: 'C' } }]
    const dropped = [{ operator: 'Ana', op_id: 'Y', grade: 'B' }]
    expect(withoutDropped(rows, dropped).map(row => row.grades)).toEqual([{ X: 'A' }, { Y: 'C' }])
    expect(droppedText(dropped, t('en'))).toEqual(['Ana\'s grade B on Y was dropped: the step is no longer in Ana\'s station.'])
    expect(droppedText(dropped, t('es'))).toEqual(['Se quitó el grado B de Ana en Y: el paso ya no está en la estación de Ana.'])
  })

  it('clears the marks of a grade renamed or removed, unless another row of the list keeps its name', () => {
    const rows: OperatorRow[] = [{ name: 'Ana', rate: 100, station: 1, grades: { X: 'B', Y: 'A' } }, { name: 'Luis', rate: 100, station: 2, grades: { Z: 'B' } }]
    const { rows: next, cleared } = clearGrade(rows, [{ name: 'A', pct: 100 }, { name: 'Bee', pct: 60 }], 'B')
    expect(next.map(row => row.grades)).toEqual([{ Y: 'A' }, {}])
    expect(cleared).toEqual([{ name: 'Ana', step: 'X' }, { name: 'Luis', step: 'Z' }])
    expect(clearedText('B', cleared, t('en'))).toBe('Grade B was renamed or removed, so the marks that used it were cleared: Ana on X, Luis on Z.')
    expect(clearedText('B', cleared, t('es'))).toBe('El grado B se renombró o se quitó, así que se quitaron las marcas que lo usaban: Ana en X, Luis en Z.')
    const kept = clearGrade(rows, [{ name: 'B', pct: 60 }], 'B')
    expect(kept).toEqual({ rows, cleared: [] })
  })
})

describe('the words for a refused rate, grade or name', () => {
  it('names the operator or grade, in each language', () => {
    const rate: SkillProblem = { field: 'operator', index: 1, name: 'Ana', input: 'rate_pct', reason: 'over_200' }
    expect(skillProblemText(rate, t('en'))).toBe('Ana: the rate cannot be over 200%.')
    expect(skillProblemText(rate, t('es'))).toBe('Ana: el ritmo no puede pasar de 200%.')
    const grade: SkillProblem = { field: 'operator', index: 1, name: 'Ana', input: 'grade', reason: 'grade_not_in_list', op_id: 'S10', grade: 'D' }
    expect(skillProblemText(grade, t('en'))).toBe('Ana: grade D on S10 is not in the grade list.')
    const blank: SkillProblem = { field: 'grade', index: 2, name: null, input: 'name', reason: 'blank' }
    expect(skillProblemText(blank, t('en'))).toBe('Grade row 2: enter a name.')
  })

  it('has a wording for every problem the backend can name', () => {
    const reasons = {
      operator: { name: ['blank', 'not_text', 'too_long', 'repeated'], rate_pct: ['blank', 'not_a_number', 'not_positive', 'over_200'], grade: ['grade_not_in_list', 'not_a_step'] },
      grade: { name: ['blank', 'not_text', 'too_long', 'repeated'], pct: ['blank', 'not_a_number', 'not_positive', 'over_200'] },
    }
    for (const locale of ['en', 'es'] as const) {
      for (const [field, inputs] of Object.entries(reasons)) {
        for (const [input, list] of Object.entries(inputs)) {
          for (const reason of list)
            expect(i18n.global.te(`staffing.problem.${field}.${input}.${reason}`, locale), `${locale} ${field}.${input}.${reason}`).toBe(true)
        }
      }
    }
  })
})

describe('the chart and the math view', () => {
  it('stacks each step at its part of the station\'s cycle, drawn from the backend\'s number, the rounded text for labels', () => {
    const chart = stackedChart(balance, t('en'), 'en')
    expect(chart.series.map(series => series.data)).toEqual([[1], [1 / 6]])
    expect(chart.series.map(series => series.texts)).toEqual([['1'], ['0.17']])
  })

  it('never draws a station flagged past the target at or under the line, though its rounded texts add up to it', () => {
    // Four steps of 0.184 at 90% (backend/tests/test_staffing.py): each 0.20444…, rounded to 0.20; the station is
    // 0.8177…, past the 0.80 target, though the rounded texts add up to 0.80.
    const each = 0.184 / 0.9
    const line = (op_id: string) => ({ op_id, cycle_min: '0.20', cycle_min_value: each })
    const past: Balance = {
      ...balance,
      takt: { ...balance.takt, target_cycle_min: 0.8 },
      stations: [{ ...balance.stations[0]!, op_ids: ['P', 'Q', 'R', 'S'], cycle_min: '0.82', cycle_min_value: 0.736 / 0.9, over_target: true, steps_cycle: [line('P'), line('Q'), line('R'), line('S')] }],
    }
    const chart = stackedChart(past, t('en'), 'en')
    const drawn = chart.series.reduce((sum, series) => sum + (series.data[0] ?? 0), 0)
    expect(drawn).toBeGreaterThan(0.8)
    expect(chart.badIndexes).toEqual([0])
    expect(chart.series.map(series => series.texts[0])).toEqual(['0.20', '0.20', '0.20', '0.20'])
  })

  it('writes every formula with each group bracketed, split into named steps, with the backend\'s figures', () => {
    const steps = staffingMath(balance, t('en'), words)
    expect(steps.map(step => [step.title, step.result])).toEqual([['Station 1', 'cycle 1.17 min, 2 people'], ['Lockstitch', '9.29 needed, 10 whole']])
    expect(steps[0]!.formulas.map(f => [asText(f.formula), asText(f.values)])).toEqual([
      ['S10 time for its operator, min = ((Allowed minutes of S10) ÷ ((Grade B, %) ÷ (100)))', '= ((0.6) ÷ ((60) ÷ (100))) = 1'],
      ['S20 time for its operator, min = ((Allowed minutes of S20) ÷ ((Rate, %) ÷ (100)))', '= ((0.15) ÷ ((90) ÷ (100))) = 0.17'],
      ['Station 1 time for its operator, min = ((S10 time for its operator, min) + (S20 time for its operator, min))', '= ((1) + (0.17)) = 1.17'],
      ['Station 1 people = larger of ((Crew of S10), (Crew of S20))', '= larger of ((2), (1)) = 2'],
    ])
    expect(steps[1]!.formulas.map(f => [asText(f.formula), asText(f.values)])).toEqual([
      ['Machine time per piece, Lockstitch, min = ((Allowed minutes of its steps) + (Run minutes of its steps))', '= ((6) + (1.25)) = 7.25'],
      ['Machines needed, Lockstitch = (((Machine time per piece, Lockstitch, min) × (Demand, pieces)) ÷ ((Available time, min) × (Planned efficiency, as a decimal)))', '= (((7.25) × (400)) ÷ ((480) × (0.65))) = 9.29'],
      ['Whole machines, Lockstitch = round up of ((Machines needed, Lockstitch))', '= round up of ((9.29)) = 10'],
    ])
  })

  it('with parallel operators, shows each one\'s time, the station\'s output and cycle, and its people', () => {
    // Ana at 90% (1.17 min, as above) and Luis at 100% (0.75 min) at station 1: 60 ÷ 1.17 + 60 ÷ 0.75 = 131.43 an
    // hour, cycle 0.46 min (the backend's figures, worked from exact times); people 2 operators × crew 2 = 4.
    const luis = { name: 'Luis', rate_pct: '100', operator_min: '0.75', operator_min_value: 0.75, steps_operator: [{ op_id: 'S10', grade: null, pct: '100', operator_min: '0.6', operator_min_value: 0.6 }, { op_id: 'S20', grade: null, pct: '100', operator_min: '0.15', operator_min_value: 0.15 }] }
    const two: Balance = {
      ...balance,
      stations: [{ ...balance.stations[0]!, operators: [balance.stations[0]!.operators[0]!, luis], cycle_min: '0.46', people: 4 }],
      capacity: { ...balance.capacity, stations: [{ ...balance.capacity.stations[0]!, per_hour: '131.43' }] },
    }
    const [station] = staffingMath(two, t('en'), words)
    expect(station!.result).toBe('cycle 0.46 min, 4 people')
    expect(station!.formulas.map(f => [asText(f.formula), asText(f.values)]).slice(-4)).toEqual([
      ['Output per hour, station 1 = (((60) ÷ (Station 1 time for Ana, min)) + ((60) ÷ (Station 1 time for Luis, min)))', '= (((60) ÷ (1.17)) + ((60) ÷ (0.75))) = 131.43'],
      ['Station 1 cycle, min = ((60) ÷ (Output per hour, station 1))', '= ((60) ÷ (131.43)) = 0.46'],
      ['Station 1 largest crew = larger of ((Crew of S10), (Crew of S20))', '= larger of ((2), (1)) = 2'],
      ['Station 1 people = ((Station 1 operators) × (Station 1 largest crew))', '= ((2) × (2)) = 4'],
    ])
    expect(asText(station!.formulas[0]!.formula)).toBe('S10 time for Ana, min = ((Allowed minutes of S10) ÷ ((Grade B, %) ÷ (100)))')
  })
})

async function settle(ms = 0) {
  await new Promise(resolve => setTimeout(resolve, ms))
  for (let i = 0; i < 5; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

describe('the staffing part of the stations screen', () => {
  it('sends a changed rate and a grade picked on a step, shows the backend\'s figures, and a refusal by name', async () => {
    const sent: { path: string, body: { skill?: { operators: { rate_pct: unknown, grades: unknown }[] } } }[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body))
      sent.push({ path, body })
      if (body.skill?.operators?.[0]?.rate_pct === 0)
        return new Response(JSON.stringify({ skill_refused: [{ field: 'operator', index: 1, name: 'Ana', input: 'rate_pct', reason: 'not_positive' }] }), { status: 422 })
      // The backend echoes the operators sent and names the one at station 1; its figures are the fixture's.
      const operators = body.skill?.operators ?? []
      const first = operators.find((op: { station: number | null }) => op.station === 1)
      const timed = balance.stations[0]!.operators[0]!
      const station = { ...balance.stations[0]!, operators: [{ ...timed, name: first?.name ?? null, rate_pct: String(first?.rate_pct ?? 100) }] }
      return new Response(JSON.stringify({ ...balance, operators, stations: [station] }), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'line', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle(250)

    // The proposal names no operator, so the page staffs station 1 with Operator 1 at 100% and asks again; the
    // backend's figures show beside it.
    expect(sent.map(item => [item.path, item.body.skill])).toEqual([
      ['/api/balance', { operators: [] }],
      ['/api/balance/stations', { grades: balance.grades, operators: [{ name: 'Operator 1', rate_pct: 100, station: 1, grades: {} }] }],
    ])
    expect(host.querySelector('[data-testid="station-operator"]')!.textContent).toBe('Operator 1 at 100%: 1.17 min')
    expect(host.querySelector('[data-testid="station-people"]')!.textContent).toBe('People: 2')
    expect(host.querySelector('[data-testid="people-total"]')!.textContent).toBe('People on the line: 2')
    expect([...host.querySelectorAll('[data-testid="machine-row"] td')].map(td => td.textContent)).toEqual(['Lockstitch', 'S10', '7.25', '9.29', '10'])
    expect(host.querySelector('[data-testid="round-note"]')!.textContent).toBe('A figure whose division does not end is rounded half up to 2 decimals; whole machines and the target-line flag are worked from the exact value.')
    expect([...host.querySelectorAll('[data-testid="step-operator-min"]')].map(td => td.textContent)).toEqual(['1', '0.17'])
    expect([...host.querySelectorAll<HTMLSelectElement>('[data-testid="grade-pick"]')].map(select => select.value)).toEqual(['', ''])
    expect([...host.querySelectorAll<HTMLSelectElement>('[data-testid="grade-pick"]')[0]!.options].map(option => option.textContent)).toEqual(['At the rate', 'A', 'B', 'C'])

    // A grade picked for S20: sent as Operator 1's, on S20, once the typing pauses.
    const pick = host.querySelectorAll<HTMLSelectElement>('[data-testid="grade-pick"]')[1]!
    pick.value = 'C'
    pick.dispatchEvent(new Event('change'))
    await settle(250)
    expect(sent.at(-1)!.path).toBe('/api/balance/stations')
    expect(sent.at(-1)!.body.skill!.operators[0]!.grades).toEqual({ S20: 'C' })

    // A rate of 0: the backend refuses it, named, and the page says the figures are from the last accepted ones.
    const rate = host.querySelector<HTMLInputElement>('[data-testid="operator-row"] input[type="number"]')!
    rate.value = '0'
    rate.dispatchEvent(new Event('input'))
    await settle(250)
    expect(sent.at(-1)!.body.skill!.operators[0]!.rate_pct).toBe(0)
    expect(host.querySelector('[data-testid="skill-refusal"] li')!.textContent).toBe('Ana: the rate must be more than 0%.')
    expect(host.querySelector('[data-testid="station-operator"]')!.textContent).toBe('Operator 1 at 100%: 1.17 min')
  })

  it('adds a parallel operator to a station from its own list, with a time and a grade pick for each operator', async () => {
    const sent: { body: { skill?: { operators: { name: string, station: number | null }[] } } }[] = []
    vi.stubGlobal('fetch', vi.fn(async (_path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body))
      sent.push({ body })
      // The backend times each operator sent for station 1 as the fixture's operator.
      const operators = body.skill?.operators ?? []
      const timed = balance.stations[0]!.operators[0]!
      const at = operators.filter((op: { station: number | null }) => op.station === 1).map((op: { name: string }) => ({ ...timed, name: op.name }))
      return new Response(JSON.stringify({ ...balance, operators, stations: [{ ...balance.stations[0]!, operators: at.length ? at : [timed] }] }), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'line', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle(250)

    const add = host.querySelector<HTMLButtonElement>('[data-testid="add-to-station"]')!
    expect(add.textContent).toBe('Add an operator to station 1')
    add.click()
    await settle(250)
    expect(sent.at(-1)!.body.skill!.operators.map(op => [op.name, op.station])).toEqual([['Operator 1', 1], ['Operator 2', 1]])
    expect([...host.querySelectorAll('[data-testid="station-operator"]')].map(span => span.textContent)).toEqual(['Operator 1 at 90%: 1.17 min', 'Operator 2 at 90%: 1.17 min'])
    expect(host.querySelector('[data-testid="station-cycle"]')!.textContent).toBe('Cycle with 2 operators: 1.17 min')
    expect([...host.querySelectorAll('[data-testid="station"] th')].map(th => th.textContent).slice(4)).toEqual(['Min for Operator 1', 'Grade, Operator 1', 'Min for Operator 2', 'Grade, Operator 2'])
    expect(host.querySelectorAll('[data-testid="grade-pick"]')).toHaveLength(4)
    // A grade picked in Operator 2's column is Operator 2's.
    const pick = host.querySelectorAll<HTMLSelectElement>('[data-testid="grade-pick"]')[1]!
    pick.value = 'B'
    pick.dispatchEvent(new Event('change'))
    await settle(250)
    expect((sent.at(-1)!.body.skill!.operators as unknown as { grades: Record<string, string> }[]).map(op => op.grades)).toEqual([{}, { S10: 'B' }])
  })

  it('takes off a grade the backend dropped and clears the marks of a renamed grade, saying each in plain words', async () => {
    const sent: { body: { skill?: { operators: { grades: Record<string, string> }[] } } }[] = []
    vi.stubGlobal('fetch', vi.fn(async (_path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body))
      sent.push({ body })
      const operators = body.skill?.operators ?? []
      // Made up for this test: the backend answers that S10 is no longer in its operator's station.
      const dropped = operators.flatMap((op: { name: string, grades: Record<string, string> }) => (op.grades.S10 ? [{ operator: op.name, op_id: 'S10', grade: op.grades.S10 }] : []))
      return new Response(JSON.stringify({ ...balance, operators, grades_dropped: dropped }), { status: 200 })
    }))
    i18n.global.locale.value = 'en'
    const host = document.createElement('div')
    document.body.append(host)
    mounted = createApp(StationBalance, { sequence: { key: 'line', version: 1 }, scenario: balance.takt.inputs })
    mounted.use(i18n).mount(host)
    host.querySelector<HTMLButtonElement>('[data-testid="propose"]')!.click()
    await settle(250)

    const picks = () => host.querySelectorAll<HTMLSelectElement>('[data-testid="grade-pick"]')
    picks()[0]!.value = 'B'
    picks()[0]!.dispatchEvent(new Event('change'))
    await settle(250)
    expect(host.querySelector('[data-testid="dropped-note"]')!.textContent).toBe('Operator 1\'s grade B on S10 was dropped: the step is no longer in Operator 1\'s station.')
    await settle(250)
    expect(sent.at(-1)!.body.skill!.operators[0]!.grades).toEqual({})

    picks()[1]!.value = 'C'
    picks()[1]!.dispatchEvent(new Event('change'))
    await settle(250)
    expect(sent.at(-1)!.body.skill!.operators[0]!.grades).toEqual({ S20: 'C' })
    const gradeName = host.querySelectorAll<HTMLInputElement>('[data-testid="grade-row"] input')[4]!
    expect(gradeName.value).toBe('C')
    gradeName.value = 'Cx'
    gradeName.dispatchEvent(new Event('input'))
    await settle(250)
    expect(host.querySelector('[data-testid="grade-note"]')!.textContent).toBe('Grade C was renamed or removed, so the marks that used it were cleared: Operator 1 on S20.')
    expect(sent.at(-1)!.body.skill!.operators[0]!.grades).toEqual({})
  })
})
