import type { Role } from '@/composables/useRole'

export type { Role }

// The page's one way to the backend. Every function here has a route in backend/app/main.py, and every route but
// /api/health (the app bar's) has a function here (no orphans). A refusal comes back as ApiError with the backend's
// own messages, so the page can show each step a check named.

export interface SequenceRow {
  key: string
  product_name: string
  version: number
  status: 'draft' | 'released'
  steps: number
  loaded_at: string
}

export interface Operation {
  op_id: string
  step: number
  phase: string
  operation: string
  kind: 'manual' | 'machine_held' | 'bundle_handling'
  basic_time_min: number
  [field: string]: unknown
}

export interface SequenceFile {
  sequence: { key: string, product_name: string, version: number, based_on_version: number | null, status: 'draft' | 'released', note?: string }
  phases: { key: string, name: string }[]
  operations: Operation[]
  [field: string]: unknown
}

/** The inputs of a takt scenario. A blank goes as null and is refused as blank, never read as 0. */
export interface TaktInputs {
  shift_min: number | null
  breaks_min: number | null
  downtime_min: number | null
  demand_pieces: number | null
  efficiency_pct: number | null
  /** The pieces in a bundle, over which a step per bundle is spread (SPEC S5, D4): 12 unless changed. */
  bundle_pieces: number | null
  /**
   * The pieces in one container, for pitch (the approved build plan's levelling piece, K-26, Lean Lexicon "Pitch").
   * It has no default: null (blank) gives no pitch, which is shown only once a pack-out quantity is entered.
   */
  packout_pieces: number | null
}

export type TaktInput = keyof TaktInputs

/** What the backend refused in a scenario: the input (or the result) at fault and why, worded by the page. */
export interface TaktProblem {
  input: TaktInput | 'available_min' | 'takt_min' | 'target_cycle_min' | 'pitch_min' | 'scenario' | 'people_present'
  reason: 'blank' | 'not_a_number' | 'negative' | 'not_positive' | 'not_whole' | 'over_100' | 'too_small' | 'too_large' | 'not_an_object'
  value?: number
  /** For too_large: the bound the value reached, which the page names. */
  limit?: number
}

/** Takt and the target cycle line, worked out by the backend (backend/app/takt.py), in minutes. */
export interface TaktResult {
  inputs: { [Name in Exclude<TaktInput, 'packout_pieces'>]: number } & { packout_pieces: number | null }
  available_min: number
  takt_min: number
  efficiency: number
  target_cycle_min: number
  /** Takt × pack-out quantity; null while no pack-out quantity is entered. */
  pitch_min: number | null
  decimals: { available_min: number, takt_min: number, efficiency: number, target_cycle_min: number, pitch_min: number }
  /** The same results never rounded, as exact fractions ("102/125"): what the backend sizes and flags stations with. */
  exact: { available_min: string, takt_min: string, efficiency: string, target_cycle_min: string }
}

/** A sequence and version to balance, as the list and the open sequence name it. */
export interface SequenceRef {
  key: string
  version: number
}

/** One step of a balance, in rank order (heaviest positional weight first). */
export interface BalanceStep {
  op_id: string
  step: number
  operation: string
  kind: Operation['kind']
  basic_time_min: number
  time_basis: 'per_piece' | 'per_bundle'
  /**
   * Minutes per piece: for a step per bundle, its share, allowed minutes per bundle ÷ bundle size. Exact decimal text
   * (backend/app/allowances.py), or, where the division does not end, rounded half up to 2 decimals.
   */
  allowed_min: string
  /** A step per bundle's allowed minutes per bundle, exact; null for a step per piece. */
  bundle_allowed_min: string | null
  weight_min: string
  rank: number
  /** The people the step needs: the file's crew_size, 1 when it gives none. */
  crew_size: number
  machine_tool: string | null
  machine_run_min: string
}

