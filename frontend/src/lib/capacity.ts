import type { Actual, ActualProblem, Balance, LineCapacity } from '@/lib/api'
import type { Formula, FormulaWords } from '@/lib/formula'
import { allowed } from '@/lib/balance'
import { add, divide, multiply, quantity, smaller, subtract } from '@/lib/formula'
import { backed, figure } from '@/lib/staffing'
import { readInput } from '@/lib/takt'

// What the page shows of capacity and the balance measures, and what it sends of an actual result
// (backend/app/capacity.py). Every figure is the backend's: output from the slowest station, never the average, in
// pieces, with hours as working detail. The page keeps the actual result's fields while it is open and sends them with
// the stations; nothing is kept.

type Translate = (key: string, values?: Record<string, unknown>) => string

/** The actual result's fields as the page holds them: each as typed. */
export interface ActualForm {
  pieces: string | number
  worked: string | number
  off: (string | number)[]
}

export function emptyActual(): ActualForm {
  return { pieces: '', worked: '', off: [] }
}

/**
 * What the page sends: nothing while every field is blank and no off-standard row is open (no actual result); else
 * every field, a blank or anything that is not a number as null, refused as blank, never read as 0.
 */
export function actualRequest(form: ActualForm): Actual | undefined {
  const blank = (raw: string | number) => String(raw).trim() === ''
  if (blank(form.pieces) && blank(form.worked) && form.off.length === 0)
    return undefined
  return { pieces_made: readInput(form.pieces), minutes_worked: readInput(form.worked), off_standard_min: form.off.map(readInput) }
}

/** One line for each problem the backend named in the actual result. */
export function actualProblemText(problem: ActualProblem, t: Translate, locale: string): string {
  const input = problem.index === null ? t(`capacity.actual.field.${problem.input}`) : t('capacity.actual.item', { n: problem.index })
  if (problem.reason === 'not_below_worked')
    return t('capacity.actual.problem.not_below_worked', { total: allowed(problem.total ?? '', locale), worked: allowed(problem.worked ?? '', locale) })
  if (problem.reason === 'too_large')
    return t('capacity.actual.problem.too_large', { input, limit: (problem.limit ?? 0).toLocaleString(locale) })
  return t(`capacity.actual.problem.${problem.reason}`, { input })
}

/** The plain line on the target: the gap when the forecast falls short of the demand, else that it meets it. */
export function targetText(line: LineCapacity, t: Translate, locale: string): string {
  const n = (text: string) => allowed(text, locale)
  const values = {
    forecast: n(line.forecast_per_shift),
    forecastHour: n(line.forecast_per_hour),
    demand: n(line.demand_per_shift),
    demandHour: n(line.demand_per_hour),
    gap: n(line.gap_per_shift),
    gapHour: n(line.gap_per_hour),
    covers: n(line.covers_pct),
  }
  return t(line.short ? 'capacity.short' : 'capacity.meets', values)
}

export interface CapacityStep {
  title: string
  result: string
  formulas: Formula[]
}

/**
 * The math view: each station's output, the line's from the slowest, the per-shift and per-operator figures, the
 * theoretical output and balance efficiency, the forecast, the demand and gap, and the actual result's efficiencies.
 * Every group is bracketed and each long formula split into named steps; each result is the backend's figure.
 */
