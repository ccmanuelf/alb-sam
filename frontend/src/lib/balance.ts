import type { Balance, BalanceFlag, BalanceStep, MoveProblem } from '@/lib/api'
import type { Formula, FormulaWords } from '@/lib/formula'
import { divide, subtract } from '@/lib/formula'
import { backed, figure } from '@/lib/staffing'
import { minutes } from '@/lib/takt'

// What the stations screen shows of the backend's balance (backend/app/balance.py). Every figure is the backend's:
// each step's allowed minutes and positional weight, each station's total, its time for each of its operators and its
// cycle (backend/app/staffing.py), and how far past the target line that cycle is.
// Allowed minutes are the backend's exact figures (backend/app/allowances.py, the Sequence builder's rule), shown with
// every digit as given, no trailing zeros; takt and the target with 2 decimals.

type Translate = (key: string, values?: Record<string, unknown>) => string

function decimalMark(locale: string): string {
  return new Intl.NumberFormat(locale).formatToParts(1.5).find(part => part.type === 'decimal')?.value ?? '.'
}

/** Allowed minutes exactly as the backend gives them ("0.6"), every digit kept, in the language's decimal mark. */
export function allowed(text: string, locale: string): string {
  return text.replace('.', decimalMark(locale))
}

/** An exact fraction from the backend ("102/125", "480") as a number, for drawing. */
export function fractionValue(text: string): number {
  const [numerator, denominator = '1'] = text.split('/')
  return Number(numerator) / Number(denominator)
}

/**
 * One plain line for each flag: a sequence with no step links, a station past the target line, or a step longer than
 * the target cycle, alone or not.
 */
export function flagText(flag: BalanceFlag, balance: Balance, t: Translate, locale: string): string {
  if (flag.reason === 'no_step_links')
    return t('balance.flag.no_step_links')
  const target = minutes(balance.takt.target_cycle_min, locale)
  if (flag.reason === 'step_longer_than_target') {
    // A proposal gives such a step a station of its own; a hand move or a kept balance may put others with it.
    const alone = (balance.stations.find(station => station.number === flag.station)?.op_ids.length ?? 1) <= 1
    return t(alone ? 'balance.flag.step_longer_than_target' : 'balance.flag.step_longer_than_target_shared', { step: flag.op_id, value: allowed(flag.allowed_min, locale), target, n: flag.station })
  }
  return t('balance.flag.station_past_target', { n: flag.station, value: allowed(flag.cycle_min, locale), target, over: allowed(flag.over_by_min, locale) })
}

/** One line for each break a refused move would make, naming both steps. */
export function refusalText(problem: MoveProblem, t: Translate): string {
  return t(`balance.refusal.${problem.reason}`, { step: problem.op_id, to: problem.to, other: problem.other, at: problem.other_station })
}

/**
 * The stacked chart: one bar per station, its height the station's cycle, its steps stacked bottom to top in rank
 * order, each step at its part of that cycle (with one operator, its time for that operator; with parallel operators,
 * the cycle × its average share of their times). Each segment is drawn from the backend's exact-enough number for
 * that part, not from its rounded text, so a station flagged past the target line is not drawn at or under it; the
 * tooltip keeps the text ("0.20"). Each layer is a series, the
 * k-th step of every station that has one; a station with fewer steps leaves that layer empty. Stations past the
 * target line are drawn as bad. Each segment's tooltip shows the backend's figure in the page's language. While a step
 * is selected, its segment is drawn selected and one more column, with no bar, stands at the end: a new station to
 * move it to.
 */
export function stackedChart(balance: Balance, t: Translate, locale: string, selected: string | null = null) {
  const layers = Math.max(0, ...balance.stations.map(station => station.op_ids.length))
  const at = segmentOf(balance, selected)
  const extra = at ? [null] : []
  const series = Array.from({ length: layers }, (_, k) => ({
    label: t('balance.chart.layer', { n: k + 1 }),
    role: 'main' as const,
    data: [...balance.stations.map(station => (station.steps_cycle[k] ? station.steps_cycle[k]!.cycle_min_value : null)), ...extra],
    names: [...balance.stations.map(station => station.op_ids[k] ?? null), ...extra],
    texts: [...balance.stations.map(station => (station.steps_cycle[k] ? allowed(station.steps_cycle[k]!.cycle_min, locale) : null)), ...extra],
  }))
  const takt = minutes(balance.takt.takt_min, locale)
  const target = minutes(balance.takt.target_cycle_min, locale)
  return {
    labels: [...balance.stations.map(station => t('balance.station', { n: station.number })), ...(at ? [t('balance.chart.newStation')] : [])],
    series,
    selectedSegment: at,
    badIndexes: balance.stations.flatMap((station, index) => (station.over_target ? [index] : [])),
    lines: [
      { label: t('takt.chart.takt', { value: takt }), value: balance.takt.takt_min, style: 'dashed' as const, labelSide: 'above' as const },
      // Drawn at the exact target the stations are flagged against, so a flagged bar is never drawn under the line.
      { label: t('takt.chart.target', { value: target }), value: fractionValue(balance.takt.exact.target_cycle_min), style: 'solid' as const, labelSide: 'below' as const },
    ],
    ariaLabel: t('balance.chart.aria', { count: balance.stations.length, takt, target }),
  }
}

