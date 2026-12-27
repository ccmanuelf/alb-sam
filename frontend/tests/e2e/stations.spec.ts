import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC S3, D2, AC3 and AC10 through the real wiring: the page, the API's balance routes, the stored file and back,
// for an opened example sequence and its takt scenario. Stations are proposed by ranked positional weight; a hand move
// that would put a step before one it must follow is refused naming both steps, and one that takes a station past the
// target line is made and flagged in plain words. No step here needs an engineer: the line leader's path, as is.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

async function openExample(page: Page, name = 'product-2-v1-shared-predecessor.json') {
  await page.getByTestId('file-input').setInputFiles({ name, mimeType: 'application/json', buffer: readFileSync(`${examples}valid/${name}`) })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
}

async function enter(page: Page, values: [label: string, value: string][]) {
  const form = page.getByTestId('takt-form')
  for (const [label, value] of values)
    await form.getByLabel(label, { exact: true }).fill(value)
}

// Target cycle 0.80 min: shift 60, no breaks or downtime, demand 60, planned efficiency 80%.
const target080: [string, string][] = [
  ['Shift, min', '60'],
  ['Breaks, min', '0'],
  ['Planned downtime, min', '0'],
  ['Demand, pieces', '60'],
  ['Planned efficiency, % (line losses beyond PFD)', '80'],
]

async function moveStep(page: Page, step: string, to: string, labels = { step: 'Step', to: 'To', button: 'Move' }) {
  const form = page.getByTestId('move-form')
  await form.getByLabel(labels.step, { exact: true }).selectOption(step)
  await form.getByLabel(labels.to, { exact: true }).selectOption({ label: to })
  await form.getByRole('button', { name: labels.button, exact: true }).click()
}

// Canvas pixels in a token's color, in the stations chart only (the takt chart has a canvas of its own).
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

// The stations chart is drawn on a canvas, with no element per bar to click. The test build's chart tells where it
// draws a column and a value (ChartCanvas.vue, VITE_TEST_HOOKS in playwright.config.ts), in pixels from its own
// top-left corner, which is where a click with a position lands. Asked again for every click: selecting a step adds
// the new-station column, which moves every bar.
async function clickChart(page: Page, column: number, value: number) {
  const plot = page.getByTestId('balance-chart').getByRole('img')
  const [x, y] = await plot.evaluate((element, [c, v]) => {
    const toPixel = (element as unknown as { chartPixel?: (column: number, value: number) => number[] }).chartPixel
    if (!toPixel)
      throw new Error('The chart has no test hook: build with VITE_TEST_HOOKS=1, as playwright.config.ts does')
    return toPixel(c!, v!)
  }, [column, value])
  await plot.click({ position: { x: x!, y: y! } })
}

async function noSidewaysScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
}

test('stations are proposed by ranked positional weight, with a stacked chart and the list of stations', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  const balance = page.getByTestId('balance')
  await expect(balance.getByTestId('balance-waiting')).toHaveText('Stations are balanced against a takt scenario: set one above first.')
  await expect(balance.getByTestId('propose')).toBeDisabled()

  await enter(page, target080)
  await expect(page.getByTestId('takt').getByTestId('answer-second')).toHaveText('Target cycle 0.80 min, at 80% planned efficiency')
  await balance.getByRole('button', { name: 'Propose stations' }).click()

  // S10 0.23 (weight 1.125), S20 0.6, S25 0.18, and S30, per bundle, 1.38 ÷ 12 = 0.115 per piece: S10 to station 1;
  // S20 would make it 0.83, so station 2; S25 after S10 makes station 1 0.41; S30 after S20 makes station 2 0.715.
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])
  await expect(balance.getByTestId('station').first().getByTestId('station-step')).toHaveText([/^\s*S10\s*Match front and back\s*0\.23\s*1\.125\s*0\.23\s*At the rate\s*A\s*B\s*C\s*$/, /^\s*S25\s*Sew label\s*0\.18\s*0\.295\s*0\.18\s*At the rate\s*A\s*B\s*C\s*$/])
  await expect(balance.getByTestId('station').nth(1).getByTestId('station-step').nth(1)).toHaveText(/^\s*S30\s*Tie and pass bundle\s*0\.115\s*1\.38 per bundle ÷ 12 pieces\s*0\.115\s*0\.115\s*At the rate\s*A\s*B\s*C\s*$/)
  await expect(balance.getByTestId('station-waiting')).toHaveText(['Waits 0.305 min per piece', 'Waits 0 min per piece'])
  await expect(balance.getByTestId('balance-settings')).toHaveText('Allowed minutes from the file: basic minutes plus 15% personal and fatigue, and for machine steps 5% machine delay too. Steps per bundle are spread over a bundle of 12 pieces (set beside the scenario).')
  await expect(balance.getByTestId('balance-flags')).toHaveCount(0)
  await expect(balance.getByRole('button', { name: 'Propose again' })).toBeVisible()

  // The page shows the API's own answer for the same request.
  const api = await page.request.post('/api/balance', {
    data: { sequence: { key: 'product-2', version: 1 }, scenario: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 60, efficiency_pct: 80 } },
  })
  expect(api.status()).toBe(200)
  expect((await api.json()).stations.map((station: { op_ids: string[] }) => station.op_ids)).toEqual([['S10', 'S25'], ['S20', 'S30']])

  const chart = balance.getByTestId('balance-chart')
  await expect(chart.getByRole('img')).toHaveAttribute('aria-label', 'Stacked chart: 2 stations, each bar a station\'s cycle with its steps stacked, with takt at 1.00 min and the target cycle line at 0.80 min.')
  await expect(chart.getByTestId('balance-key').getByRole('listitem')).toHaveText([
    'Each bar is a station\'s cycle, its steps stacked at their part of it (with one operator, their minutes for that operator); a red bar is past the target line',
    'Dashed line: takt, 1.00 min',
    'Solid line: target cycle, 0.80 min',
  ])
  // The bars are drawn in the main bar color, none in red, and the target line in ink.
  await expect.poll(() => stationPixels(page, '--chart-1')).toBeGreaterThan(500)
  expect(await stationPixels(page, '--destructive')).toBe(0)
  await expect.poll(() => stationPixels(page, '--foreground')).toBeGreaterThan(200)
})