/** One step of a station, timed for one of its operators (backend/app/staffing.py). */
export interface OperatorStep {
  op_id: string
  /** The operator's grade on this step, or null when the step is worked at the operator's rate. */
  grade: string | null
  /** The grade's or rate's percent the step is divided by. */
  pct: string
  /**
   * Minutes for the operator: exact decimal text, or, where the division does not end, rounded half up to 2 decimals.
   */
  operator_min: string
  /** The same minutes as an exact-enough number, for drawing: a rounded figure is never drawn at its rounded digits. */
  operator_min_value: number
}

/** One of a station's operators, each doing the whole station's work on different pieces (parallel operators). */
export interface StationOperator {
  /** The operator's name, or null for a station the page names no operator for: then it is worked at 100%. */
  name: string | null
  rate_pct: string
  /** The station's time for this operator. */
  operator_min: string
  operator_min_value: number
  steps_operator: OperatorStep[]
}

/** One step's part of its station's cycle, as the stacked chart draws it. */
export interface CycleStep {
  op_id: string
  cycle_min: string
  /** The same minutes as an exact-enough number, for drawing. */
  cycle_min_value: number
}

export interface BalanceStation {
  number: number
  op_ids: string[]
  allowed_min: string
  /** Past the target line on its cycle. */
  over_target: boolean
  over_by_min: string
  /** Its operators, in the page's list order; one unnamed at 100% when the page names none. */
  operators: StationOperator[]
  /** 60 ÷ its output per hour, the sum over its operators of 60 ÷ that operator's time. */
  cycle_min: string
  cycle_min_value: number
  steps_cycle: CycleStep[]
  /** Per piece: the slowest station's cycle less this station's (SPEC S5); 0 at the slowest. */
  waiting_min: string
  waiting_min_value: number
  /** Its operators × the largest crew among its steps. */
  people: number
  machine_tools: string[]
}

/** One machine type's count: ((machine time per piece) × (demand)) ÷ ((available time) × (planned efficiency)). */
export interface MachineCount {
  machine_tool: string
  op_ids: string[]
  allowed_min: string
  run_min: string
  piece_min: string
  needed: string
  whole: number
}

/** A grade from the editable list: its name and the percent of the hourly target it stands for. */
export interface Grade {
  name: string
  pct: number | null
}

/** An operator as the page keeps and sends it; station null when it works no station. Several may share one. */
export interface Operator {
  name: string
  rate_pct: number | null
  station: number | null
  grades: Record<string, string>
}

export interface Skill {
  grades: Grade[]
  operators: Operator[]
}

/** What the backend refused in the operators or the grade list, named, worded by the page. */
export interface SkillProblem {
  field: 'operator' | 'grade'
  index: number
  name: string | null
  input: 'name' | 'rate_pct' | 'pct' | 'grade'
  reason: 'blank' | 'not_text' | 'too_long' | 'repeated' | 'not_a_number' | 'not_positive' | 'over_200' | 'grade_not_in_list' | 'not_a_step'
  op_id?: string
  grade?: string | null
}

export type BalanceFlag =
  | { reason: 'no_step_links' }
  | { reason: 'step_longer_than_target', op_id: string, station: number, allowed_min: string }
  | { reason: 'station_past_target', station: number, cycle_min: string, over_by_min: string }

/**
 * One station's output (backend/app/capacity.py): the sum over its operators of 60 ÷ that operator's time. Null
 * figures: no time, no limit.
 */
export interface StationCapacity {
  number: number
  operators: { name: string | null, operator_min: string }[]
  people: number
  cycle_min: string
  per_hour: string | null
  forecast_per_hour: string | null
  forecast_per_shift: string | null
}

/** The line's output from its slowest station, never the average, and the balance measures. */
export interface LineCapacity {
  bottleneck: number
  bottleneck_operators: (string | null)[]
  bottleneck_cycle_min: string
  bottleneck_people: number
  per_hour: string
  per_shift: string
  theoretical_per_hour: string
  balance_efficiency_pct: string
  forecast_per_hour: string
  forecast_per_shift: string
  per_operator_per_hour: string
  per_operator_per_shift: string
  demand_per_hour: string
  demand_per_shift: string
  covers_pct: string
  /** The forecast per shift is below the demand. */
  short: boolean
  gap_per_hour: string
  gap_per_shift: string
}

