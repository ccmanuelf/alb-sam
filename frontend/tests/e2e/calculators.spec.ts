import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// A calculator's capacity answer beside the balance (SPEC S8) through the real wiring: the page, the comparison route,
// the stored sequence and back. The calculators' own example files (backend/tests/fixtures/handoff/) against a line of
// one step of 0.3 min with allowances of 0%: 200 pieces an hour, a forecast of 160 at 80%, so 160 × 46 = 7360 pieces in
// the calculators' 46-hour week, within the cutting room's 48846.26 pieces and above the panel harness's 29.81 panels
// (the guide's worked examples, backend/tests/test_guide.py). No step here needs an engineer, and this file does not
// call the samples route (tests/e2e/front-door.spec.ts decides that).

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))
const handoffs = fileURLToPath(new URL('../../../backend/tests/fixtures/handoff/', import.meta.url))
const cutting = readFileSync(`${handoffs}cutting-room-handoff.json`, 'utf-8')
const harness = readFileSync(`${handoffs}panel-harness-handoff.json`, 'utf-8')

function sequence(key: string, status: 'draft' | 'released') {
  const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
  data.sequence = { ...data.sequence, key, version: 1, based_on_version: null, status }
  data.settings = { ...data.settings, personal_fatigue_percent: 0, machine_delay_percent: 0 }
  data.operations = [{ op_id: 'S1', step: 10, phase: 'assembly', operation: 'One step', kind: 'manual', predecessors: [], method: 'typed', basic_time_min: 0.3, time_basis: 'per_piece', source: 'entered' }]
  delete data.flags
  return Buffer.from(JSON.stringify(data))
}

const scenario: [string, string][] = [['Shift, min', '480'], ['Breaks, min', '0'], ['Planned downtime, min', '0'], ['Demand, pieces', '1000'], ['Planned efficiency, % (line losses beyond PFD)', '80']]

async function loadHandoff(panel: ReturnType<Page['getByTestId']>, name: string, text: string) {
  await panel.getByTestId('calculator-file-input').setInputFiles({ name, mimeType: 'application/json', buffer: Buffer.from(text) })
}

test('a calculator\'s capacity answer shows beside the balance\'s plan, flagged when the plan is above it', async ({ page }) => {
  await page.goto('/#sequences')
  await page.getByTestId('file-input').setInputFiles({ name: 'calculators-e2e.json', mimeType: 'application/json', buffer: sequence('calculators-e2e', 'draft') })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
  const form = page.getByTestId('takt-form')
  for (const [label, value] of scenario)
    await form.getByLabel(label, { exact: true }).fill(value)
  const balance = page.getByTestId('balance')
  await balance.getByRole('button', { name: 'Propose stations' }).click()
  await expect(balance.getByTestId('station')).toHaveCount(1)

  // Optional: the panel says so, and asks for nothing until a file is loaded.
  const panel = balance.getByTestId('calculators')
  await expect(panel).toContainText('The calculators are optional add-ons: ALB-SAM runs on its own without them.')
  await expect(panel.getByTestId('calculators-precedence')).toHaveText('Once a calculator\'s figures are loaded, ALB-SAM\'s own math governs every new calculation here. It may differ from the calculator, because ALB-SAM has variables or cases the calculator does not. That does not mean the calculator is wrong.')
  await expect(panel.getByTestId('calculator-figures')).toHaveCount(0)

  // The cutting room's own answer beside ALB-SAM's plan: within it.
  await loadHandoff(panel, 'handoff.json', cutting)
  await expect(panel.getByTestId('calculator-capacity')).toContainText('Cutting room: 48846.26 pieces a week, limited by crew')
  await expect(panel.getByTestId('calculator-plan')).toHaveText('7360 pieces a week: this balance\'s forecast, 160 an hour, × the calculator\'s 46 hours a week.')
  await expect(panel.getByTestId('calculator-flag')).toHaveText('ALB-SAM\'s plan is within the calculator\'s capacity.')
  // The balance's own figures are untouched: the capacity panel still shows the same forecast.
  await expect(balance.getByTestId('capacity-forecast')).toContainText('160')

  // The panel harness's answer: ALB-SAM's plan is above it, flagged.
  await loadHandoff(panel, 'example-handoff.json', harness)
  await expect(panel.getByTestId('calculator-capacity')).toContainText('Panel harness: 29.81 panels a week, limited by Formboard area')
  await expect(panel.getByTestId('calculator-capacity')).toContainText('Its limiting area, Formboard area, used 46 hours a week per person')
  await expect(panel.getByTestId('calculator-flag')).toContainText('ALB-SAM\'s plan is above the calculator\'s capacity')

  // A changed scenario: the same file is compared again with the new forecast, 200 × 0.5 = 100 an hour, 4600 a week.
  await form.getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true }).fill('50')
  await expect(panel.getByTestId('calculator-plan')).toHaveText('4600 panels a week: this balance\'s forecast, 100 an hour, × the 46 hours a week per person of the calculator\'s limiting area, Formboard area.')

  // A file with no capacity answer skips the comparison; a newer format is refused by name.
  const formatOne = JSON.parse(cutting)
  formatOne.format_version = 1
  delete formatOne.capacity
  await loadHandoff(panel, 'format-1.json', JSON.stringify(formatOne))
  await expect(panel.getByTestId('calculator-skipped')).toHaveText('format-1.json carries no capacity answer, so the comparison is skipped. Nothing else changes.')
  await loadHandoff(panel, 'format-3.json', JSON.stringify({ ...JSON.parse(cutting), format_version: 3 }))
  await expect(panel.getByTestId('calculator-refusal')).toContainText('format_version: version 3 is newer than the versions 1 and 2 this app reads.')

  // At 390 px the page never scrolls sideways.
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('the front door\'s answer takes a calculator\'s file too, in Spanish', async ({ page }) => {
  // A released version of the same line, loaded on the engineer screens; then a fresh page opens the front door in
  // Spanish, which lists it. Demand 100 at the front door's 85%: 200 × 0.85 = 170 an hour, 7820 pieces a week.
  await page.goto('/#sequences')
  await page.getByTestId('file-input').setInputFiles({ name: 'calculators-door-e2e.json', mimeType: 'application/json', buffer: sequence('calculators-door-e2e', 'released') })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
  await page.addInitScript(() => localStorage.setItem('language', 'es'))
  await page.goto('/')
  await page.reload()
  const door = page.getByTestId('front-door')
  await door.getByTestId('front-pick').selectOption('calculators-door-e2e-1')
  await door.getByLabel('Demanda de hoy, piezas', { exact: true }).fill('100')
  await door.getByLabel('Personas presentes', { exact: true }).fill('2')
  await door.getByRole('button', { name: 'Responder', exact: true }).click()
  const panel = door.getByTestId('calculators')
  await expect(panel).toBeVisible()
  await loadHandoff(panel, 'handoff.json', cutting)
  await expect(panel.getByTestId('calculator-capacity')).toContainText('Sala de corte: 48846,26 piezas por semana, limitada por crew')
  await expect(panel.getByTestId('calculator-plan')).toHaveText('7820 piezas por semana: el pronóstico de este balanceo, 170 por hora, × las 46 horas por semana de la calculadora.')
  await expect(panel.getByTestId('calculator-flag')).toHaveText('El plan de ALB-SAM está dentro de la capacidad de la calculadora.')
})
