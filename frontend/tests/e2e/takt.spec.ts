import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'
import { countPixels } from './helpers'

// SPEC S2, S9 and AC2 through the real wiring: the page, the API's takt route and back, for an opened example sequence.
// Takt is pure available time ÷ demand; the target cycle line sits at takt × planned efficiency (85% unless changed),
// and the band between them is labelled planned losses, not spare time. No demand is refused before any division.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

async function openExample(page: Page, name = 'product-1-v3.json') {
  await page.getByTestId('file-input').setInputFiles({ name, mimeType: 'application/json', buffer: readFileSync(`${examples}valid/${name}`) })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
}

async function enter(page: Page, values: [label: string, value: string][]) {
  const form = page.getByTestId('takt-form')
  for (const [label, value] of values)
    await form.getByLabel(label, { exact: true }).fill(value)
}

const shift480 = (demand: string): [string, string][] => [
  ['Shift, min', '480'],
  ['Breaks, min', '40'],
  ['Planned downtime, min', '0'],
  ['Demand, pieces', demand],
]

test('shift 480, break 40, downtime 0, demand 85 gives takt 5.18 and a labelled target line at 85%', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  const answer = page.getByTestId('takt').getByTestId('answer-card')
  await expect(answer.getByTestId('answer-empty')).toHaveText('Enter the shift, breaks, planned downtime and demand to see takt.')
  await expect(page.getByTestId('takt-form').getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true })).toHaveValue('85')

  await enter(page, shift480('85'))
  await expect(answer.getByTestId('answer-value')).toHaveText('5.18')
  await expect(answer.getByTestId('answer-second')).toHaveText('Target cycle 4.40 min, at 85% planned efficiency')

  // The page shows the API's own answer for the same inputs.
  const api = await page.request.post('/api/takt', {
    data: { shift_min: 480, breaks_min: 40, downtime_min: 0, demand_pieces: 85, efficiency_pct: 85 },
  })
  expect(api.status()).toBe(200)
  expect(await api.json()).toMatchObject({ available_min: 440, takt_min: 5.18, target_cycle_min: 4.4 })

  const chart = page.getByTestId('takt-chart')
  await expect(chart.getByRole('img')).toHaveAttribute('aria-label', 'Chart: takt at 5.18 min, the target cycle line at 4.40 min, and the band between them shaded as planned losses, not spare time.')
  await expect(chart.getByTestId('chart-key').getByRole('listitem')).toHaveText([
    'Dashed line: takt, 5.18 min',
    'Solid line: target cycle, 4.40 min, at 85% planned efficiency',
    'Shaded band: planned losses, not spare time',
  ])
  // The target cycle line is drawn in ink across the plot (a 2 px line, hundreds of pixels long).
  await expect.poll(() => countPixels(page, '--foreground')).toBeGreaterThan(200)

  const math = page.getByTestId('takt-math')
  await expect(math.getByTestId('formula')).toHaveText([
    'Available time, min = (((Shift, min) − (Breaks, min)) − (Planned downtime, min))= (((480) − (40)) − (0)) = 440 min',
    'Takt, min = ((Available time, min) ÷ (Demand, pieces))= ((440) ÷ (85)) = 5.18 min',
    'Planned efficiency, as a decimal = ((Planned efficiency, %) ÷ (100))= ((85) ÷ (100)) = 0.85',
    'Target cycle, min = ((Takt, min) × (Planned efficiency, as a decimal))= ((5.18) × (0.85)) = 4.4 min',
  ])
  await expect(math.getByTestId('pfd-note')).toContainText('kept apart from the personal, fatigue and machine-delay (PFD) allowances')
})

test('shift 480, breaks 0, downtime 0, demand 240 gives takt 2.00', async ({ page }) => {
  // SPEC known answer: 480 min, demand 240, takt 2.00 min, exact (Lean Enterprise Institute, Lean Lexicon, "Takt Time").
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, [['Shift, min', '480'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '240']])
  const answer = page.getByTestId('takt').getByTestId('answer-card')
  await expect(answer.getByTestId('answer-value')).toHaveText('2.00')
  await expect(answer.getByTestId('answer-second')).toHaveText('Target cycle 1.70 min, at 85% planned efficiency')
  await expect(page.getByTestId('takt-math').getByTestId('formula').nth(1)).toHaveText('Takt, min = ((Available time, min) ÷ (Demand, pieces))= ((480) ÷ (240)) = 2 min')
})