test('a move that breaks a predecessor is refused naming both steps, and one past the target line is made and flagged', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, target080)
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])

  // S10 to station 2 would put it after S25, which must follow it.
  await moveStep(page, 'S10', 'Station 2')
  await expect(balance.getByTestId('move-refusal').getByRole('listitem')).toHaveText(['S10 cannot go to station 2: S25, which must follow it, is in station 1.'])
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])

  // S20 to station 1 is allowed (S10 is there) and takes it to 1.01 min, past the 0.80 line; S30 stays in station 2.
  await moveStep(page, 'S20', 'Station 1')
  await expect(balance.getByTestId('moved-note')).toHaveText('S20 moved to station 1.')
  await expect(balance.getByTestId('move-refusal')).toHaveCount(0)
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 1.01 min', 'Station 2: 0.115 min'])
  await expect(balance.getByTestId('station').first()).toContainText('Past the target line')
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['Station 1 is at 1.01 min, past the target cycle line at 0.80 min by 0.21 min.'])
  await expect.poll(() => stationPixels(page, '--destructive')).toBeGreaterThan(500)

  // S25 to a new station would put it after S30, which must follow it; to station 2, beside S30, it is made.
  await moveStep(page, 'S25', 'A new station')
  await expect(balance.getByTestId('move-refusal').getByRole('listitem')).toHaveText(['S25 cannot go to station 3: S30, which must follow it, is in station 2.'])
  await moveStep(page, 'S25', 'Station 2')
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.83 min', 'Station 2: 0.295 min'])
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['Station 1 is at 0.83 min, past the target cycle line at 0.80 min by 0.03 min.'])
})

test('a step is moved on the chart itself: a click selects its segment, a click on another bar moves it there', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, target080)
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])
  const selection = balance.getByTestId('chart-selection')
  const none = 'To move a step on the chart, click its segment, then another station\'s bar or New station.'
  await expect(selection).toHaveText(none)
  // Nothing is drawn in the selected color before a step is selected.
  expect(await stationPixels(page, '--primary')).toBe(0)

  // Station 1 is S10 (0 to 0.23) with S25 above it (0.23 to 0.41); station 2 is S20 (0 to 0.6) with S30 above it
  // (0.6 to 0.715). A click in the middle
  // of S25 selects it: the segment turns cobalt, its row is marked, and a new-station column appears.
  await clickChart(page, 0, 0.32)
  await expect(selection).toHaveText('S25 selected, in station 1: click another station\'s bar, or New station, to move it there. Escape, or a click on it again, clears the selection.')
  await expect.poll(() => stationPixels(page, '--primary')).toBeGreaterThan(200)
  await expect(balance.locator('tr.chosen')).toHaveText(/S25/)

  // Escape clears it; so does a second click on the same segment.
  await page.keyboard.press('Escape')
  await expect(selection).toHaveText(none)
  await expect.poll(() => stationPixels(page, '--primary')).toBe(0)
  await clickChart(page, 0, 0.32)
  await expect(selection).toContainText('S25 selected')
  await clickChart(page, 0, 0.32)
  await expect(selection).toHaveText(none)

  // S20 selected, then a click on station 1's bar: allowed (S10 is there), and it takes station 1 past the line.
  await clickChart(page, 1, 0.3)
  await expect(selection).toContainText('S20 selected, in station 2')
  await clickChart(page, 0, 0.1)
  await expect(balance.getByTestId('moved-note')).toHaveText('S20 moved to station 1.')
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 1.01 min', 'Station 2: 0.115 min'])
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['Station 1 is at 1.01 min, past the target cycle line at 0.80 min by 0.21 min.'])
  await expect(selection).toHaveText(none)

  // A move that would break a predecessor is refused there too: S10 to station 2 would put it after S25 and S20.
  // Station 1 now stacks S10 (0 to 0.23), S20 (0.23 to 0.83) and S25 (0.83 to 1.01); station 2 holds S30 (0 to 0.115).
  await clickChart(page, 0, 0.1)
  await expect(selection).toContainText('S10 selected, in station 1')
  await clickChart(page, 1, 0.05)
  await expect(balance.getByTestId('move-refusal').getByRole('listitem')).toHaveText([
    'S10 cannot go to station 2: S20, which must follow it, is in station 1.',
    'S10 cannot go to station 2: S25, which must follow it, is in station 1.',
  ])
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 1.01 min', 'Station 2: 0.115 min'])

  // S25 to station 2's bar: made, and station 1 drops to 0.83.
  await clickChart(page, 0, 0.92)
  await expect(selection).toContainText('S25 selected, in station 1')
  await clickChart(page, 1, 0.05)
  await expect(balance.getByTestId('moved-note')).toHaveText('S25 moved to station 2.')
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.83 min', 'Station 2: 0.295 min'])
})

