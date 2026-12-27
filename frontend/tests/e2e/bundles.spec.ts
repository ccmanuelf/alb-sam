import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC S4, S5, D4, AC5, AC6 and AC10 through the real wiring: the page, the API's takt and balance routes, the stored
// files and back. A step whose time basis is per bundle joins the balance with its share per piece, (allowed minutes
// per bundle) ÷ (bundle size), 12 pieces unless changed; each station shows its waiting; pitch shows with the takt
// once a pack-out quantity is entered; two models are planned on one scenario, each balanced on its own, and the
// overloaded one is listed, never averaged away. No step here needs an engineer: the line leader's path, as is.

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

const target080: [string, string][] = [
  ['Shift, min', '60'],
  ['Breaks, min', '0'],
  ['Planned downtime, min', '0'],
  ['Demand, pieces', '60'],
  ['Planned efficiency, % (line losses beyond PFD)', '80'],
]

// A made-up line of steps in a row at 0% allowances, so each step's allowed minutes are the basic minutes given.
function line(key: string, name: string, minutes: number[]) {
  const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
  data.sequence = { ...data.sequence, key, product_name: name, version: 1, based_on_version: null, status: 'draft' }
  data.settings = { ...data.settings, personal_fatigue_percent: 0, machine_delay_percent: 0 }
  data.operations = minutes.map((basic, k) => ({ op_id: `M${k + 1}`, step: 10 * (k + 1), phase: 'assembly', operation: `Step M${k + 1}`, kind: 'manual', predecessors: k ? [`M${k}`] : [], method: 'typed', basic_time_min: basic, time_basis: 'per_piece', source: 'entered' }))
  delete data.flags
  return Buffer.from(JSON.stringify(data))
}

async function noSidewaysScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
}

