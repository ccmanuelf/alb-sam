import type { TaktResult } from '@/lib/api'
import { describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import { axisTop } from '@/lib/axis'
import { asText, englishWords, formula, multiply, quantity } from '@/lib/formula'
import { chartMarks, mathSteps, minutes, percent, problemText, readInput, scenario } from '@/lib/takt'
import en from '@/locales/en.json'
import es from '@/locales/es.json'

// The takt screen's display logic, on the backend's answers for SPEC.md's known answers (backend/tests/test_takt.py
// asserts the same answers through HTTP). Every figure shown is the backend's; these tests check how it is worded.

const i18n = createI18n({ legacy: false, locale: 'en', messages: { en, es } })
const t = (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {})
const tEs = (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale: 'es' })

const decimals = { available_min: 2, takt_min: 2, efficiency: 4, target_cycle_min: 2, pitch_min: 2 }
// Shift 480, break 40, downtime 0, demand 85, efficiency 85%: available 440, takt 5.18 (SPEC known answer).
const shift480: TaktResult = {
  inputs: { shift_min: 480, breaks_min: 40, downtime_min: 0, demand_pieces: 85, efficiency_pct: 85, bundle_pieces: 12, packout_pieces: null },
  available_min: 440,
  takt_min: 5.18,
  efficiency: 0.85,
  target_cycle_min: 4.4,
  pitch_min: null,
  decimals,
  exact: { available_min: '440', takt_min: '88/17', efficiency: '17/20', target_cycle_min: '22/5' },
}
// Takt 60 s at 80%: target 48 s, here in minutes (SPEC known answer).
const takt1: TaktResult = {
  inputs: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 80, bundle_pieces: 12, packout_pieces: null },
  available_min: 60,
  takt_min: 1,
  efficiency: 0.8,
  target_cycle_min: 0.8,
  pitch_min: null,
  decimals,
  exact: { available_min: '60', takt_min: '1', efficiency: '4/5', target_cycle_min: '4/5' },
}

describe('what the page sends', () => {
  it('sends a blank, or anything that is not a number, as null, never as 0', () => {
    expect(readInput('')).toBeNull()
    expect(readInput('   ')).toBeNull()
    expect(readInput(undefined)).toBeNull()
    expect(readInput(Number.NaN)).toBeNull()
    expect(readInput('abc')).toBeNull()
    expect(readInput(0)).toBe(0)
    expect(readInput('0')).toBe(0)
    expect(readInput('480')).toBe(480)
  })

  it('sends every field, a blank one included', () => {
    expect(scenario({ shift_min: 480, breaks_min: '', downtime_min: 0, demand_pieces: '85', efficiency_pct: 85, bundle_pieces: '12', packout_pieces: '' })).toEqual({
      shift_min: 480,
      breaks_min: null,
      downtime_min: 0,
      demand_pieces: 85,
      efficiency_pct: 85,
      bundle_pieces: 12,
      packout_pieces: null,
    })
  })
})

describe('the math view', () => {
  it('shows each step with named variables, every group bracketed, then the backend\'s numbers', () => {
    const steps = mathSteps(shift480, t, 'en', englishWords)
    expect(steps.map(step => [step.title, step.result])).toEqual([
      ['Available time', '440.00 min'],
      ['Takt', '5.18 min'],
      ['Planned efficiency as a decimal', '0.85'],
      ['Target cycle line', '4.40 min'],
    ])
    expect(steps.map(step => asText(step.formula.formula))).toEqual([
      'Available time, min = (((Shift, min) − (Breaks, min)) − (Planned downtime, min))',
      'Takt, min = ((Available time, min) ÷ (Demand, pieces))',
      'Planned efficiency, as a decimal = ((Planned efficiency, %) ÷ (100))',
      'Target cycle, min = ((Takt, min) × (Planned efficiency, as a decimal))',
    ])
    expect(steps.map(step => asText(step.formula.values))).toEqual([
      '= (((480) − (40)) − (0)) = 440',
      '= ((440) ÷ (85)) = 5.18',
      '= ((85) ÷ (100)) = 0.85',
      '= ((5.18) × (0.85)) = 4.4',
    ])
  })

  it('shows the backend\'s result, not one of its own', () => {
    // A made-up answer the formulas would not give: the view must show it as it came, so it can never disagree with
    // the answer card and the chart.
    const steps = mathSteps({ ...shift480, takt_min: 9.99 }, t, 'en', englishWords)
    expect(asText(steps[1]!.formula.values)).toBe('= ((440) ÷ (85)) = 9.99')
    expect(asText(steps[3]!.formula.values)).toBe('= ((9.99) × (0.85)) = 4.4')
  })

  it('can be redone by hand from the numbers it shows, for each known answer', () => {
    // True of these known answers. Each shown figure is rounded from its exact value (backend/app/takt.py), never from
    // another shown figure, so in another scenario a chain redone by hand can differ in its last place.
    for (const result of [shift480, takt1]) {
      const target = formula('Target', multiply(quantity('Takt', result.takt_min, 2), quantity('Efficiency', result.efficiency, 4)), 2)
      expect(target.result.value).toBe(result.target_cycle_min)
    }
    expect(asText(mathSteps(takt1, t, 'en', englishWords)[3]!.formula.values)).toBe('= ((1) × (0.8)) = 0.8')
  })

  it('reads in Spanish', () => {
    const steps = mathSteps(shift480, tEs, 'es', englishWords)
    expect(asText(steps[1]!.formula.formula)).toBe('Takt, min = ((Tiempo disponible, min) ÷ (Demanda, piezas))')
    expect(steps[1]!.result).toBe('5,18 min')
  })
})

