import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// The in-app User Guide (CLAUDE.md › User Guide), on the real build: the Guide button in the app bar opens it, each
// section is there in English and in Spanish, the way back keeps what was open, and at phone width the page never
// scrolls sideways. The texts are read from the language files, so this checks the screen shows the guide as written.

const locales = fileURLToPath(new URL('../../src/locales/', import.meta.url))
const examples = fileURLToPath(new URL('../../../format/examples/', import.meta.url))

interface Section { title: string, body: Record<string, string>, examples: Record<string, { given: string, result: string, source: string }> }
interface Guide { open: string, heading: string, back: string, sections: Record<string, Section> }
const guide = (language: 'en' | 'es'): Guide => JSON.parse(readFileSync(`${locales}${language}.json`, 'utf8')).guide

async function expectEverySection(page: Page, language: 'en' | 'es') {
  const text = guide(language)
  const shown = page.getByTestId('user-guide')
  await expect(shown.getByRole('heading', { level: 2, name: text.heading, exact: true })).toBeVisible()
  await expect(shown.getByTestId('guide-section').getByRole('heading', { level: 3 })).toHaveText(Object.values(text.sections).map(section => section.title))
  for (const section of Object.values(text.sections)) {
    const region = shown.getByRole('region', { name: section.title, exact: true })
    await expect(region).toBeVisible()
    for (const paragraph of Object.values(section.body))
      await expect(region.getByText(paragraph, { exact: true })).toBeVisible()
    await expect(region.getByTestId('example-result')).toHaveText(Object.values(section.examples).map(example => example.result))
    await expect(region.getByTestId('example-source')).toHaveText(Object.values(section.examples).map(example => example.source))
  }
}

async function noSidewaysScroll(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
}

test('the Guide button opens the user guide, with every section in English, then in Spanish', async ({ page }) => {
  await page.goto('/#sequences')
  const button = page.getByRole('button', { name: 'Guide', exact: true })
  await expect(button).toHaveAttribute('aria-pressed', 'false')
  await button.click()
  await expect(button).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('heading', { name: 'Loaded sequences', exact: true })).toBeHidden()
  await expectEverySection(page, 'en')
  await expect(page.getByRole('heading', { level: 2, name: 'User Guide' })).toBeFocused()

  await page.getByRole('button', { name: 'Spanish' }).click()
  await expectEverySection(page, 'es')
  // The Spanish guide says the reader's refusal lines appear in English, and quotes one as the reader words it.
  await expect(page.getByTestId('user-guide')).toContainText('en inglés aun con la interfaz en español')
  const load = page.getByTestId('user-guide').getByRole('region', { name: guide('es').sections.load.title, exact: true })
  await expect(load.getByTestId('example-result').first()).toHaveText('S20: predecessor S99 is not in this file')
})

test('the way back closes the guide and keeps the sequence that was open', async ({ page }) => {
  await page.goto('/#sequences')
  await page.getByTestId('file-input').setInputFiles({ name: 'product-1-v3.json', mimeType: 'application/json', buffer: readFileSync(`${examples}valid/product-1-v3.json`) })
  await expect(page.getByTestId('shown-sequence')).toBeVisible()

  await page.getByRole('button', { name: 'Guide', exact: true }).click()
  await expect(page.getByTestId('user-guide')).toBeVisible()
  await expect(page.getByTestId('shown-sequence')).toBeHidden()

  await page.getByRole('button', { name: 'Back to the app', exact: true }).click()
  await expect(page.getByTestId('user-guide')).toHaveCount(0)
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Guide', exact: true })).toBeFocused()

  // The Guide button closes it too.
  await page.getByRole('button', { name: 'Guide', exact: true }).click()
  await page.getByRole('button', { name: 'Guide', exact: true }).click()
  await expect(page.getByTestId('user-guide')).toHaveCount(0)
  await expect(page.getByTestId('shown-sequence')).toBeVisible()
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  for (const language of ['en', 'es'] as const) {
    test(`the guide, in ${language === 'en' ? 'English' : 'Spanish'}, shows every section with no sideways scroll`, async ({ page }) => {
      await page.addInitScript(lang => localStorage.setItem('language', lang), language)
      await page.goto('/#sequences')
      await noSidewaysScroll(page)
      const button = page.getByRole('button', { name: guide(language).open, exact: true })
      const box = (await button.boundingBox())!
      expect(box.x + box.width).toBeLessThanOrEqual(390)
      await button.click()
      await expectEverySection(page, language)
      await noSidewaysScroll(page)
    })
  }
})
