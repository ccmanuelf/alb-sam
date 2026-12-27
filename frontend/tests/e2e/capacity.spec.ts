import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC S1, S2 and the Expectations through the real wiring: the page, the API's balance routes with the page's actual
// result, the stored file and back. Output comes from the slowest station, never the average; the forecast below the
// demand is flagged with its gap; an actual result gives its efficiencies, and one the rules do not allow is refused by
// name. The line is K-14's, worked from the formulas in backend/app/capacity.py: steps of 0.3 and 0.33 min, one
// operator each, 576 min available, demand 1588, 80%. No step here needs an engineer.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

function line(key: string) {
  const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
  data.sequence = { ...data.sequence, key, version: 1, based_on_version: null, status: 'draft' }
  data.settings = { ...data.settings, personal_fatigue_percent: 0, machine_delay_percent: 0 }
  const op = (op_id: string, basic: number, predecessors: string[]) => ({ op_id, step: 10, phase: 'assembly', operation: `Step ${op_id}`, kind: 'manual', predecessors, method: 'typed', basic_time_min: basic, time_basis: 'per_piece', source: 'entered' })
  data.operations = [op('S1', 0.3, []), op('S2', 0.33, ['S1'])]
  delete data.flags
  return Buffer.from(JSON.stringify(data))
}

async function open(page: Page, name: string, buffer: Buffer) {
  await page.getByTestId('file-input').setInputFiles({ name, mimeType: 'application/json', buffer })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
}

async function enter(page: Page, values: [label: string, value: string][]) {
  const form = page.getByTestId('takt-form')
  for (const [label, value] of values)
    await form.getByLabel(label, { exact: true }).fill(value)
}

test('K-14: output from the slowest station, the forecast flagged below the demand, and an actual result', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'k-14.json', line('k-14-e2e'))
  await enter(page, [['Shift, min', '576'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '1588'], ['Planned efficiency, % (line losses beyond PFD)', '80']])
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()

  const capacity = page.getByTestId('capacity')
  await expect(capacity.getByTestId('capacity-station').first().locator('td')).toHaveText(['1', '1', '0.3', '200', '160', '1536'])
  await expect(capacity.getByTestId('capacity-station').nth(1).locator('td')).toHaveText(['2', '1', '0.33', '181.82', '145.45', '1396.36'])
  await expect(capacity.getByTestId('capacity-bottleneck')).toHaveText('Station 2 (Operator 2; people: 1): cycle 0.33 min')
  await expect(capacity.getByTestId('capacity-output')).toHaveText('181.82 pieces an hour; 1745.45 a shift of 576 min')
  await expect(capacity.getByTestId('capacity-theoretical')).toHaveText('190.48 pieces an hour')
  await expect(capacity.getByTestId('capacity-balance')).toHaveText('95.45%')
  await expect(capacity.getByTestId('capacity-forecast')).toHaveText('145.45 pieces an hour; 1396.36 a shift of 576 min')
  await expect(capacity.getByRole('alert').filter({ hasText: 'Below the demand' })).toContainText('short by 191.64 pieces a shift, 19.96 an hour. It covers 87.93% of the demand.')
  await expect(capacity.getByTestId('capacity-math')).toContainText('Line output per hour = smaller of ((Output per hour, station 1), (Output per hour, station 2))')
  await expect(capacity.getByTestId('capacity-math')).toContainText('= ((181.82) × (0.8)) = 145.45')

  // The page shows the API's own answer for the same request.
  const api = await page.request.post('/api/balance/stations', {
    data: {
      sequence: { key: 'k-14-e2e', version: 1 },
      scenario: { shift_min: 576, breaks_min: 0, downtime_min: 0, demand_pieces: 1588, efficiency_pct: 80 },
      stations: [['S1'], ['S2']],
    },
  })
  expect(api.status()).toBe(200)
  expect((await api.json()).capacity.line.forecast_per_shift).toBe('1396.36')

  // An actual result: 1000 pieces × 0.63 = 630 earned min; 1152 min worked, 10 + 20 off standard.
  const form = capacity.getByTestId('actual-form')
  await form.getByLabel('Pieces made', { exact: true }).fill('1000')
  await form.getByLabel('Minutes worked, all operators together', { exact: true }).fill('1152')
  await form.getByTestId('add-off-standard').click()
  await form.getByLabel('Off-standard item 1, min', { exact: true }).fill('10')
  await form.getByTestId('add-off-standard').click()
  await form.getByLabel('Off-standard item 2, min', { exact: true }).fill('20')
  await expect(form.getByTestId('actual-earned')).toHaveText('630 min')
  await expect(form.getByTestId('actual-on-standard')).toHaveText('56.15%')
  await expect(form.getByTestId('actual-global')).toHaveText('54.69%')

  // Off-standard minutes past the minutes worked: refused, naming both totals; the last figures stay.
  await form.getByLabel('Off-standard item 2, min', { exact: true }).fill('1200')
  await expect(form.getByTestId('actual-refusal').getByRole('listitem')).toHaveText(['Off-standard minutes add up to 1210, not below the 1152 minutes worked, so no minutes would be left on standard.'])
  await expect(form.getByTestId('actual-global')).toHaveText('54.69%')
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('K-22 in Spanish: 176,47 an hour against 190 is flagged with its gap, no sideways scroll', async ({ page }) => {
    const data = JSON.parse(line('k-22-e2e').toString())
    data.operations = [{ ...data.operations[0], basic_time_min: 0.34 }]
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await open(page, 'k-22.json', Buffer.from(JSON.stringify(data)))
    await enter(page, [['Turno, min', '60'], ['Descansos, min', '0'], ['Paro planeado, min', '0'], ['Demanda, piezas', '190'], ['Eficiencia planeada, % (pérdidas de línea más allá de PFD)', '100']])
    await page.getByTestId('balance').getByRole('button', { name: 'Proponer estaciones' }).click()

    const capacity = page.getByTestId('capacity')
    await expect(capacity.getByTestId('capacity-output')).toHaveText('176,47 piezas por hora; 176,47 por turno de 60 min')
    await expect(capacity.getByRole('alert').filter({ hasText: 'Por debajo de la demanda' })).toContainText('faltan 13,53 piezas por turno, 13,53 por hora')
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
})