test('a step longer than the target cycle gets a station of its own, flagged', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page, 'product-1-v3.json')
  // Target 0.50 min: shift 50, demand 100, efficiency 100%. S20 takes 0.6 min; S30, 0.115 per piece, follows it and
  // can't join it within the target, so it opens station 3.
  await enter(page, [['Shift, min', '50'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '100'], ['Planned efficiency, % (line losses beyond PFD)', '100']])
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.23 min', 'Station 2: 0.6 min', 'Station 3: 0.115 min'])
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText([
    'S20 alone takes 0.6 min, longer than the target cycle of 0.50 min, so it has station 2 to itself.',
    'Station 2 is at 0.6 min, past the target cycle line at 0.50 min by 0.1 min.',
  ])
})

test('a changed scenario keeps the stations and flags them against the new target line', async ({ page }) => {
  await page.goto('/#sequences')
  await openExample(page)
  await enter(page, target080)
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])

  // Efficiency 50%: the target line falls to 0.50 min; station 2 is now past it.
  await enter(page, [['Planned efficiency, % (line losses beyond PFD)', '50']])
  // S20 now takes longer than the target cycle on its own, in the station it shares with S30, flagged for that too.
  await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText([
    'S20 alone takes 0.6 min, longer than the target cycle of 0.50 min, in station 2, which holds other steps too.',
    'Station 2 is at 0.715 min, past the target cycle line at 0.50 min by 0.215 min.',
  ])
  await expect(balance.getByTestId('station-total')).toHaveText(['Station 1: 0.41 min', 'Station 2: 0.715 min'])

  // While the scenario is refused, the stations wait for it.
  await enter(page, [['Demand, pieces', '0']])
  await expect(balance.getByTestId('balance-waiting')).toBeVisible()
  await expect(balance.getByTestId('station')).toHaveCount(0)
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('stations read in Spanish, a refusal and a flag too, and the page does not scroll sideways', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await openExample(page)
    await enter(page, [['Turno, min', '60'], ['Descansos, min', '0'], ['Paro planeado, min', '0'], ['Demanda, piezas', '60'], ['Eficiencia planeada, % (pérdidas de línea más allá de PFD)', '80']])
    const balance = page.getByTestId('balance')
    await expect(balance.getByRole('heading', { name: 'Estaciones', exact: true })).toBeVisible()
    await balance.getByRole('button', { name: 'Proponer estaciones' }).click()
    await expect(balance.getByTestId('station-total')).toHaveText(['Estación 1: 0,41 min', 'Estación 2: 0,715 min'])
    await expect(balance.getByTestId('per-bundle')).toHaveText('1,38 por bulto ÷ 12 piezas')
    await expect(balance.getByTestId('station-waiting')).toHaveText(['Espera 0,305 min por pieza', 'Espera 0 min por pieza'])
    await noSidewaysScroll(page)

    const labels = { step: 'Paso', to: 'A', button: 'Mover' }
    await moveStep(page, 'S10', 'Estación 2', labels)
    await expect(balance.getByTestId('move-refusal').getByRole('listitem')).toHaveText(['S10 no puede ir a la estación 2: S25, que debe ir después, está en la estación 1.'])
    await noSidewaysScroll(page)

    await moveStep(page, 'S20', 'Estación 1', labels)
    await expect(balance.getByTestId('balance-flags').getByRole('listitem')).toHaveText(['La estación 1 está en 1,01 min, pasa la línea del ciclo objetivo de 0,80 min por 0,21 min.'])
    await expect(balance.getByTestId('station').first()).toContainText('Pasa la línea objetivo')
    await noSidewaysScroll(page)
  })
})
