import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// The balance file through the real wiring: the page, the API's balance file routes, the stored sequence and back.
// No step here needs an engineer.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

function sequence(key: string) {
  const data = JSON.parse(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8'))
  data.sequence = { ...data.sequence, key, version: 1, based_on_version: null, status: 'draft' }
  return Buffer.from(JSON.stringify(data))
}

async function open(page: Page, key: string) {
  await page.getByTestId('file-input').setInputFiles({ name: `${key}.json`, mimeType: 'application/json', buffer: sequence(key) })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
}

async function enter(page: Page, values: [label: string, value: string][]) {
  const form = page.getByTestId('takt-form')
  for (const [label, value] of values)
    await form.getByLabel(label, { exact: true }).fill(value)
}

const scenario: [string, string][] = [['Shift, min', '480'], ['Breaks, min', '40'], ['Planned downtime, min', '0'], ['Demand, pieces', '2000'], ['Planned efficiency, % (line losses beyond PFD)', '85']]

test('the balance file downloads the balance and, loaded back on the same sequence version, restores it', async ({ page }) => {
  await page.goto('/#sequences')
  await open(page, 'balance-file-e2e')
  await enter(page, scenario)
  await page.getByTestId('balance').getByRole('button', { name: 'Propose stations' }).click()
  await expect(page.getByTestId('station').first()).toBeVisible()

  // Written by the backend, minutes and quantities only.
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByTestId('balance-file-download').click()])
  expect(download.suggestedFilename()).toBe('balance-balance-file-e2e-v1.json')
  const text = readFileSync((await download.path())!, 'utf-8')
  const file = JSON.parse(text)
  expect([file.format, file.format_version, file.sequence.key, 'limits' in file]).toEqual(['alb-sam-balance', 1, 'balance-file-e2e', false])
  expect(text.toLowerCase()).not.toMatch(/"[^"]*(rate|cost)[^"]*":/)
  await expect(page.getByTestId('balance-file-note')).toHaveText('Saved as balance-balance-file-e2e-v1.json.')

  // A fresh page: the same sequence version opened again, the balance file restores the scenario and the stations.
  await page.reload()
  await open(page, 'balance-file-e2e')
  await page.getByTestId('balance-file-input').setInputFiles({ name: 'balance-balance-file-e2e-v1.json', mimeType: 'application/json', buffer: Buffer.from(text) })
  await expect(page.getByTestId('balance-file-note')).toHaveText('balance-balance-file-e2e-v1.json restored; its figures are the ones worked out now.')
  await expect(page.getByTestId('takt-form').getByLabel('Demand, pieces', { exact: true })).toHaveValue('2000')
  await expect(page.getByTestId('station')).toHaveCount(file.stations.length)

  // A balance file for another sequence than the open one is refused by name.
  const other = { ...file, sequence: { ...file.sequence, key: 'other-e2e' } }
  await page.getByTestId('balance-file-input').setInputFiles({ name: 'other.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(other)) })
  await expect(page.getByTestId('balance-file-refusal')).toContainText('It balances other-e2e version 1, not balance-file-e2e version 1, the one this balance is for.')

  // At 390 px the page never scrolls sideways.
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
