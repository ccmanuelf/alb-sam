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

export class ApiError extends Error {
  constructor(readonly status: number, readonly messages: string[]) {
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
    throw new ApiError(response.status, messages)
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
}
