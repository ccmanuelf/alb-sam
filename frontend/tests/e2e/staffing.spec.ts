import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC S6, D6 and AC10 through the real wiring: the page, the API's balance routes with the page's operators and grade
// list, the stored file and back. Each station gets an operator at 100%; a rate or a grade on a step changes the
// station's time for its operator, and so its cycle, which the chart and the target-line flag use; a rate the rules do
// not allow is refused by name; people come from crew sizes and machines from the formula, worked for K-06. No step
// here needs an engineer: the line leader's or planner's path, as is.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

async function open(page: Page, name: string, buffer: Buffer) {
  await page.getByTestId('file-input').setInputFiles({ name, mimeType: 'application/json', buffer })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
}

async function enter(page: Page, values: [label: string, value: string][]) {
  const form = page.getByTestId('takt-form')
  for (const [label, value] of values)
    await form.getByLabel(label, { exact: true }).fill(value)
}

// Canvas pixels in a token's color, in the stations chart only.
async function stationPixels(page: Page, name: string) {
  return page.getByTestId('balance-chart').locator('canvas').evaluate((canvas: HTMLCanvasElement, tokenName) => {
    const hex = getComputedStyle(document.documentElement).getPropertyValue(tokenName).trim()
    const full = hex.length === 4 ? `#${[...hex.slice(1)].map(digit => digit + digit).join('')}` : hex
    const color = [1, 3, 5].map(i => Number.parseInt(full.slice(i, i + 2), 16))
    const { data } = canvas.getContext('2d')!.getImageData(0, 0, canvas.width, canvas.height)
    let count = 0
    for (let i = 0; i < data.length; i += 4) {
      if (data[i + 3]! > 250 && color.every((value, c) => Math.abs(value - data[i + c]!) <= 2))
        count += 1
    }
    return count
  }, name)
}

