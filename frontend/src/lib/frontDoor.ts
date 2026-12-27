import type { FrontDoorAnswer, SequenceRow, TaktProblem } from '@/lib/api'
import { allowed } from '@/lib/balance'
import { DEFAULT_BUNDLE, problemText } from '@/lib/takt'

// What the front door shows of the backend's answer (backend/app/front_door.py). Every figure is the backend's text,
// shown with the language's decimal mark; nothing is worked out here.

type Translate = (key: string, values?: Record<string, unknown>) => string

/**
 * The shift the front door starts from, one tap away to change: the SPEC's known answer for the basic t-shirt sample
 * (12 operators, 480 min, planned efficiency 85%, SPEC.md › Known-answer checks), so 480 min with no breaks and no
 * planned downtime; 85% is the SPEC's default planned efficiency (D3). The bundle size is the scenario's, 12 (D4).
 */
export const SHIFT_START = { shift_min: 480, breaks_min: 0, downtime_min: 0, efficiency_pct: 85 } as const
export const SHIFT_FIELDS = ['shift_min', 'breaks_min', 'downtime_min', 'efficiency_pct'] as const
export const FRONT_BUNDLE = DEFAULT_BUNDLE

/** The released sequences, the only ones the front door offers. */
export function released(rows: SequenceRow[]): SequenceRow[] {
  return rows.filter(row => row.status === 'released')
}

/** One line for each problem the backend named; the people present are worded here, the scenario as on its screen. */
export function frontProblemText(problem: TaktProblem, t: Translate, locale: string): string {
  if (problem.input === 'people_present')
    return t(`frontDoor.problem.${problem.reason}`, { limit: (problem.limit ?? 0).toLocaleString(locale) })
  return problemText(problem, t, locale)
}

/** A figure exactly as the backend gives it, every digit kept, in the language's decimal mark. */
export const shown = allowed

/** The answer's plain lines: the people, the proposed balance's pieces, and the line target of the people present. */
export function answerLines(answer: FrontDoorAnswer, t: Translate, locale: string): { key: string, text: string, short: boolean }[] {
  const lines: { key: string, text: string, short: boolean }[] = []
  const demand = shown(answer.target?.demand_per_shift ?? String(answer.balance.takt.inputs.demand_pieces), locale)
  lines.push(answer.people_short > 0
    ? { key: 'people', text: t('frontDoor.line.peopleShort', { needed: answer.people_needed, present: answer.people_present, short: answer.people_short }), short: true }
    : { key: 'people', text: t('frontDoor.line.peopleEnough', { needed: answer.people_needed, present: answer.people_present }), short: false })
  if (answer.forecast) {
    const values = { forecast: shown(answer.forecast.forecast_per_shift, locale), demand, gap: shown(answer.forecast.gap_per_shift, locale), n: answer.forecast.bottleneck, cycle: shown(answer.forecast.bottleneck_cycle_min, locale) }
    lines.push({ key: 'forecast', text: t(answer.forecast.short ? 'frontDoor.line.forecastShort' : 'frontDoor.line.forecastCovers', values), short: answer.forecast.short })
  }
  if (answer.target) {
    const values = { people: answer.target.people, target: shown(answer.target.per_shift, locale), full: shown(answer.target.per_shift_100, locale), demand, gap: shown(answer.target.gap_per_shift, locale) }
    lines.push({ key: 'target', text: t(answer.target.short ? 'frontDoor.line.targetShort' : 'frontDoor.line.targetCovers', values), short: answer.target.short })
  }
  return lines
}

/** The big word on the answer card: yes, no, or that no rule applies. */
export function verdict(answer: FrontDoorAnswer, t: Translate): string {
  return answer.answer === null ? t('frontDoor.noRule') : t(`frontDoor.verdict.${answer.answer}`)
}

/**
 * The headline under the yes or no. A yes names the people needed. A no names the pieces short for the people the line
 * has, and which figure that is: with fewer present than needed, what the people present make by the line target
 * ("present"); with enough present, the proposed balance's forecast ("balance"). Then the people short.
 */
export function gapText(answer: FrontDoorAnswer, t: Translate, locale: string): string {
  if (!answer.headline)
    return t('frontDoor.noRuleHelp')
  if (answer.answer === 'yes')
    return t('frontDoor.second.yes', { needed: answer.people_needed })
  const { basis, short } = answer.headline
  const demand = shown(answer.target?.demand_per_shift ?? String(answer.balance.takt.inputs.demand_pieces), locale)
  return t(`frontDoor.second.${basis}${short ? 'Short' : 'Covers'}`, {
    present: answer.people_present,
    needed: answer.people_needed,
    pieces: shown(answer.headline.pieces_per_shift, locale),
    gap: shown(answer.headline.gap_per_shift, locale),
    demand,
    short: answer.people_short,
  })
}