/** An actual result's efficiencies, from what the page sent. */
export interface ActualEfficiency {
  pieces_made: string
  minutes_worked: string
  off_standard_items: string[]
  off_standard_min: string
  earned_min: string
  on_standard_min: string
  on_standard_pct: string
  global_pct: string
  /** Over the scenario's available time with the line's people; null when the line has none. */
  scenario_pct: string | null
}

export interface Capacity {
  stations: StationCapacity[]
  /** Null when no station has time to work, so no output rule applies. */
  line: LineCapacity | null
  reason: 'no_station_time' | null
  inputs: { available_min: string, hours: string, efficiency: string, demand_pieces: string, operators: number, labour_min: string }
  actual: ActualEfficiency | null
}

/** An actual result as the page sends it: a blank goes as null, refused as blank, never read as 0. */
export interface Actual {
  pieces_made: number | null
  minutes_worked: number | null
  off_standard_min: (number | null)[]
}

/** What the backend refused in an actual result, named, worded by the page. */
export interface ActualProblem {
  input: 'pieces_made' | 'minutes_worked' | 'off_standard_min'
  /** The off-standard item, from 1; null for the input as a whole. */
  index: number | null
  reason: 'blank' | 'not_a_number' | 'negative' | 'not_positive' | 'too_large' | 'not_below_worked'
  total?: string
  worked?: string
  limit?: number
}

/** Stations by ranked positional weight (backend/app/balance.py), worked out by the backend, in minutes. */
export interface Balance {
  sequence: SequenceRef
  takt: TaktResult
  settings: { personal_fatigue_percent: number, machine_delay_percent: number }
  steps: BalanceStep[]
  stations: BalanceStation[]
  flags: BalanceFlag[]
  /** The bundle size the steps per bundle were spread over. */
  bundle_pieces: number
  moved: { op_id: string, from: number, to: number } | null
  people_total: number
  machines: MachineCount[]
  machine_inputs: { demand_pieces: string, available_min: string, efficiency: string }
  grades: Grade[]
  /** The operators as sent, each with its station after the move or proposal. */
  operators: Operator[]
  /** Each grade dropped because its step is no longer in its operator's station. */
  grades_dropped: DroppedGrade[]
  /** Output in pieces from the slowest station, the balance measures and the actual result (backend/app/capacity.py). */
  capacity: Capacity
}

/** A grade the backend dropped: its step is no longer in the station of the operator who had it. */
export interface DroppedGrade {
  operator: string
  op_id: string
  grade: string
}

/** A hand move the backend refused: it would put a step in an earlier station than one it must follow. */
export interface MoveProblem {
  reason: 'predecessor_later' | 'follower_earlier'
  op_id: string
  station: number
  other: string
  other_station: number
  to: number
}

/** What the backend refused in a balance file (backend/app/balance_file.py), named, worded by the page. */
export interface FileProblem {
  field: string
  reason: string
  value?: string | number | null
  key?: string
  version?: number
  open_key?: string
  open_version?: number
  limit?: number
  limit_mb?: number
  byte?: number
  check?: string
}

/** What the backend refused in a calculator's hand-off file (backend/app/handoff.py), named, worded by the page. */
export interface HandoffProblem {
  field: string
  reason: string
  value?: string | number | null
  limit?: number
  limit_mb?: number
  key?: string
}

/** A calculator's hand-off file as the backend read it: who wrote it, when, for which order, and its own notes. */
export interface HandoffFile {
  calculator: string
  format_version: number
  conventions_version: string
  app_version: string
  created_at: string
  order: { name: string, quantity: string, unit: string }
  flags: string[]
}

/**
 * The calculator's own capacity answer beside ALB-SAM's plan (backend/app/handoff.py): the calculator's figure a week
 * in its own unit, as written and rounded for display, and ALB-SAM's forecast per hour, the capacity panel's, put in
 * the calculator's week. `above` is null when ALB-SAM has no weekly figure (`plan_reason` says why).
 */
