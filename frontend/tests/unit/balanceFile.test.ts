import { afterEach, describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import { balanceFileName, fileProblemText, restoredRows } from '@/lib/balanceFile'

// The balance file on the page: how it words the backend's refusals, the rows it restores and the name it saves under.
// tests/e2e/balance-file.spec.ts runs the round trip through the real backend.

const t = i18n.global.t as (key: string, values?: Record<string, unknown>) => string

afterEach(() => {
  i18n.global.locale.value = 'en'
})

describe('the balance file', () => {
  it('words the backend refusals by name, in Spanish too', () => {
    expect(fileProblemText({ field: 'format_version', reason: 'newer', value: 2 }, t)).toBe('format_version: version 2 is newer than the version 1 this app reads.')
    expect(fileProblemText({ field: 'operators[0].hourly_rate', reason: 'rate_or_cost' }, t)).toBe('operators[0].hourly_rate: names a rate or a cost, and a balance file carries minutes and quantities only.')
    expect(fileProblemText({ field: 'sequence', reason: 'other_sequence', key: 'product-1', version: 3, open_key: 'product-2', open_version: 1 }, t)).toBe('It balances product-1 version 3, not product-2 version 1, the one this balance is for.')
    i18n.global.locale.value = 'es'
    expect(fileProblemText({ field: 'sequence', reason: 'sequence_not_loaded', key: 'product-1', version: 9 }, t)).toBe('Balancea product-1 versión 9, que no está cargada: cargue primero esa versión de la secuencia.')
  })

  it('restores operator and grade rows and is named for its sequence', () => {
    expect(restoredRows({ grades: [{ name: 'A', pct: 100 }], operators: [{ name: 'Ana', rate_pct: 90, station: 1, grades: { S20: 'A' } }] })).toEqual({
      operators: [{ name: 'Ana', rate: 90, station: 1, grades: { S20: 'A' } }],
      grades: [{ name: 'A', pct: 100 }],
    })
    expect(balanceFileName('product-1', 3)).toBe('balance-product-1-v3.json')
  })
})