test('the efficiency shown is the one the backend used, not the typed value', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, shift480('85'))
  await page.getByTestId('takt-form').getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true }).fill('85.555')
  const answer = page.getByTestId('takt').getByTestId('answer-card')
  // 85.555 ÷ 100 is carried as 0.8556, so the target is (5.18) × (0.8556) = 4.432, shown 4.43, at 85.56%.
  await expect(answer.getByTestId('answer-second')).toHaveText('Target cycle 4.43 min, at 85.56% planned efficiency')
  await expect(page.getByTestId('chart-key').getByRole('listitem').nth(1)).toHaveText('Solid line: target cycle, 4.43 min, at 85.56% planned efficiency')
})

test('opening another sequence starts its scenario fresh', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, shift480('85'))
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveText('5.18')

  await openExample(page, 'product-2-v1-shared-predecessor.json')
  await expect(page.getByTestId('takt-form').getByLabel('Shift, min', { exact: true })).toHaveValue('')
  await expect(page.getByTestId('takt-form').getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true })).toHaveValue('85')
  await expect(page.getByTestId('takt').getByTestId('answer-empty')).toHaveText('Enter the shift, breaks, planned downtime and demand to see takt.')
})

test('a figure too large to keep its decimals is refused naming the input, not answered with an error', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, [['Shift, min', '1e30'], ['Breaks, min', '40'], ['Planned downtime, min', '0'], ['Demand, pieces', '85']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Shift, min: must be under 10,000,000,000,000, because a larger figure cannot keep its two decimals.'])

  await enter(page, [['Shift, min', '480'], ['Demand, pieces', '1e-300']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Takt comes out at 10,000,000,000,000 min or more, too large to keep its two decimals, so check the demand.'])
})

test('a changed efficiency moves the target line only, and takt stays pure', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, [['Shift, min', '60'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '60']])
  await page.getByTestId('takt-form').getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true }).fill('80')
  const answer = page.getByTestId('takt').getByTestId('answer-card')
  // Takt 60 s at 80% gives a target of 48 s (SPEC known answer), in minutes 1.00 and 0.80.
  await expect(answer.getByTestId('answer-second')).toHaveText('Target cycle 0.80 min, at 80% planned efficiency')
  await expect(answer.getByTestId('answer-value')).toHaveText('1.00')
})

test('demand 0 is refused before any division, naming the input, and nothing is shown for it', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, shift480('85'))
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveText('5.18')

  await enter(page, [['Demand, pieces', '0']])
  const refusal = page.getByTestId('takt-refusal')
  await expect(refusal.getByRole('listitem')).toHaveText(['Demand, pieces: must be more than 0.'])
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveCount(0)
  await expect(page.getByTestId('takt-chart')).toHaveCount(0)
  await expect(page.getByTestId('takt-math')).toHaveCount(0)
})

test('a blank is refused as blank, never read as 0, and breaks that take the whole shift are refused', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, [['Shift, min', '480'], ['Breaks, min', '40'], ['Demand, pieces', '85']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Planned downtime, min: enter a number. A blank is not read as 0.'])

  await enter(page, [['Planned downtime, min', '440']])
  await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Shift minus breaks minus planned downtime leaves 0.00 min. Available time must be more than 0.'])
  await expect(page.getByTestId('takt').getByTestId('answer-value')).toHaveCount(0)
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('the takt screen reads in Spanish and does not scroll sideways, with the answer and with a refusal', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await openExample(page, 'product-2-v1-shared-predecessor.json')
    await expect(page.getByRole('heading', { name: 'Takt y línea objetivo' })).toBeVisible()
    await expect(page.getByTestId('takt-form').getByLabel('Eficiencia planeada, % (pérdidas de línea más allá de PFD)', { exact: true })).toHaveValue('85')
    await enter(page, [['Turno, min', '480'], ['Descansos, min', '40'], ['Paro planeado, min', '0'], ['Demanda, piezas', '85']])

    const answer = page.getByTestId('takt').getByTestId('answer-card')
    await expect(answer.getByTestId('answer-value')).toHaveText('5,18')
    await expect(answer.getByTestId('answer-second')).toHaveText('Ciclo objetivo 4,40 min, con 85% de eficiencia planeada')
    await expect(page.getByTestId('chart-key').getByRole('listitem').last()).toHaveText('Franja sombreada: pérdidas planeadas, no tiempo de sobra')
    await expect(page.getByTestId('pfd-note')).toContainText('La eficiencia planeada se mantiene aparte')
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)

    await enter(page, [['Demanda, piezas', '0']])
    await expect(page.getByTestId('takt-refusal').getByRole('listitem')).toHaveText(['Demanda, piezas: debe ser mayor que 0.'])
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
})