export interface HandoffComparison {
  kind: 'cutting' | 'harness'
  unit: string
  per_week: string
  limited_by: string
  hours_per_week: string | null
  efficiency_pct: string | null
  plan_per_hour: string | null
  plan_per_week: string | null
  plan_reason: 'no_station_time' | 'no_hours' | null
  above: boolean | null
}

export interface HandoffAnswer {
  file: HandoffFile
  /** Null when the comparison is skipped: `skipped` says why. */
  comparison: HandoffComparison | null
  skipped: 'no_capacity_block' | 'no_reader' | 'no_figure' | null
}

/** A balance file read back: the inputs that restore the balance, and whether its figures are the ones worked out now. */
export interface BalanceRestore {
  sequence: SequenceRef
  product_name: string
  scenario: TaktInputs
  stations: string[][]
  skill: Skill
  figures_match: boolean
  differences: string[]
}

/** The two sample t-shirt sequences the samples route loads (backend/app/samples.py). */
export const SAMPLE_KEYS = ['sample-basic-t-shirt', 'sample-placket-t-shirt'] as const

/** The line target of a number of people (backend/app/capacity.py, line_target): every person busy all the time. */
export interface LineTarget {
  people: number
  per_hour_100: string
  per_shift_100: string
  per_shift: string
  demand_per_shift: string
  /** The target per shift is below the demand. */
  short: boolean
  gap_per_shift: string
}

/** The front door's answer (backend/app/front_door.py): every figure from the engineer screens' own functions. */
export interface FrontDoorAnswer {
  sequence: SequenceRef & { product_name: string }
  people_present: number
  /** Null when no rule applies: the sequence's steps have no minutes, so there is no output and no target. */
  answer: 'yes' | 'no' | null
  people_needed: number
  people_short: number
  /** The headline's pieces a shift and gap, for the people the line has (backend/app/front_door.py, _headline): the
   * line target of the people present when they are fewer than needed ("present"), else the proposed balance's
   * forecast ("balance"). Null when no rule applies. */
  headline: { basis: 'present' | 'balance', pieces_per_shift: string, short: boolean, gap_per_shift: string } | null
  target: LineTarget | null
  forecast: { bottleneck: number, bottleneck_cycle_min: string, per_shift: string, forecast_per_shift: string, short: boolean, gap_per_shift: string } | null
  /** The balance the answer rests on: the proposed stations, one operator at 100% at each, with parallel operators at
   * each station past the target line (backend/app/front_door.py); its stacked chart. */
  balance: Balance
}

/** The front door's three file exports (backend/app/exports.py); the fourth, JSON, is the balance file. */
export const EXPORT_KINDS = ['csv', 'xlsx', 'pdf'] as const
export type ExportKind = (typeof EXPORT_KINDS)[number]

// Who is using the app (GET /api/session): in solo mode its one user, Admin, with no sign-in; in team mode the signed-in
// account, or no one yet. `may` says what each of the page's controls may do, from the backend's one permission table
// (backend/app/access.py); the page hides a control its session may not use, and the backend refuses the call anyway.
// As in the Sequence builder's frontend/src/lib/api.ts (main 621b14c), with ALB-SAM's actions, no engineer switch, and
// `demo` for the public demo, which stays in solo mode.
export const MAY_ACTIONS = ['load_sequences', 'load_samples', 'set_scenario', 'edit_balance', 'see_rates', 'edit_rates', 'manage_accounts'] as const
export type MayAction = typeof MAY_ACTIONS[number]
export interface Session {
  mode: 'solo' | 'team'
  signed_in: boolean
  role: Role | null
  name: string | null
  demo: boolean
  may: Record<MayAction, boolean>
}

export function can(session: Session | null, action: MayAction) {
  return session?.may?.[action] === true
}

/**
 * Whether this session may see and edit rates and costs (SPEC S7, D5, AC7): a PowerUser or an Admin, by the backend's
 * table (backend/app/access.py, may_see_rates). The cost view and the rate card are not shown at all to any other role.
 */
