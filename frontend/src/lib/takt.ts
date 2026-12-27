import type { TaktInputs, TaktProblem, TaktResult } from '@/lib/api'
import type { Formula, FormulaWords } from '@/lib/formula'
import { divide, formula, multiply, quantity, showNumber, subtract } from '@/lib/formula'

// What the takt screen shows of the backend's answer (backend/app/takt.py). Every figure shown is the backend's: takt,
// the target cycle, the planned efficiency and every result in the math view. The math view's formulas are worked
// here too, to lay them out, but each step's result is then replaced with the backend's, so the math view and the
// answer can never disagree.

/** The fields' names, in the order the page shows them. */
export const FIELDS = ['shift_min', 'breaks_min', 'downtime_min', 'demand_pieces', 'efficiency_pct'] as const

/**
 * The scenario's whole-number counts, shown after the fields: the bundle size, 12 pieces unless changed (SPEC S5, D4),
 * and the pack-out quantity for pitch (the approved build plan's levelling piece, K-26, Lean Lexicon "Pitch"), blank
 * until entered, with no default: pitch is shown only once a pack-out quantity is entered.
 */
export const COUNTS = ['bundle_pieces', 'packout_pieces'] as const
export const DEFAULT_BUNDLE = 12

/** A field's value as the page sends it: a blank, or anything that is not a number, goes as null, never as 0. */
export function readInput(raw: string | number | null | undefined): number | null {
  if (typeof raw === 'number')
    return Number.isFinite(raw) ? raw : null
  if (raw == null || raw.trim() === '')
    return null
  const value = Number(raw)
  return Number.isFinite(value) ? value : null
}

export function scenario(raw: Record<(typeof FIELDS)[number] | (typeof COUNTS)[number], string | number | null | undefined>): TaktInputs {
  return Object.fromEntries([...FIELDS, ...COUNTS].map(name => [name, readInput(raw[name])])) as unknown as TaktInputs
}

/** The planned efficiency as a percentage, from the efficiency the backend rounded and used, not the typed value. */
export function percent(efficiency: number, locale: string): string {
  return (efficiency * 100).toLocaleString(locale, { maximumFractionDigits: 2 })
}

/** Minutes as the answer and the chart show them: two decimals, as SPEC.md's known answers give them. */
export function minutes(value: number, locale: string, decimals = 2): string {
  return value.toLocaleString(locale, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
}

type Translate = (key: string, values?: Record<string, unknown>) => string

/** One line for each problem the backend named, each naming its input. */
export function problemText(problem: TaktProblem, t: Translate, locale: string): string {
  if (problem.input === 'available_min')
    return t('takt.problem.noAvailable', { value: minutes(problem.value ?? 0, locale) })
  if (problem.input === 'scenario')
    return t('takt.problem.notAScenario')
  if (problem.reason === 'too_small')
    return t(`takt.problem.tooSmall.${problem.input}`, { value: minutes(0.01, locale) })
  const input = t(`takt.field.${problem.input}`)
  if (problem.reason === 'too_large') {
    const limit = (problem.limit ?? 0).toLocaleString(locale)
    return problem.input === 'takt_min' || problem.input === 'pitch_min' ? t(`takt.problem.tooLarge.${problem.input}`, { limit }) : t('takt.problem.too_large', { input, limit })
  }
  if (problem.input === 'efficiency_pct' && problem.reason === 'not_positive')
    return t('takt.problem.efficiencyNotPositive', { input })
  return t(`takt.problem.${problem.reason}`, { input })
}

/** A formula whose result is the backend's, shown with the backend's decimals. */
function step(name: string, term: Parameters<typeof formula>[1], value: number, decimals: number, unit: string | undefined, words: FormulaWords): Formula {
  const built = formula(name, term, decimals, unit, words)
  return {
    ...built,
    result: quantity(name, value, decimals),
    values: [...built.values.slice(0, -1), { type: 'number', text: showNumber(value, decimals) }],
  }
}

export interface MathStepView {
  title: string
  result: string
  formula: Formula
}

/** The math view: one named step per formula, every group in parentheses, each step then this run's numbers. */
export function mathSteps(result: TaktResult, t: Translate, locale: string, words: FormulaWords): MathStepView[] {
  const { inputs, decimals } = result
  const field = (name: (typeof FIELDS)[number]) => quantity(t(`takt.field.${name}`), inputs[name])
  const min = t('takt.unit')

  const available = step(t('takt.math.available'), subtract(subtract(field('shift_min'), field('breaks_min')), field('downtime_min')), result.available_min, decimals.available_min, min, words)
  const takt = step(t('takt.math.takt'), divide(available.result, field('demand_pieces')), result.takt_min, decimals.takt_min, min, words)
  const efficiency = step(t('takt.math.efficiency'), divide(field('efficiency_pct'), quantity(t('takt.math.hundred'), 100)), result.efficiency, decimals.efficiency, undefined, words)
  const target = step(t('takt.math.target'), multiply(takt.result, efficiency.result), result.target_cycle_min, decimals.target_cycle_min, min, words)

  const steps = [
    { title: t('takt.math.availableStep'), result: `${minutes(result.available_min, locale)} ${min}`, formula: available },
    { title: t('takt.math.taktStep'), result: `${minutes(result.takt_min, locale)} ${min}`, formula: takt },
    { title: t('takt.math.efficiencyStep'), result: showNumber(result.efficiency, decimals.efficiency), formula: efficiency },
    { title: t('takt.math.targetStep'), result: `${minutes(result.target_cycle_min, locale)} ${min}`, formula: target },
  ]
  // Pitch is shown only once a pack-out quantity is entered, which has no default: takt × pack-out quantity (the
  // approved build plan's levelling piece, K-26, Lean Lexicon, "Pitch").
  if (result.pitch_min !== null && inputs.packout_pieces !== null) {
    const pitch = step(t('takt.math.pitch'), multiply(takt.result, quantity(t('takt.field.packout_pieces'), inputs.packout_pieces)), result.pitch_min, decimals.pitch_min, min, words)
    steps.push({ title: t('takt.math.pitchStep'), result: `${minutes(result.pitch_min, locale)} ${min}`, formula: pitch })
  }
  return steps
}

/** The chart's two levels and the band between them (SPEC S2): the band is planned losses, not spare time. */
export function chartMarks(result: TaktResult, t: Translate, locale: string) {
  const takt = minutes(result.takt_min, locale)
  const target = minutes(result.target_cycle_min, locale)
  return {
    lines: [
      { label: t('takt.chart.takt', { value: takt }), value: result.takt_min, style: 'dashed' as const, labelSide: 'above' as const },
      { label: t('takt.chart.target', { value: target }), value: result.target_cycle_min, style: 'solid' as const, labelSide: 'below' as const },
    ],
    band: { from: result.target_cycle_min, to: result.takt_min, label: t('takt.chart.band') },
    ariaLabel: t('takt.chart.aria', { takt, target }),
  }
}