test('operators staff the stations; a rate and a grade change the time for the operator, and a bad rate is refused', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'product-2-v1-shared-predecessor.json', readFileSync(`${examples}valid/product-2-v1-shared-predecessor.json`))
  await enter(page, [['Shift, min', '60'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '60'], ['Planned efficiency, % (line losses beyond PFD)', '80']])
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()

  // Station 1: S10 0.23 + S25 0.18; station 2: S20 0.6 + S30 0.115 (1.38 per bundle ÷ 12). Each gets an operator at
  // 100%, named by the page.
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.41 min', 'Operator 2 at 100%: 0.715 min'])
  await expect(balance.getByTestId('station-people')).toHaveText(['People: 1', 'People: 1'])
  await expect(balance.getByTestId('people-total')).toHaveText('People on the line: 2')
  await expect(balance.getByTestId('station-machines')).toHaveText(['Machines: Lockstitch', 'Machines: Lockstitch'])
  // Lockstitch: S20 0.6 + S25 0.18 = 0.78 min per piece; (0.78 × 60) ÷ (60 × 0.8) = 0.975, so 1 machine.
  await expect(balance.getByTestId('machine-row').locator('td')).toHaveText(['Lockstitch', 'S20, S25', '0.78', '0.975', '1'])
  await expect(balance.getByTestId('grade-list').getByTestId('grade-row')).toHaveCount(3)

  // Operator 2 at 90%: (0.6 ÷ 0.9) + (0.115 ÷ 0.9) = 0.794... min, shown 0.79, still within the 0.80 line.
  const second = balance.getByTestId('operator-row').nth(1)
  await second.getByLabel('Rate, %', { exact: true }).fill('90')
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.41 min', 'Operator 2 at 90%: 0.79 min'])
  await expect(balance.getByTestId('balance-flags')).toHaveCount(0)

  // Grade B on S20 for Operator 2: (0.6 ÷ 0.6) + (0.115 ÷ 0.9) = 1.128 min, shown 1.13, past the 0.80 line by 0.33,
  // flagged and drawn red.
  await balance.getByLabel('Grade of Operator 2 on S20', { exact: true }).selectOption('B')
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.41 min', 'Operator 2 at 90%: 1.13 min'])
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['Station 2 is at 1.13 min, past the target cycle line at 0.80 min by 0.33 min.'])
  await expect(balance.getByTestId('station').nth(1)).toContainText('Past the target line')
  await expect.poll(() => stationPixels(page, '--destructive')).toBeGreaterThan(500)

  // The page shows the API's own answer for the same request.
  const api = await page.request.post('/api/balance/stations', {
    data: {
      sequence: { key: 'product-2', version: 1 },
      scenario: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 80 },
      stations: [['S10', 'S25'], ['S20', 'S30']],
      skill: { operators: [{ name: 'Operator 1', rate_pct: 100, station: 1, grades: {} }, { name: 'Operator 2', rate_pct: 90, station: 2, grades: { S20: 'B' } }] },
    },
  })
  expect(api.status()).toBe(200)
  expect((await api.json()).stations.map((station: { cycle_min: string }) => station.cycle_min)).toEqual(['0.41', '1.13'])

  // A rate of 0 is refused, named; the figures stay those of the last operators the backend took.
  await second.getByLabel('Rate, %', { exact: true }).fill('0')
  await expect(balance.getByTestId('skill-refusal').getByRole('listitem')).toHaveText(['Operator 2: the rate must be more than 0%.'])
  await expect(balance.getByTestId('station-operator')).toHaveText(['Operator 1 at 100%: 0.41 min', 'Operator 2 at 90%: 1.13 min'])

  // The math view shows the grade's step with every group bracketed.
  await expect(balance.getByTestId('staffing-math')).toContainText('S20 time for its operator, min = ((Allowed minutes of S20) ÷ ((Grade B, %) ÷ (100)))')
  await expect(balance.getByTestId('staffing-math')).toContainText('= ((0.6) ÷ ((60) ÷ (100))) = 1')
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('K-06 in Spanish: 7.25 min per piece, 400 pieces, 480 min, 65% need 9.29 machines, 10 whole, no sideways scroll', async ({ page }) => {
    // A made-up line: one Lockstitch step of 6 basic minutes at 0% allowances, with 1.25 min of unattended run time.
    const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
    data.sequence = { ...data.sequence, key: 'k-06-e2e', version: 1, based_on_version: null, status: 'draft' }
    data.settings = { ...data.settings, personal_fatigue_percent: 0, machine_delay_percent: 0 }
    data.operations = [{ op_id: 'M1', step: 10, phase: 'assembly', operation: 'Machine step', kind: 'machine_held', machine_tool: 'Lockstitch', predecessors: [], crew_size: 2, method: 'typed', basic_time_min: 6, machine_run_min: 1.25, time_basis: 'per_piece', source: 'entered' }]
    delete data.flags
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await open(page, 'k-06.json', Buffer.from(JSON.stringify(data)))
    await enter(page, [['Turno, min', '480'], ['Descansos, min', '0'], ['Paro planeado, min', '0'], ['Demanda, piezas', '400'], ['Eficiencia planeada, % (pérdidas de línea más allá de PFD)', '65']])
    const balance = page.getByTestId('balance')
    await balance.getByRole('button', { name: 'Proponer estaciones' }).click()

    await expect(balance.getByTestId('machine-row').locator('td')).toHaveText(['Lockstitch', 'M1', '7,25', '9,29', '10'])
    await expect(balance.getByTestId('round-note')).toBeVisible()
    // Run time keeps the machine busy, not the operator: the station's time for its operator is the allowed 6 only.
    await expect(balance.getByTestId('station-operator')).toHaveText(['Operario 1 al 100%: 6 min'])
    await expect(balance.getByTestId('station-people')).toHaveText(['Personas: 2'])
    await expect(balance.getByTestId('people-total')).toHaveText('Personas en la línea: 2')
    await expect(balance.getByTestId('staffing-math')).toContainText('= (((7.25) × (400)) ÷ ((480) × (0.65))) = 9.29')
    await expect(balance.getByTestId('staffing-math')).toContainText('Máquinas enteras, Lockstitch')
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
})