export function maySeeRates(session: Session | null) {
  return can(session, 'see_rates')
}

// An account as the Admin's screen lists it: never removed, only disabled; its password never leaves the backend.
export interface Account { id: number, name: string, role: Role, disabled: boolean, created_at: string, changed_at: string }

/** One rate of the card: a skill level (a grade's name, or null for no grade) and its cost per hour, exact text. */
export interface Rate {
  level: string | null
  per_hour: string
}

/** The rate card's latest version (backend/app/costing.py); in the public demo, placeholder rates with no version. */
export interface RateCard {
  version: number | null
  /** The currency as the user typed it; empty until typed. No currency is assumed. */
  currency: string
  rates: Rate[]
  saved_at: string | null
  /** The public demo's made-up rates, not real figures. */
  placeholder: boolean
}

/** A rate card as the page sends it: a blank rate is left out, never read as 0. */
export interface RateCardRequest {
  /** The version the page edited, null when none was saved: a save from an older one is refused (409). */
  base_version: number | null
  currency: string
  rates: { level: string | null, per_hour: number | null }[]
}

/** What the backend refused in a rate card, named, worded by the page. */
export interface RateCardProblem {
  input: 'card' | 'currency' | 'level' | 'per_hour'
  /** The rate's row, from 1; null for the card as a whole or its currency. */
  index: number | null
  level: string | null
  reason: 'malformed' | 'not_text' | 'too_long' | 'blank' | 'repeated' | 'not_a_number' | 'negative' | 'too_large'
  limit?: number
}

/** One skill level's post-balance minutes per piece, its rate and its cost per piece (null: no rate for it). */
export interface CostLevel {
  level: string | null
  min: string
  per_hour: string | null
  cost_per_piece: string | null
}

/** One operator's share of the post-balance minutes, by the level each of its steps is worked at. */
export interface CostOperator {
  station: number
  name: string | null
  /** The people this operator stands for: its station's largest crew. */
  people: number
  time_min: string
  levels: { level: string | null, level_min: string, min: string }[]
}

/** The cost view (backend/app/costing.py): cost per piece from post-balance minutes and the rate card. */
export interface Cost {
  card: RateCard | null
  volume_pieces: string
  /** Why no cost is given: no card saved, a level with minutes and no rate, or no station with time to work. */
  reason: 'no_rate_card' | 'missing_rates' | 'no_station_time' | null
  missing: (string | null)[]
  line: { per_hour: string, cycle_min: string, people: number, post_balance_min: string } | null
  operators: CostOperator[]
  levels: CostLevel[]
  cost_per_piece: string | null
  /** The cost per piece exact: its decimal in full when it ends, else a fraction ("7/75"); the cost for the volume is
   * worked from it, never from the shown cost per piece. */
  cost_per_piece_exact: string | null
  cost_for_volume: string | null
}

/** A rate card save refused because the card it was edited from is no longer the newest (409). */
export interface RateCardStale {
  base_version: number | null
  newest_version: number
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly messages: string[], readonly refused: TaktProblem[] = [], readonly moveRefused: MoveProblem[] = [], readonly skillRefused: SkillProblem[] = [], readonly actualRefused: ActualProblem[] = [], readonly fileRefused: FileProblem[] = [], readonly rateCardRefused: RateCardProblem[] = [], readonly rateCardStale: RateCardStale | null = null, readonly handoffRefused: HandoffProblem[] = []) {
    super(messages.join('; '))
  }
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }
}

