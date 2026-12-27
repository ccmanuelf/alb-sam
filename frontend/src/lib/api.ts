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
}

export type TaktInput = keyof TaktInputs

/** What the backend refused in a scenario: the input (or the result) at fault and why, worded by the page. */
export interface TaktProblem {
  input: TaktInput | 'available_min' | 'takt_min' | 'target_cycle_min' | 'scenario'
  reason: 'blank' | 'not_a_number' | 'negative' | 'not_positive' | 'over_100' | 'too_small' | 'too_large' | 'not_an_object'
  value?: number
  /** For too_large: the bound the value reached, which the page names. */
  limit?: number
}

/** Takt and the target cycle line, worked out by the backend (backend/app/takt.py), in minutes. */
export interface TaktResult {
  inputs: { [Name in TaktInput]: number }
  available_min: number
  takt_min: number
  efficiency: number
  target_cycle_min: number
  decimals: { available_min: number, takt_min: number, efficiency: number, target_cycle_min: number }
}

/** A sequence and version to balance, as the list and the open sequence name it. */
export interface SequenceRef {
  key: string
  version: number
}

/** One per-piece step of a balance, in rank order (heaviest positional weight first). */
export interface BalanceStep {
  op_id: string
  step: number
  operation: string
  kind: Operation['kind']
  basic_time_min: number
  /** Exact decimal text from the backend (backend/app/allowances.py): every digit, no trailing zeros, no exponent. */
  allowed_min: string
  weight_min: string
  rank: number
}

export interface BalanceStation {
  number: number
  op_ids: string[]
  allowed_min: string
  over_target: boolean
  over_by_min: string
}

export type BalanceFlag =
  | { reason: 'step_longer_than_target', op_id: string, station: number, allowed_min: string }
  | { reason: 'station_past_target', station: number, allowed_min: string, over_by_min: string }

/** Stations by ranked positional weight (backend/app/balance.py), worked out by the backend, in minutes. */
export interface Balance {
  sequence: SequenceRef
  takt: TaktResult
  settings: { personal_fatigue_percent: number, machine_delay_percent: number }
  steps: BalanceStep[]
  stations: BalanceStation[]
  flags: BalanceFlag[]
  left_out: { op_id: string, operation: string, reason: 'per_bundle' }[]
  moved: { op_id: string, from: number, to: number } | null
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

export class ApiError extends Error {
  constructor(readonly status: number, readonly messages: string[], readonly refused: TaktProblem[] = [], readonly moveRefused: MoveProblem[] = []) {
    super(messages.join('; '))
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    // The reader's messages, the API's own words, or the framework's checks on a malformed request, in that order.
    const messages: string[] = Array.isArray(body?.errors)
      ? body.errors
      : typeof body?.detail === 'string'
        ? [body.detail]
        : Array.isArray(body?.detail)
          ? body.detail.map((item: { msg?: unknown }) => String(item?.msg ?? item))
          : [`HTTP ${response.status}`]
    throw new ApiError(response.status, messages, Array.isArray(body?.refused) ? body.refused : [], Array.isArray(body?.move_refused) ? body.move_refused : [])
  }
  return body as T
}

export const api = {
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
  // Stations proposed for a loaded sequence against its scenario. Worked out and answered, never kept.
  balance: (sequence: SequenceRef, scenario: TaktInputs) => call<Balance>('/api/balance', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ sequence, scenario }),
  }),
  // The page's stations worked out again, after one hand move when `move` is given (`to` one past the last station
  // makes a new one). A refused move comes back as ApiError, its problems in `moveRefused`.
  restation: (sequence: SequenceRef, scenario: TaktInputs, stations: string[][], move?: { op_id: string, to: number }) =>
    call<Balance>('/api/balance/stations', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ sequence, scenario, stations, ...(move ? { move } : {}) }),
    }),
}