describe('the chart', () => {
  it('labels the takt line, the target cycle line and the band between them as planned losses, not spare time', () => {
    const marks = chartMarks(shift480, t, 'en')
    expect(marks.lines).toEqual([
      { label: 'Takt 5.18 min', value: 5.18, style: 'dashed', labelSide: 'above' },
      { label: 'Target cycle 4.40 min', value: 4.4, style: 'solid', labelSide: 'below' },
    ])
    expect(marks.band).toEqual({ from: 4.4, to: 5.18, label: 'Planned losses, not spare time' })
    expect(marks.ariaLabel).toContain('planned losses, not spare time')
  })

  it('gives the value axis a round top with room over the highest line', () => {
    expect(axisTop([5.18, 4.4])).toBe(6)
    expect(axisTop([2, 1.7])).toBe(2.5)
    expect(axisTop([1, 0.8])).toBe(1.5)
    expect(axisTop([9])).toBe(15)
    expect(axisTop([0.13])).toBe(0.15)
    expect(axisTop([])).toBe(1)
  })
})

describe('a refused scenario', () => {
  it('names the input at fault in each line', () => {
    expect(problemText({ input: 'demand_pieces', reason: 'not_positive' }, t, 'en')).toBe('Demand, pieces: must be more than 0.')
    expect(problemText({ input: 'shift_min', reason: 'blank' }, t, 'en')).toBe('Shift, min: enter a number. A blank is not read as 0.')
    expect(problemText({ input: 'breaks_min', reason: 'negative' }, t, 'en')).toBe('Breaks, min: cannot be below 0.')
    expect(problemText({ input: 'available_min', reason: 'not_positive', value: -20 }, t, 'en'))
      .toBe('Shift minus breaks minus planned downtime leaves -20.00 min. Available time must be more than 0.')
    expect(problemText({ input: 'takt_min', reason: 'too_small' }, t, 'en')).toMatch(/^Takt comes out under 0.01 min/)
  })

  it('says plainly why the planned efficiency must sit above 0 and at most 100 (SPEC D3)', () => {
    expect(problemText({ input: 'efficiency_pct', reason: 'over_100' }, t, 'en')).toBe('Planned efficiency, %: cannot be over 100, because the target line would then sit above takt and the band between them would no longer be planned losses.')
    expect(problemText({ input: 'efficiency_pct', reason: 'not_positive' }, t, 'en')).toBe('Planned efficiency, %: must be more than 0, because at 0 or less the target line would sit at or below 0 min, with no line to size people to.')
    expect(problemText({ input: 'efficiency_pct', reason: 'over_100' }, tEs, 'es')).toBe('Eficiencia planeada, %: no puede pasar de 100, porque la línea objetivo quedaría arriba del takt y la franja entre ambas ya no serían pérdidas planeadas.')
    expect(problemText({ input: 'efficiency_pct', reason: 'not_positive' }, tEs, 'es')).toBe('Eficiencia planeada, %: debe ser mayor que 0, porque en 0 o menos la línea objetivo quedaría en 0 min o por debajo, sin una línea con la cual dimensionar al personal.')
  })

  it('says plainly why a result too small to show is refused', () => {
    expect(problemText({ input: 'takt_min', reason: 'too_small' }, t, 'en')).toBe('Takt comes out under 0.01 min, too small to show at two decimals, so check the demand and the available time.')
    expect(problemText({ input: 'target_cycle_min', reason: 'too_small' }, tEs, 'es')).toBe('El ciclo objetivo sale por debajo de 0,01 min, demasiado pequeño para mostrarse con dos decimales, así que revise la eficiencia planeada.')
  })

  it('names a value too large to keep its decimals, an input or takt, with the backend\'s bound', () => {
    expect(problemText({ input: 'shift_min', reason: 'too_large', limit: 1e13 }, t, 'en')).toBe('Shift, min: must be under 10,000,000,000,000, because a larger figure cannot keep its two decimals.')
    expect(problemText({ input: 'takt_min', reason: 'too_large', limit: 1e13 }, t, 'en')).toBe('Takt comes out at 10,000,000,000,000 min or more, too large to keep its two decimals, so check the demand.')
    expect(problemText({ input: 'shift_min', reason: 'too_large', limit: 1e13 }, tEs, 'es')).toMatch(/^Turno, min: debe ser menor que 10.000.000.000.000, porque una cifra mayor no puede conservar sus dos decimales\.$/)
    expect(problemText({ input: 'takt_min', reason: 'too_large', limit: 1e13 }, tEs, 'es')).toMatch(/^El takt sale en 10.000.000.000.000 min o más, demasiado grande/)
  })

  it('names it in Spanish too', () => {
    expect(problemText({ input: 'demand_pieces', reason: 'not_positive' }, tEs, 'es')).toBe('Demanda, piezas: debe ser mayor que 0.')
  })
})

describe('the planned efficiency shown', () => {
  it('is the efficiency the backend used, not the typed value', () => {
    // The backend's answer for 85.555% typed: the efficiency it rounded to 4 decimals and worked with is 0.8556.
    expect(percent(0.8556, 'en')).toBe('85.56')
    expect(percent(0.8556, 'es')).toBe('85,56')
    expect(percent(shift480.efficiency, 'en')).toBe('85')
    expect(percent(takt1.efficiency, 'en')).toBe('80')
  })
})

describe('minutes', () => {
  it('show two decimals, as SPEC.md\'s known answers give them', () => {
    expect(minutes(2, 'en')).toBe('2.00')
    expect(minutes(5.18, 'es')).toBe('5,18')
  })
})