// Sent on the window when the backend refuses a call for want of a sign-in (team mode, a session that ended): the app
// reads who is using it again and shows the sign-in screen (App.vue).
export const SIGNED_OUT = 'alb-sam:signed-out'
// Sent on the window when the public demo answers with a fresh copy in place of this visitor's discarded one
// (backend/app/demo.py, FRESH_HEADER): the app says so and opens its screens again on the fresh copy (App.vue).
export const FRESH_COPY = 'alb-sam:fresh-copy'
export const FRESH_HEADER = 'x-alb-sam-fresh-copy'
// Sent on the window when the public demo has no room for a copy of this visitor's (backend/app/demo.py, a 503 with
// demo_full), with detail true, and with false once an answer comes again: the page says so in its own words (DemoLine).
export const DEMO_FULL = 'alb-sam:demo-full'
let demoFull = false

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (response.headers.get(FRESH_HEADER) === '1')
    window.dispatchEvent(new Event(FRESH_COPY))
  const body = await response.json().catch(() => null)
  const full = response.status === 503 && body?.demo_full === true
  if (full !== demoFull && (full || response.ok)) {
    demoFull = full
    window.dispatchEvent(new CustomEvent(DEMO_FULL, { detail: full }))
  }
  if (!response.ok) {
    if (response.status === 401 && path !== '/api/session')
      window.dispatchEvent(new Event(SIGNED_OUT))
    // The reader's messages, the API's own words, or the framework's checks on a malformed request, in that order.
    const messages: string[] = Array.isArray(body?.errors)
      ? body.errors
      : typeof body?.detail === 'string'
        ? [body.detail]
        : Array.isArray(body?.detail)
          ? body.detail.map((item: { msg?: unknown }) => String(item?.msg ?? item))
          : [`HTTP ${response.status}`]
    const list = (name: string) => (Array.isArray(body?.[name]) ? body[name] : [])
    throw new ApiError(response.status, messages, list('refused'), list('move_refused'), list('skill_refused'), list('actual_refused'), list('balance_file_refused'), list('rate_card_refused'), body?.rate_card_stale ?? null, list('handoff_refused'))
  }
  return body as T
}