test('a step per bundle is spread over the bundle size, 12 unless changed, and a smaller lot costs more per piece', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'product-2-v1-shared-predecessor.json', readFileSync(`${examples}valid/product-2-v1-shared-predecessor.json`))
  const form = page.getByTestId('takt-form')
  await expect(form.getByLabel('Bundle size, pieces', { exact: true })).toHaveValue('12')
  await enter(page, target080)
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()

  // S30, 1.20 basic min at 15%: 1.38 per bundle ÷ 12 = 0.115 per piece, the owner's example (SPEC, known answers).
  await expect(balance.getByTestId('per-bundle')).toHaveText('1.38 per bundle ÷ 12 pieces')
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])
  // Waiting per piece, from the slowest station, 0.715: (0.715) − (0.41) = 0.305 at station 1.
  await expect(balance.getByTestId('station-waiting')).toHaveText(['Waits 0.305 min per piece', 'Waits 0 min per piece'])
  const math = balance.getByTestId('bundle-math')
  await expect(math).toContainText('Allowed minutes per piece, S30 = ((Allowed minutes per bundle, S30) ÷ (Bundle size, pieces))')
  await expect(math).toContainText('= ((1.38) ÷ (12)) = 0.115')
  await expect(math).toContainText('= ((0.715) − (0.41)) = 0.305')

  // A bundle of 6: 1.38 ÷ 6 = 0.23 per piece. The stations are kept; station 2 is now 0.83, past the 0.80 line.
  await enter(page, [['Bundle size, pieces', '6']])
  await expect(balance.getByTestId('per-bundle')).toHaveText('1.38 per bundle ÷ 6 pieces')
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.83 min'])
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['Station 2 is at 0.83 min, past the target cycle line at 0.80 min by 0.03 min.'])
  await expect(page.getByTestId('capacity').getByTestId('capacity-bottleneck')).toContainText('cycle 0.83 min')

  // The page shows the API's own answer for the same request.
  const api = await page.request.post('/api/balance', {
    data: { sequence: { key: 'product-2', version: 1 }, scenario: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 80, bundle_pieces: 6 } },
  })
  expect(api.status()).toBe(200)
  expect((await api.json()).steps.find((step: { op_id: string }) => step.op_id === 'S30').allowed_min).toBe('0.23')

  // A bundle size of 0, or one that is not whole, is refused naming it, and the stations wait for the scenario.
  await enter(page, [['Bundle size, pieces', '0']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Bundle size, pieces: must be more than 0.'])
  await expect(balance.getByTestId('balance-waiting')).toBeVisible()
  await enter(page, [['Bundle size, pieces', '2.5']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Bundle size, pieces: must be a whole number of pieces.'])
})

test('pitch shows with the takt only once a pack-out quantity is entered: takt 1 min × 20 pieces = 20 min', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'product-1-v3.json', readFileSync(`${examples}valid/product-1-v3.json`))
  await enter(page, [...target080.slice(0, 4), ['Planned efficiency, % (line losses beyond PFD)', '85']])
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveText('1.00')
  await expect(page.getByTestId('pitch')).toHaveCount(0)

  // K-26, Lean Lexicon, "Pitch": 1 minute × 20 pieces = 20 minutes.
  await enter(page, [['Pack-out quantity, pieces', '20']])
  await expect(page.getByTestId('pitch')).toHaveText('Pitch 20.00 min: the time to make one container of 20 pieces, takt × pack-out quantity.')
  await expect(page.getByTestId('takt-math')).toContainText('Pitch, min = ((Takt, min) × (Pack-out quantity, pieces))')
  await expect(page.getByTestId('takt-math')).toContainText('= ((1) × (20)) = 20 min')

  await enter(page, [['Pack-out quantity, pieces', '2.5']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Pack-out quantity, pieces: must be a whole number of pieces.'])
  await enter(page, [['Pack-out quantity, pieces', '']])
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveText('1.00')
  await expect(page.getByTestId('pitch')).toHaveCount(0)
})

test('at 390 px a per-bundle step, its math open and the pitch line shown do not scroll sideways', async ({ page }) => {
  // Built at desktop width, then narrowed to a phone's 390 px.
  await page.goto('/#sequences')
  await open(page, 'product-2-v1-shared-predecessor.json', readFileSync(`${examples}valid/product-2-v1-shared-predecessor.json`))
  await enter(page, [...target080, ['Pack-out quantity, pieces', '20']])
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('per-bundle')).toHaveText('1.38 per bundle ÷ 12 pieces')
  const math = balance.getByTestId('bundle-math').getByTestId('math-step')
  await expect(math).toHaveCount(2)
  for (const step of await math.all())
    await expect(step).toHaveAttribute('open', '')
  await expect(page.getByTestId('pitch')).toBeVisible()

  await page.setViewportSize({ width: 390, height: 900 })
  await expect(balance.getByTestId('per-bundle')).toBeVisible()
  await expect(balance.getByTestId('bundle-math')).toContainText('= ((1.38) ÷ (12)) = 0.115')
  await expect(page.getByTestId('pitch')).toBeVisible()
  await noSidewaysScroll(page)
  await balance.getByTestId('bundle-math').scrollIntoViewIfNeeded()
  await noSidewaysScroll(page)
  await page.getByTestId('pitch').scrollIntoViewIfNeeded()
  await noSidewaysScroll(page)
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('two models on one scenario: each is balanced on its own, and the overloaded one is listed, not averaged away', async ({ page }) => {
    await page.goto('/#sequences')
    // Model A: 0.9 and 0.5 min; model B: 0.6 and 0.6 min. At the 0.80 line A's station 1 is past it; B's are not.
    // Averaged over the four stations, 0.65 min would sit within the line.
    await open(page, 'mix-b.json', line('mix-b-e2e', 'Mix B', [0.6, 0.6]))
    await open(page, 'mix-a.json', line('mix-a-e2e', 'Mix A', [0.9, 0.5]))
    await expect(page.getByTestId('shown-sequence').getByRole('heading', { level: 2 })).toHaveText('Mix A, version 1')
    await page.getByRole('button', { name: 'Plan Mix B, version 1, as another model on this scenario' }).click()
    await enter(page, target080)

    const balances = page.getByTestId('balance')
    await expect(balances).toHaveCount(2)
    await expect(balances.getByRole('heading', { level: 2 })).toHaveText(['Stations · Model: Mix A, version 1', 'Stations · Model: Mix B, version 1'])
    await balances.nth(0).getByRole('button', { name: 'Propose stations' }).click()
    await balances.nth(1).getByRole('button', { name: 'Propose stations' }).click()

    const [a, b] = [balances.nth(0), balances.nth(1)]
    await expect(a.getByTestId('station-total')).toHaveText(['Station 1: 0.9 min', 'Station 2: 0.5 min'])
    await expect(b.getByTestId('station-total')).toHaveText(['Station 1: 0.6 min', 'Station 2: 0.6 min'])
    await expect(a.getByTestId('balance-flags').getByRole('listitem')).toHaveText([
      'M1 alone takes 0.9 min, longer than the target cycle of 0.80 min, so it has station 1 to itself.',
      'Station 1 is at 0.9 min, past the target cycle line at 0.80 min by 0.1 min.',
    ])
    await expect(b.getByTestId('balance-flags')).toHaveCount(0)
    // Each model's capacity comes from its own slowest station: 60 ÷ 0.9 and 60 ÷ 0.6.
    await expect(a.getByTestId('capacity-output')).toHaveText('66.67 pieces an hour; 66.67 a shift of 60 min')
    await expect(b.getByTestId('capacity-output')).toHaveText('100 pieces an hour; 100 a shift of 60 min')
    await expect(page.getByTestId('models').getByTestId('model-line')).toHaveText([
      'Mix A, version 1, past the target line: station 1.',
      'Mix B, version 1: no station past the target line.',
    ])
    await expect(page.getByTestId('models')).not.toContainText('0.65')
    await noSidewaysScroll(page)

    // Taking model B off leaves model A as it was.
    await page.getByRole('button', { name: 'Remove Mix B, version 1, from this scenario' }).click()
    await expect(balances).toHaveCount(1)
    await expect(page.getByTestId('models')).toHaveCount(0)
    await expect(a.getByTestId('station-total')).toHaveText(['Station 1: 0.9 min', 'Station 2: 0.5 min'])
  })
})
