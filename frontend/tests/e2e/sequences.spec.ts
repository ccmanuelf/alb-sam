import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// SPEC AC1 and S9 through the real wiring: the page, the API and SQLite, on the shared example files. A file that
// fails the format v1 reader is refused with a line for each problem, naming the step; a valid one loads, read only.

const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

async function pick(page: Page, path: string, name: string, buffer = readFileSync(`${examples}${path}`)) {
  await page.getByTestId('file-input').setInputFiles({ name, mimeType: 'application/json', buffer })
}

async function loadedCount(page: Page) {
  return (await (await page.request.get('/api/sequences')).json()).length
}

test('a valid file loads, shows its steps read only, and stays in the list after a reload', async ({ page }) => {
  await page.goto('/#sequences')
  await pick(page, 'valid/product-1-v3.json', 'product-1-v3.json')
  await expect(page.getByTestId('loaded-note')).toHaveText('product-1-v3.json is loaded.')
  const shown = page.getByTestId('shown-sequence')
  await expect(shown.getByRole('heading', { name: 'Product 1, version 3' })).toBeVisible()
  await expect(shown.getByRole('row', { name: /Sew side seams/ })).toBeVisible()
  await expect(page.getByTestId('step-table').locator('input')).toHaveCount(0)

  await page.reload()
  // Other shared examples may be loaded too, so the row is the one with this sequence's own Open button.
  const row = page.getByTestId('sequence-table').getByRole('row')
    .filter({ has: page.getByRole('button', { name: 'Open Product 1, version 3' }) })
  await expect(row).toContainText('3')
  await row.getByRole('button', { name: 'Open Product 1, version 3' }).click()
  await expect(page.getByTestId('shown-sequence').getByRole('heading', { name: 'Product 1, version 3' })).toBeVisible()
})

test('a bad file is refused with the step it names, and nothing is loaded from it', async ({ page }) => {
  await page.goto('/#sequences')
  const before = await loadedCount(page)
  await pick(page, 'invalid/blank-basic-time.json', 'blank-basic-time.json')
  const refusal = page.getByTestId('refusal')
  await expect(refusal).toContainText('blank-basic-time.json was not loaded.')
  await expect(refusal.getByRole('listitem')).toHaveText(['S20: basic_time_min: \'\' is not of type \'number\''])
  await expect(page.getByTestId('shown-sequence')).toHaveCount(0)
  expect(await loadedCount(page)).toBe(before)
})

test('a file that is not UTF-8 reaches the reader as it is, and is refused in words', async ({ page }) => {
  await page.goto('/#sequences')
  const before = await loadedCount(page)
  const latin1 = Buffer.from(readFileSync(`${examples}valid/product-1-v3.json`, 'utf-8').replace('Product 1', 'Pantalón 1'), 'latin1')
  await pick(page, '', 'pantalon.json', latin1)
  await expect(page.getByTestId('refusal').getByRole('listitem').first()).toContainText('file: not UTF-8 text')
  expect(await loadedCount(page)).toBe(before)
})

test('a file with several problems gets one line for each', async ({ page }) => {
  await page.goto('/#sequences')
  await pick(page, 'invalid/predecessor-loop.json', 'predecessor-loop.json')
  const items = page.getByTestId('refusal').getByRole('listitem')
  await expect(items.first()).toBeVisible()
  // The same lines the backend's reader gives, one per problem.
  const answer = await page.request.post('/api/sequences', {
    data: readFileSync(`${examples}invalid/predecessor-loop.json`, 'utf-8'),
    headers: { 'content-type': 'application/json' },
  })
  expect(answer.status()).toBe(422)
  await expect(items).toHaveText((await answer.json()).errors)
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('the screen does not scroll sideways in Spanish, with a sequence open, then with a refusal shown', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/#sequences')
    await pick(page, 'valid/product-2-v1-shared-predecessor.json', 'product-2-v1-shared-predecessor.json')
    await expect(page.getByTestId('shown-sequence')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
    await pick(page, 'invalid/unknown-predecessor.json', 'unknown-predecessor.json')
    await expect(page.getByTestId('refusal')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
})