export const api = {
  session: () => call<Session>('/api/session'),
  // Team mode: signing in and out. The session's token lives only in an HttpOnly cookie the browser keeps.
  signIn: (name: string, password: string) => call<Session>('/api/session', json('POST', { name, password })),
  signOut: () => call<Session>('/api/session', { method: 'DELETE' }),
  // Team mode on, with the Admin's own account named first, or off again.
  teamOn: (name: string, password: string) => call<Session>('/api/team', json('PUT', { on: true, name, password })),
  teamOff: () => call<Session>('/api/team', json('PUT', { on: false })),
  accounts: () => call<Account[]>('/api/accounts'),
  createAccount: (name: string, role: Role, password: string) => call<Account>('/api/accounts', json('POST', { name, role, password })),
  changeAccount: (id: number, change: { role?: Role, disabled?: boolean }) => call<Account>(`/api/accounts/${id}`, json('PUT', change)),
  resetPassword: (id: number, password: string) => call<Account>(`/api/accounts/${id}/password`, json('PUT', { password })),
  // The rate card, the cost view's one input of its own (SPEC S7, D5): seen and saved only by a PowerUser or an Admin.
  rateCard: () => call<{ card: RateCard | null }>('/api/rate-card'),
  // A changed card is kept as the next version; the same card as the latest keeps none. A refused one comes back as
  // ApiError, its problems in `rateCardRefused`; one edited from a card that is no longer the newest, in
  // `rateCardStale`.
  saveRateCard: (card: RateCardRequest) => call<{ card: RateCard }>('/api/rate-card', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(card),
  }),
  // The cost view for the page's stations, operators and grades, worked out again with the rate card; never kept.
  cost: (sequence: SequenceRef, scenario: TaktInputs, stations: string[][], skill: Skill) => call<Cost>('/api/cost', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ sequence, scenario, stations, skill }),
  }),
  sequences: () => call<SequenceRow[]>('/api/sequences'),
  sequence: (key: string, version: number) =>
    call<SequenceFile>(`/api/sequences/${encodeURIComponent(key)}/${version}`),
  // The file itself goes as the body, byte for byte: the browser does not decode it first, so a file that is not UTF-8
  // or starts with a byte-order mark reaches the backend's reader as it is, and is refused there in words.
  load: (file: Blob) => call<SequenceFile>('/api/sequences', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: file,
  }),
  // Worked out and answered, never kept. A refusal comes back as ApiError, its problems in `refused`.
  takt: (inputs: TaktInputs) => call<TaktResult>('/api/takt', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(inputs),
  }),
  // Stations proposed for a loaded sequence against its scenario, with the page's operators and grades when given.
  // Worked out and answered, never kept. A refused rate, grade or name comes back as ApiError, in `skillRefused`.
  // An actual result, when given, comes back with its efficiencies; a refused one as ApiError, in `actualRefused`.
  balance: (sequence: SequenceRef, scenario: TaktInputs, skill?: Skill, actual?: Actual) => call<Balance>('/api/balance', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ sequence, scenario, ...(skill ? { skill } : {}), ...(actual ? { actual } : {}) }),
  }),
  // The page's stations worked out again, after one hand move when `move` is given (`to` one past the last station
  // makes a new one). A refused move comes back as ApiError, its problems in `moveRefused`.
  restation: (sequence: SequenceRef, scenario: TaktInputs, stations: string[][], move?: { op_id: string, to: number }, skill?: Skill, actual?: Actual) =>
    call<Balance>('/api/balance/stations', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ sequence, scenario, stations, ...(move ? { move } : {}), ...(skill ? { skill } : {}), ...(actual ? { actual } : {}) }),
    }),
  // The balance file for the page's balance, worked out again by the backend, for the page to download.
  balanceFile: (sequence: SequenceRef, scenario: TaktInputs, stations: string[][], skill: Skill) =>
    call<Record<string, unknown>>('/api/balance/file', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ sequence, scenario, stations, skill }),
    }),
  // The two sample t-shirt sequences, each loaded unless already here: the keys loaded now and those already present.
  loadSamples: () => call<{ loaded: string[], present: string[] }>('/api/samples', { method: 'POST' }),
  // The front door's answer for a released sequence, worked out and answered, never kept. A refused scenario or count
  // of people comes back as ApiError, its problems in `refused`.
  frontDoor: (sequence: SequenceRef, scenario: TaktInputs, peoplePresent: number | null) => call<FrontDoorAnswer>('/api/front-door', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ sequence, scenario, people_present: peoplePresent }),
  }),
  // The address of a front-door answer's export: the same inputs, answered again by the backend and laid out as a file,
  // with headings in the language on screen. Only an answer the backend gave is exported, so every input is a number.
  frontDoorExportUrl: (kind: ExportKind, answer: FrontDoorAnswer, lang: string) => {
    const inputs = answer.balance.takt.inputs
    const query = new URLSearchParams({
      key: answer.sequence.key,
      version: String(answer.sequence.version),
      people_present: String(answer.people_present),
      shift_min: String(inputs.shift_min),
      breaks_min: String(inputs.breaks_min),
      downtime_min: String(inputs.downtime_min),
      demand_pieces: String(inputs.demand_pieces),
      efficiency_pct: String(inputs.efficiency_pct),
      bundle_pieces: String(inputs.bundle_pieces),
      ...(inputs.packout_pieces === null ? {} : { packout_pieces: String(inputs.packout_pieces) }),
      lang,
    })
    return `/api/front-door/export/${kind}?${query}`
  },
  // A calculator's hand-off file (its text) beside a balance: the file checked, and its capacity answer beside ALB-SAM's
  // plan for the balance, worked out again by the backend. Nothing is kept. A refused file comes back as ApiError, its
  // problems in `handoffRefused`.
  compareHandoff: (file: string, sequence: SequenceRef, scenario: TaktInputs, stations: string[][], skill: Skill) =>
    call<HandoffAnswer>('/api/handoff/compare', json('POST', { file, sequence, scenario, stations, skill })),
  // A balance file read back for the open sequence's balance: refused by name, in `fileRefused`, when it is not one,
  // or balances another or an unloaded sequence version.
  readBalanceFile: (file: Blob, open: SequenceRef) =>
    call<BalanceRestore>(`/api/balance/file/read?key=${encodeURIComponent(open.key)}&version=${open.version}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: file,
    }),
}
