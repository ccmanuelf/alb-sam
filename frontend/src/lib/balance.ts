import type { Balance, BalanceFlag, MoveProblem } from '@/lib/api'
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

/** One plain line for each flag: a station past the target line, or a step longer than the target cycle. */
export function flagText(flag: BalanceFlag, balance: Balance, t: Translate, locale: string): string {
  const target = minutes(balance.takt.target_cycle_min, locale)
  if (flag.reason === 'step_longer_than_target')
    return t('balance.flag.step_longer_than_target', { step: flag.op_id, value: allowed(flag.allowed_min, locale), target, n: flag.station })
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
      { label: t('takt.chart.target', { value: target }), value: balance.takt.target_cycle_min, style: 'solid' as const, labelSide: 'below' as const },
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
