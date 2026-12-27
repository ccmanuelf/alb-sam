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

export class ApiError extends Error {
  constructor(readonly status: number, readonly messages: string[], readonly refused: TaktProblem[] = []) {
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
    throw new ApiError(response.status, messages, Array.isArray(body?.refused) ? body.refused : [])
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
}
