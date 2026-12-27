import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC S7, D5 and AC7 through the real wiring: the page, the rate card and cost routes, SQLite and back, in solo mode,
// where the one user is Admin and so sees rates. The line is made up (backend/tests/test_cost.py works the same one):
// S1 0.5 min and S2 0.24 min, allowances 0%, against demand 100 in 60 min at 100%, so a target cycle of 0.6 min and
// one station each. With grade B (60%) on S2 the line makes 120 an hour, its cycle 0.5 min; 2 people × 0.5 = 1
// post-balance minute, 0.5 at no grade and 0.5 at B; at 12 and 9 an hour, 0.175 a piece (shown 0.18) and 17.50 for 100.
// The rates are made up. The two tests share the run's one database, so they run in order: the second finds the card
// the first saved.

test.describe.configure({ mode: 'serial' })

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

function line(key: string) {
  const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
  data.sequence = { ...data.sequence, key, version: 1, based_on_version: null, status: 'draft' }
  data.settings = { ...data.settings, personal_fatigue_percent: 0, machine_delay_percent: 0 }
  const op = (op_id: string, basic: number, predecessors: string[]) => ({ op_id, step: 10, phase: 'assembly', operation: `Step ${op_id}`, kind: 'manual', predecessors, method: 'typed', basic_time_min: basic, time_basis: 'per_piece', source: 'entered' })
  data.operations = [op('S1', 0.5, []), op('S2', 0.24, ['S1'])]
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

test('an Admin saves a rate card and sees the cost per piece from post-balance minutes, with the math one tap away', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'cost.json', line('cost-e2e'))
  await enter(page, [['Shift, min', '60'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '100'], ['Planned efficiency, % (line losses beyond PFD)', '100']])
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations', exact: true }).click()
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.5 min', 'Operator 2 at 100%: 0.24 min'])

  // A fresh install has no rate card: the view says so and asks for a rate for each level the minutes are worked at.
  // The page's one rate card editor sits below the balances, apart from the cost view it prices.
  const cost = page.getByTestId('cost')
  const card = page.getByTestId('rate-card')
  await expect(cost.getByRole('heading', { level: 3, name: 'Quote cost', exact: true })).toBeVisible()
  await expect(card).toHaveCount(1)
  await expect(card.getByTestId('rate-card-version')).toHaveText('No rate card yet. Type a cost per hour for each skill level and save it.')
  await expect(cost.getByTestId('cost-reason')).toHaveText('No rate card is saved yet, so no cost is given. Type a rate for no grade and save the card.')

  // Grade B on S2: Operator 2 takes 0.24 ÷ 0.6 = 0.4 min, and its minutes count at B.
  await balance.getByLabel('Grade of Operator 2 on S2', { exact: true }).selectOption('B')
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.5 min', 'Operator 2 at 100%: 0.4 min'])
  await expect(cost.getByTestId('cost-reason')).toHaveText('No rate card is saved yet, so no cost is given. Type a rate for no grade, B and save the card.')
  await expect(cost.getByTestId('cost-post-balance')).toHaveText('1 min (2 people × the line\'s cycle, 0.5 min)')

  await card.getByLabel('Currency', { exact: true }).fill('units')
  await card.getByLabel('Rate per hour, no grade', { exact: true }).fill('12')
  await card.getByLabel('Rate per hour, B', { exact: true }).fill('9')
  const save = card.getByRole('button', { name: 'Save the rate card', exact: true })
  await expect(save).toBeEnabled()
  await save.click()
  await expect(card.getByTestId('rate-card-note')).toHaveText('Saved as version 1.')
  await expect(card.getByTestId('rate-card-version')).toHaveText('Version 1')
  await expect(cost.getByTestId('cost-card-version')).toHaveText('Priced with version 1 of the rate card.')
  await expect(cost.getByTestId('cost-reason')).toHaveCount(0)
  await expect(cost.getByTestId('cost-per-piece')).toHaveText('0.18 units')
  await expect(cost.getByTestId('cost-for-volume')).toHaveText('17.50 units')
  await expect(cost.getByTestId('cost-level').first().locator('td')).toHaveText(['no grade', '0.5', '12.00 units', '0.10 units'])
  await expect(cost.getByTestId('cost-level').nth(1).locator('td')).toHaveText(['B', '0.5', '9.00 units', '0.08 units'])

  // Saving the same card again keeps no new version.
  await save.click()
  await expect(card.getByTestId('rate-card-note')).toHaveText('Nothing changed: the card stays at version 1.')

  // The math, one tap away, ends on the backend's figures; the cost for the volume is worked from the exact 0.175.
  const math = cost.getByTestId('cost-math')
  await expect(math).toBeHidden()
  const toggle = cost.getByRole('button', { name: 'Show the math', exact: true })
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await toggle.click()
  await expect(math).toBeVisible()
  await expect(cost.getByRole('button', { name: 'Hide the math', exact: true })).toHaveAttribute('aria-expanded', 'true')
  await expect(math).toContainText('Post-balance minutes per piece = ((People on the line) × (Line cycle, min))')
  await expect(math).toContainText('= ((0.175) × (100)) = 17.50')

  // The page shows the API's own answer for the same request.
  const api = await page.request.post('/api/cost', {
    data: {
      sequence: { key: 'cost-e2e', version: 1 },
      scenario: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 100, efficiency_pct: 100 },
      stations: [['S1'], ['S2']],
      skill: { operators: [{ name: 'Operator 1', rate_pct: 100, station: 1 }, { name: 'Operator 2', rate_pct: 100, station: 2, grades: { S2: 'B' } }] },
    },
  })
  expect(api.status()).toBe(200)
  expect((await api.json()).cost_for_volume).toBe('17.50')
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('in Spanish: a changed card is the next version, the cost shows with the decimal comma, no sideways scroll', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await open(page, 'cost-es.json', line('cost-e2e-es'))
    await enter(page, [['Turno, min', '60'], ['Descansos, min', '0'], ['Paro planeado, min', '0'], ['Demanda, piezas', '100'], ['Eficiencia planeada, % (pérdidas de línea más allá de PFD)', '100']])
    await page.getByTestId('balance').getByRole('button', { name: 'Proponer estaciones', exact: true }).click()

    // No grade on either step: 2 people × 0.5 min = 1 min at no grade; 1 × 12 ÷ 60 = 0.20 a piece, 20.00 for 100.
    // The first test saved version 1; the changed currency is version 2.
    const cost = page.getByTestId('cost')
    const card = page.getByTestId('rate-card')
    await expect(cost.getByRole('heading', { level: 3, name: 'Costo de cotización', exact: true })).toBeVisible()
    await expect(card.getByLabel('Tarifa por hora, sin grado', { exact: true })).toHaveValue('12')
    await card.getByLabel('Moneda', { exact: true }).fill('unidades')
    const save = card.getByRole('button', { name: 'Guardar la tarjeta de tarifas', exact: true })
    await expect(save).toBeEnabled()
    await save.click()
    await expect(card.getByTestId('rate-card-note')).toHaveText('Guardada como versión 2.')
    await expect(cost.getByTestId('cost-per-piece')).toHaveText('0,20 unidades')
    await expect(cost.getByTestId('cost-for-volume')).toHaveText('20,00 unidades')
    await cost.getByRole('button', { name: 'Ver el cálculo', exact: true }).click()
    await expect(cost.getByTestId('cost-math')).toContainText('= (((1) × (12.00)) ÷ (60)) = 0.20')
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
})