export function capacityMath(balance: Balance, t: Translate, words: FormulaWords): CapacityStep[] {
  const { capacity } = balance
  const { inputs, line, actual } = capacity
  const sixty = quantity(t('capacity.math.sixty'), 60)
  const hundred = quantity(t('takt.math.hundred'), 100)
  const operators = figure(t('capacity.math.operators'), String(inputs.operators))
  const available = figure(t('takt.math.available'), inputs.available_min)
  const labour = figure(t('capacity.math.labour'), inputs.labour_min)
  const steps: CapacityStep[] = []

  const outputs = capacity.stations.flatMap((station) => {
    if (station.per_hour === null)
      return []
    // The sum over its operators of 60 ÷ that operator's time; with one operator, 60 ÷ its time.
    const several = station.operators.length > 1
    const each = station.operators.map(operator => divide(sixty, figure(
      several ? t('staffing.math.stationTimeFor', { n: station.number, name: operator.name ?? t('staffing.math.unnamed') }) : t('staffing.math.stationTime', { n: station.number }),
      operator.operator_min,
    )))
    return [backed(t('capacity.math.stationOutput', { n: station.number }), several ? add(...each) : each[0]!, station.per_hour, undefined, words)]
  })
  if (outputs.length) {
    steps.push({ title: t('capacity.math.stationsStep'), result: t('capacity.math.stationsResult', { count: outputs.length }), formulas: outputs })
  }
  if (!line)
    return [...steps, ...actualSteps()]

  const perHour = backed(t('capacity.math.perHour'), outputs.length > 1 ? smaller(...outputs.map(f => f.result)) : { kind: 'quantity', quantity: outputs[0]!.result }, line.per_hour, undefined, words)
  const hours = divide(available, sixty)
  const perShift = backed(t('capacity.math.perShift'), multiply(perHour.result, hours), line.per_shift, undefined, words)
  steps.push({ title: t('capacity.math.lineStep'), result: t('capacity.math.lineResult', { hour: line.per_hour, shift: line.per_shift, n: line.bottleneck }), formulas: [perHour, perShift] })

  const theoretical = backed(t('capacity.math.theoretical'), divide(multiply(sixty, operators), labour), line.theoretical_per_hour, undefined, words)
  const balanceEff = backed(t('capacity.math.balance'), multiply(divide(perHour.result, theoretical.result), hundred), line.balance_efficiency_pct, '%', words)
  steps.push({ title: t('capacity.math.balanceStep'), result: `${line.balance_efficiency_pct}%`, formulas: [theoretical, balanceEff] })

  const forecastHour = backed(t('capacity.math.forecastHour'), multiply(perHour.result, figure(t('takt.math.efficiency'), inputs.efficiency)), line.forecast_per_hour, undefined, words)
  const forecastShift = backed(t('capacity.math.forecastShift'), multiply(forecastHour.result, divide(available, sixty)), line.forecast_per_shift, undefined, words)
  steps.push({ title: t('capacity.math.forecastStep'), result: t('capacity.math.pair', { hour: line.forecast_per_hour, shift: line.forecast_per_shift }), formulas: [forecastHour, forecastShift] })

  const perOperatorHour = backed(t('capacity.math.perOperatorHour'), divide(perHour.result, operators), line.per_operator_per_hour, undefined, words)
  const perOperatorShift = backed(t('capacity.math.perOperatorShift'), divide(perShift.result, operators), line.per_operator_per_shift, undefined, words)
  steps.push({ title: t('capacity.math.perOperatorStep'), result: t('capacity.math.pair', { hour: line.per_operator_per_hour, shift: line.per_operator_per_shift }), formulas: [perOperatorHour, perOperatorShift] })

  const demand = figure(t('takt.field.demand_pieces'), inputs.demand_pieces)
  const demandHour = backed(t('capacity.math.demandHour'), divide(multiply(demand, sixty), available), line.demand_per_hour, undefined, words)
  const covers = backed(t('capacity.math.covers'), multiply(divide(forecastShift.result, demand), hundred), line.covers_pct, '%', words)
  const demandFormulas = [demandHour, covers]
  if (line.short) {
    demandFormulas.push(
      backed(t('capacity.math.gapHour'), subtract(demandHour.result, forecastHour.result), line.gap_per_hour, undefined, words),
      backed(t('capacity.math.gapShift'), subtract(demand, forecastShift.result), line.gap_per_shift, undefined, words),
    )
  }
  steps.push({ title: t('capacity.math.demandStep'), result: t(line.short ? 'capacity.math.shortResult' : 'capacity.math.meetsResult', { covers: line.covers_pct }), formulas: demandFormulas })
  return [...steps, ...actualSteps()]

  function actualSteps(): CapacityStep[] {
    if (!actual)
      return []
    const items = actual.off_standard_items.map((item, i) => figure(t('capacity.actual.item', { n: i + 1 }), item))
    const off = items.length > 1
      ? backed(t('capacity.actual.field.off_standard_min'), add(...items), actual.off_standard_min, t('takt.unit'), words)
      : null
    const offQuantity = off ? off.result : figure(t('capacity.actual.field.off_standard_min'), actual.off_standard_min)
    const worked = figure(t('capacity.actual.field.minutes_worked'), actual.minutes_worked)
    const earned = backed(t('capacity.math.earned'), multiply(figure(t('capacity.actual.field.pieces_made'), actual.pieces_made), labour), actual.earned_min, t('takt.unit'), words)
    const onMinutes = backed(t('capacity.math.onMinutes'), subtract(worked, offQuantity), actual.on_standard_min, t('takt.unit'), words)
    const formulas = [
      ...(off ? [off] : []),
      earned,
      onMinutes,
      backed(t('capacity.math.onStandard'), multiply(divide(earned.result, onMinutes.result), hundred), actual.on_standard_pct, '%', words),
      backed(t('capacity.math.global'), multiply(divide(earned.result, worked), hundred), actual.global_pct, '%', words),
    ]
    if (actual.scenario_pct !== null) {
      const attended = multiply(multiply(operators, figure(t('capacity.math.hours'), inputs.hours)), sixty)
      formulas.push(backed(t('capacity.math.scenario'), multiply(divide(earned.result, attended), hundred), actual.scenario_pct, '%', words))
    }
    return [{ title: t('capacity.actual.heading'), result: t('capacity.math.actualResult', { on: actual.on_standard_pct, global: actual.global_pct }), formulas }]
  }
}