/** Where a step stands on the stacked chart: its station's column and its layer in that station, or null. */
export function segmentOf(balance: Balance, opId: string | null): { column: number, layer: number } | null {
  for (const [column, station] of balance.stations.entries()) {
    const layer = opId === null ? -1 : station.op_ids.indexOf(opId)
    if (layer >= 0)
      return { column, layer }
  }
  return null
}

/** What a click on the stacked chart does. */
export type ChartAction =
  | { kind: 'select', opId: string }
  | { kind: 'clear' }
  | { kind: 'move', opId: string, to: number }
  | { kind: 'none' }

/**
 * A click on the stacked chart, at a column and the layer under it (null where the column has no segment). With no
 * step selected, a click on a segment selects its step. With one selected: a click on it again clears the selection;
 * on another segment of its own station, selects that step instead; anywhere in another station's column moves it to
 * that station; on the new-station column, the last one, moves it to a new station at the end. The move goes to the
 * backend like any other, which refuses one that would break a predecessor.
 */
export function chartAction(balance: Balance, selected: string | null, column: number, layer: number | null): ChartAction {
  const station = balance.stations[column]
  const at = segmentOf(balance, selected)
  const opId = station && layer !== null ? station.op_ids[layer] ?? null : null
  if (!at || selected === null)
    return opId ? { kind: 'select', opId } : { kind: 'none' }
  if (column === balance.stations.length)
    return { kind: 'move', opId: selected, to: balance.stations.length + 1 }
  if (!station)
    return { kind: 'none' }
  if (column !== at.column)
    return { kind: 'move', opId: selected, to: station.number }
  if (opId === selected)
    return { kind: 'clear' }
  return opId ? { kind: 'select', opId } : { kind: 'none' }
}

/** A step per bundle's figure under its per-piece share: its allowed minutes per bundle ÷ the bundle size. */
export function perBundleText(step: BalanceStep, balance: Balance, t: Translate, locale: string): string {
  return step.bundle_allowed_min === null
    ? ''
    : t('balance.perBundle', { value: allowed(step.bundle_allowed_min, locale), n: balance.bundle_pieces.toLocaleString(locale) })
}

export interface BalanceMathStep {
  title: string
  result: string
  formulas: Formula[]
}

/**
 * The math view for bundles and waiting (SPEC S5): each step per bundle's share per piece, (allowed minutes per bundle)
 * ÷ (bundle size), and, with more than one station, each station's waiting, (slowest station's cycle) − (its cycle).
 * Every group is bracketed and each result is the backend's figure.
 */
export function bundleMath(balance: Balance, t: Translate, words: FormulaWords): BalanceMathStep[] {
  const min = t('takt.unit')
  const steps: BalanceMathStep[] = []
  const bundled = balance.steps.filter(step => step.bundle_allowed_min !== null)
  if (bundled.length) {
    const size = figure(t('balance.math.bundle'), String(balance.bundle_pieces))
    steps.push({
      title: t('balance.math.shareStep'),
      result: t('balance.math.shareResult', { count: bundled.length }),
      formulas: bundled.map(step => backed(t('balance.math.share', { step: step.op_id }), divide(figure(t('balance.math.perBundle', { step: step.op_id }), step.bundle_allowed_min!), size), step.allowed_min, min, words)),
    })
  }
  if (balance.stations.length > 1) {
    const slowest = balance.stations.reduce((a, b) => (b.cycle_min_value > a.cycle_min_value ? b : a))
    const top = figure(t('balance.math.slowest'), slowest.cycle_min)
    steps.push({
      title: t('balance.math.waitingStep'),
      result: t('balance.math.waitingResult', { n: slowest.number, value: slowest.cycle_min }),
      formulas: balance.stations.map(station => backed(t('balance.math.waiting', { n: station.number }), subtract(top, figure(t('balance.math.cycle', { n: station.number }), station.cycle_min)), station.waiting_min, min, words)),
    })
  }
  return steps
}

/** A model planned on the scenario: its sequence and its balance, null until it has one. */
export interface PlannedModel {
  name: string
  version: number
  balance: Balance | null
}

/**
 * One line per model (SPEC S4, AC5): the stations past the target line in that model's own balance, or that none is,
 * or that it is not balanced yet. Each model is read on its own; nothing is summed or averaged across models.
 */
export function modelSummary(models: PlannedModel[], t: Translate): { over: boolean, text: string }[] {
  return models.map((model) => {
    const values = { name: model.name, n: model.version }
    if (!model.balance)
      return { over: false, text: t('models.notYet', values) }
    const over = model.balance.stations.filter(station => station.over_target).map(station => station.number)
    return over.length
      ? { over: true, text: t('models.over', { ...values, stations: over.map(n => t('models.station', { n })).join(', ') }) }
      : { over: false, text: t('models.within', values) }
  })
}
