import type { Balance, Cost, Grade, RateCard, RateCardProblem, RateCardRequest } from '@/lib/api'
import type { Formula, FormulaWords } from '@/lib/formula'
import { allowed } from '@/lib/balance'
import { add, divide, multiply, quantity } from '@/lib/formula'
import { backed, figure } from '@/lib/staffing'
import { readInput } from '@/lib/takt'

// What the page shows of the quote cost view and keeps of the rate card's fields (backend/app/costing.py, SPEC S7,
// D5). Every figure is the backend's: post-balance minutes from the slowest station's output and the line's people,
// split by skill level, × each level's rate per hour ÷ 60. Rates and costs are shown only to a session that may see
// them (lib/api.ts, maySeeRates). The page has one rate card editor for every model on it (lib/rateCard.ts); a save
// keeps the next version, and a save from a card that is no longer the newest is refused.

type Translate = (key: string, values?: Record<string, unknown>) => string

/** One rate of the card as the page's field holds it: the level, and the rate as typed ('' for none). */
export interface RateRow {
  level: string | null
  rate: string | number
}

/** A skill level's name: the grade's, or "no grade" for a step worked at the operator's own rate. */
export function levelName(level: string | null, t: Translate): string {
  return level ?? t('cost.noGrade')
}

/**
 * The card's rows: no grade first, then each grade of the balance's list, then any level the saved card holds that the
 * list does not, so a save keeps it. Each holds the card's rate for it, or '' when the card has none.
 */
export function rateRows(card: RateCard | null, grades: Grade[]): RateRow[] {
  const levels: (string | null)[] = [null, ...grades.map(grade => grade.name)]
  for (const rate of card?.rates ?? []) {
    if (!levels.includes(rate.level))
      levels.push(rate.level)
  }
  const rates = new Map((card?.rates ?? []).map(rate => [rate.level, rate.per_hour]))
  return levels.map(level => ({ level, rate: rates.get(level) ?? '' }))
}

/**
 * What the page sends: the version it edited (null for none saved), and each row with a rate typed; a blank row is left
 * out of the card, never read as 0.
 */
export function rateCardRequest(base: number | null, currency: string, rows: RateRow[]): RateCardRequest {
  return {
    base_version: base,
    currency,
    rates: rows.filter(row => String(row.rate).trim() !== '').map(row => ({ level: row.level, per_hour: readInput(row.rate) })),
  }
}

/** Every grade the page's balances use, each name once, in the order first met: the one editor's rows. */
export function gradesOf(balances: (Balance | null | undefined)[]): Grade[] {
  const seen = new Map<string, Grade>()
  for (const balance of balances) {
    for (const grade of balance?.grades ?? []) {
      if (!seen.has(grade.name))
        seen.set(grade.name, grade)
    }
  }
  return [...seen.values()]
}

/** One line for each problem the backend named in a rate card. */
export function rateProblemText(problem: RateCardProblem, t: Translate, locale: string): string {
  if (problem.input === 'card')
    return t('cost.problem.malformed')
  if (problem.input === 'currency')
    return t(`cost.problem.currency.${problem.reason}`, { limit: problem.limit ?? 0 })
  const level = problem.level === null && problem.input === 'level' ? t('cost.row', { n: problem.index ?? 0 }) : levelName(problem.level, t)
  if (problem.reason === 'too_large')
    return t('cost.problem.too_large', { level, limit: (problem.limit ?? 0).toLocaleString(locale) })
  return t(`cost.problem.${problem.input}.${problem.reason}`, { level })
}

/** A cost or a rate with the card's currency beside it, as typed; nothing beside it while none is typed. */
export function withCurrency(text: string, currency: string, locale: string): string {
  const value = allowed(text, locale)
  return currency ? `${value} ${currency}` : value
}

export interface CostStep {
  title: string
  result: string
  formulas: Formula[]
}

/**
 * The math view: the line's cycle and the post-balance minutes; each operator's minutes at each level and each
 * level's sum; each level's cost per piece, the cost per piece and for the volume. Every group is bracketed, the
 * numerator and the denominator each in its own; each result is the backend's figure.
 */
export function costMath(cost: Cost, t: Translate, words: FormulaWords): CostStep[] {
  const { line } = cost
  if (!line)
    return []
  const min = t('takt.unit')
  const sixty = quantity(t('capacity.math.sixty'), 60)
  const cycle = backed(t('cost.math.cycle'), divide(sixty, figure(t('capacity.math.perHour'), line.per_hour)), line.cycle_min, min, words)
  const post = backed(t('cost.math.post'), multiply(figure(t('cost.math.people'), String(line.people)), cycle.result), line.post_balance_min, min, words)
  const steps: CostStep[] = [{ title: t('cost.math.postStep'), result: `${line.post_balance_min} ${min}`, formulas: [cycle, post] }]

  const shares: Formula[] = []
  const byLevel = new Map<string | null, Formula[]>()
  for (const operator of cost.operators) {
    const who = operator.name ?? t('staffing.math.unnamed')
    for (const part of operator.levels) {
      const level = levelName(part.level, t)
      const share = backed(
        t('cost.math.share', { n: operator.station, name: who, level }),
        multiply(
          multiply(figure(t('cost.math.perOperator'), String(operator.people)), cycle.result),
          divide(figure(t('cost.math.levelMin', { level }), part.level_min), figure(t('cost.math.time'), operator.time_min)),
        ),
        part.min,
        min,
        words,
      )
      shares.push(share)
      byLevel.set(part.level, [...(byLevel.get(part.level) ?? []), share])
    }
  }
  const sums = cost.levels.map((row) => {
    const parts = byLevel.get(row.level) ?? []
    const name = t('cost.math.atLevel', { level: levelName(row.level, t) })
    return parts.length > 1
      ? backed(name, add(...parts.map(part => part.result)), row.min, min, words)
      : null
  }).filter(f => f !== null)
  steps.push({ title: t('cost.math.levelStep'), result: cost.levels.map(row => `${levelName(row.level, t)} ${row.min} ${min}`).join('; '), formulas: [...shares, ...sums] })

  const priced = cost.levels.filter(row => row.per_hour !== null && row.cost_per_piece !== null)
  if (cost.cost_per_piece === null || cost.cost_per_piece_exact === null || cost.cost_for_volume === null)
    return steps
  const costs = priced.map(row => backed(
    t('cost.math.levelCost', { level: levelName(row.level, t) }),
    divide(multiply(figure(t('cost.math.atLevel', { level: levelName(row.level, t) }), row.min), figure(t('cost.math.rate', { level: levelName(row.level, t) }), row.per_hour!)), sixty),
    row.cost_per_piece!,
    undefined,
    words,
  ))
  const piece = costs.length > 1
    ? backed(t('cost.math.piece'), add(...costs.map(f => f.result)), cost.cost_per_piece, undefined, words)
    : null
  // The cost for the volume is worked from the exact cost per piece, so the shown one's rounding is not multiplied.
  const exact = figure(t('cost.math.pieceExact'), cost.cost_per_piece_exact)
  const volume = backed(t('cost.math.volume'), multiply(exact, figure(t('cost.math.volumePieces'), cost.volume_pieces)), cost.cost_for_volume, undefined, words)
  steps.push({ title: t('cost.math.costStep'), result: cost.cost_per_piece, formulas: [...costs, ...(piece ? [piece] : []), volume] })
  return steps
}
