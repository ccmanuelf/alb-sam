import type { Balance, HandoffAnswer, HandoffComparison, HandoffProblem, Skill } from '@/lib/api'
import type { Formula, FormulaWords } from '@/lib/formula'
import { allowed } from '@/lib/balance'
import { multiply } from '@/lib/formula'
import { backed, figure } from '@/lib/staffing'

// What the page shows of a calculator's hand-off file beside a balance (backend/app/handoff.py). The calculators are
// optional add-ons: the page runs without one. Every figure is the backend's: the calculator's own capacity answer, as
// written and rounded for display, and ALB-SAM's plan, its own forecast per hour put in the calculator's week. The
// page holds the file's text while it is open and sends it with each comparison; nothing is kept.

type Translate = (key: string, values?: Record<string, unknown>) => string

// The calculators whose names the page words; any other is shown as its file names it.
const NAMED = ['cutting-room', 'panel-harness-calculator', 'thread-consumption-calculator', 'embroidery-calculator']

/** The calculator's name in the interface language. */
export function calculatorName(calculator: string, t: Translate): string {
  return NAMED.includes(calculator) ? t(`calculators.name.${calculator}`) : calculator
}

/** What the comparison sends for a balance the backend gave: its sequence, scenario, stations and operators. */
export function compareRequest(balance: Balance): { sequence: Balance['sequence'], scenario: Balance['takt']['inputs'], stations: string[][], skill: Skill } {
  return {
    sequence: balance.sequence,
    scenario: balance.takt.inputs,
    stations: balance.stations.map(station => station.op_ids),
    skill: { grades: balance.grades, operators: balance.operators },
  }
}

/** One line for each problem the backend named in a hand-off file. */
export function handoffProblemText(problem: HandoffProblem, t: Translate): string {
  return t(`calculators.problem.${problem.reason}`, { field: problem.field, value: problem.value ?? '', mb: problem.limit_mb ?? '', limit: problem.limit ?? '' })
}

/** The answer's unit: the cutting room's pieces in the interface language (its block names them in its field names);
 * any other unit as the calculator's file writes it. */
export function unitText(comparison: HandoffComparison, t: Translate): string {
  return comparison.kind === 'cutting' ? t('calculators.pieces') : comparison.unit
}

/** The calculator's own capacity answer, in its own unit, a week: "Cutting room: 48846.26 pieces a week, limited by crew". */
export function capacityText(answer: HandoffAnswer, comparison: HandoffComparison, t: Translate, locale: string): string {
  return t('calculators.capacity', {
    name: calculatorName(answer.file.calculator, t),
    value: allowed(comparison.per_week, locale),
    unit: unitText(comparison, t),
    limit: comparison.limited_by,
  })
}

/** The calculator's own settings behind its answer, as its file gives them. */
export function settingsText(comparison: HandoffComparison, t: Translate, locale: string): string {
  // The panel harness's hours are its limiting area's hours a week per person (its block has no hours of its own).
  return t(comparison.kind === 'cutting' ? 'calculators.settings' : 'calculators.settingsArea', {
    limit: comparison.limited_by,
    hours: comparison.hours_per_week === null ? t('calculators.none') : allowed(comparison.hours_per_week, locale),
    pct: comparison.efficiency_pct === null ? t('calculators.none') : allowed(comparison.efficiency_pct, locale),
  })
}

/** ALB-SAM's own plan a week, or why it has none. */
export function planText(comparison: HandoffComparison, t: Translate, locale: string): string {
  if (comparison.plan_per_week === null)
    return t(`calculators.plan.${comparison.plan_reason ?? 'no_hours'}`)
  return t(comparison.kind === 'cutting' ? 'calculators.plan.value' : 'calculators.plan.valueArea', {
    limit: comparison.limited_by,
    value: allowed(comparison.plan_per_week, locale),
    hour: allowed(comparison.plan_per_hour ?? '', locale),
    hours: allowed(comparison.hours_per_week ?? '', locale),
    unit: unitText(comparison, t),
  })
}

/** The plain flag: ALB-SAM's plan above the calculator's capacity, or within it; none without a weekly figure. */
export function flagText(comparison: HandoffComparison, t: Translate): string | null {
  if (comparison.above === null)
    return null
  return t(comparison.above ? 'calculators.above' : 'calculators.within')
}

/** The math view's one step: ALB-SAM's plan a week, bracketed, its result the backend's figure. */
export function planMath(comparison: HandoffComparison, t: Translate, words: FormulaWords): Formula[] {
  if (comparison.plan_per_week === null || comparison.plan_per_hour === null || comparison.hours_per_week === null)
    return []
  return [backed(t('calculators.math.plan'), multiply(figure(t('calculators.math.forecast'), comparison.plan_per_hour), figure(t(comparison.kind === 'cutting' ? 'calculators.math.hours' : 'calculators.math.hoursArea'), comparison.hours_per_week)), comparison.plan_per_week, undefined, words)]
}
