import type { Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

// The front door in the real build, through the real backend and its database (SPEC S1, AC8, AC10): a line leader,
// with no engineer, loads the two sample t-shirts in one tap, picks a released sequence, types the demand and the
// people present and reads yes or no, the people needed and short, the pieces short and the line target, with the
// stacked chart, in English at desktop width and in Spanish at a phone's width without sideways scroll. The known
// answer (SPEC › Known-answer checks): the basic t-shirt sample, 12 people, 480 min at 85%, line target 715.8 pieces
// (842.1 at 100%); here with the 2 decimals the backend gives. The exports download as files named for the answer.
// No other file in tests/e2e/ calls the samples route, so this file alone decides whether the samples are loaded; its
// tests run in order. Other files load released example sequences, so the front door may list those too.

test.describe.configure({ mode: 'serial' })

const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)

// The sequence list is read first: the picker or the "none released" line shows once it has come back, and only then
// does the load button's presence say whether a sample is missing.
async function loadSamplesIfOffered(page: Page, label: string) {
  await expect(page.getByTestId('front-pick').or(page.getByTestId('none-released'))).toBeVisible()
  const load = page.getByRole('button', { name: label, exact: true })
  if (await load.isVisible()) {
    await expect(load).toBeEnabled()
    await load.click()
    await expect(load).toHaveCount(0)
  }
}

async function ask(page: Page, labels: { demand: string, people: string, answer: string }, demand: string, people: string) {
  await page.getByLabel(labels.demand, { exact: true }).fill(demand)
  await page.getByLabel(labels.people, { exact: true }).fill(people)
  const answer = page.getByRole('button', { name: labels.answer, exact: true })
  await expect(answer).toBeEnabled()
  await answer.click()
}

const english = { demand: 'Demand today, pieces', people: 'People present', answer: 'Answer' }
const spanish = { demand: 'Demanda de hoy, piezas', people: 'Personas presentes', answer: 'Responder' }

test('the front door loads the samples in one tap and answers the floor question in English', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 2, name: 'Can my line make it today?', exact: true })).toBeVisible()
  const load = page.getByRole('button', { name: 'Load the sample t-shirts', exact: true })
  await expect(load).toBeEnabled()
  await load.click()
  await expect(load).toHaveCount(0)

  // The first sample is picked at once; the shift starts at the SPEC's known answer's, one tap away to change.
  const pick = page.getByRole('combobox', { name: 'Released sequence', exact: true })
  await expect(pick).toHaveValue('sample-basic-t-shirt-1')
  await expect(page.getByTestId('shift-summary')).toHaveText('Shift 480 min, breaks 0 min, planned downtime 0 min, planned efficiency 85%.')
  await expect(page.getByTestId('front-shift')).toBeHidden()
  const change = page.getByRole('button', { name: 'Change the shift', exact: true })
  await change.click()
  await expect(change).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByTestId('front-shift').getByLabel('Shift, min', { exact: true })).toHaveValue('480')
  await expect(page.getByTestId('front-shift').getByLabel('Planned efficiency, % (line losses beyond PFD)', { exact: true })).toHaveValue('85')

  await ask(page, english, '800', '12')
  await expect(page.getByRole('heading', { level: 2, name: 'Can the line make 800 pieces today with 12 people?', exact: true })).toBeVisible()
  await expect(page.getByTestId('answer-value')).toHaveText('No')
  // 12 present, 18 needed: the headline is what the 12 make by the line target.
  await expect(page.getByTestId('answer-second')).toHaveText('The 12 people present can make 715.79 pieces a shift by the line target, 84.21 short of 800. People short: 6.')
  const lines = page.getByTestId('front-lines').locator('li')
  await expect(lines).toHaveText([
    'People: the proposed balance needs 18; 12 are present, 6 short.',
    'Pieces: the proposed balance\'s forecast is 801.57 a shift, enough for 800; its slowest station, station 14, takes 0.5090015 min a piece.',
    'Line target of the 12 people present: 715.79 a shift (842.10 at 100%), 84.21 short of 800.',
  ])
  await expect(page.getByTestId('front-chart').locator('canvas')).toBeVisible()

  // The exports carry the same figures as the page.
  const csv = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Export this answer as CSV', exact: true }).click()
  const csvFile = await csv
  expect(csvFile.suggestedFilename()).toBe('front-door-sample-basic-t-shirt-v1.csv')
  const text = readFileSync((await csvFile.path())!, 'utf-8')
  expect(text).toContain('"Line target of the people present, pieces per shift",715.79')
  expect(text).toContain('"Line target at 100%, pieces per shift",842.10')
  expect(text).toContain('People needed (proposed balance),18')
  expect(text).toContain('Pieces the line target falls short of the demand,84.21')
  expect(text).toContain('Pieces short of the demand (proposed balance),0')
  expect(text).toContain('Pieces short a shift (the page\'s headline),84.21')
  expect(text).toContain('Headline worked from,Line target of the people present')
  const json = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export this answer as Balance file (JSON)', exact: true }).click()
  const jsonFile = await json
  expect(jsonFile.suggestedFilename()).toBe('balance-sample-basic-t-shirt-v1.json')
  const balance = JSON.parse(readFileSync((await jsonFile.path())!, 'utf-8'))
  expect([balance.format, balance.figures.people_total, balance.figures.forecast_per_shift]).toEqual(['alb-sam-balance', 18, '801.57'])
  await expect(page.getByTestId('front-file-note')).toHaveText('Saved as balance-sample-basic-t-shirt-v1.json.')

  // Fewer pieces with 10 people: yes.
  await ask(page, english, '400', '10')
  await expect(page.getByTestId('answer-value')).toHaveText('Yes')
  await expect(page.getByTestId('answer-second')).toHaveText('8 people needed, and the proposed balance covers the demand.')

  // The engineer screens are one tap away, and the way back.
  await page.getByRole('button', { name: 'Sequences and balance', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Loaded sequences', exact: true })).toBeVisible()
  expect(new URL(page.url()).hash).toBe('#sequences')
  await page.getByRole('button', { name: 'Front door', exact: true }).click()
  await expect(page.getByRole('heading', { level: 2, name: 'Can my line make it today?', exact: true })).toBeVisible()
})

test.describe('at phone width', () => {
  test.use({ viewport: { width: 390, height: 900 } })

  test('the front door answers in Spanish with no sideways scroll, and names a blank count of people', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 2, name: '¿Mi línea lo puede hacer hoy?', exact: true })).toBeVisible()
    await loadSamplesIfOffered(page, 'Cargar las camisetas de muestra')
    const pick = page.getByRole('combobox', { name: 'Secuencia liberada', exact: true })
    await expect(pick).toBeEnabled()
    await pick.selectOption({ label: 'Basic t-shirt (sample) · versión 1' })
    expect(await sideways(page)).toBeLessThanOrEqual(0)

    await ask(page, spanish, '800', '12')
    await expect(page.getByTestId('answer-value')).toHaveText('No')
    await expect(page.getByTestId('front-lines').locator('li[data-line="target"]'))
      .toHaveText('Meta de línea de las 12 personas presentes: 715,79 por turno (842,10 al 100%), 84,21 menos que 800.')
    await expect(page.getByTestId('answer-second')).toHaveText('Las 12 personas presentes pueden hacer 715,79 piezas por turno según la meta de línea, 84,21 menos que 800. Personas que faltan: 6.')
    expect(await sideways(page)).toBeLessThanOrEqual(0)

    await page.getByRole('button', { name: 'Cambiar el turno', exact: true }).click()
    await expect(page.getByTestId('front-shift').getByLabel('Turno, min', { exact: true })).toHaveValue('480')
    expect(await sideways(page)).toBeLessThanOrEqual(0)

    const pdfLink = page.getByRole('link', { name: 'Exportar esta respuesta como PDF', exact: true })
    await expect(pdfLink).toHaveAttribute('href', /^\/api\/front-door\/export\/pdf\?key=sample-basic-t-shirt&version=1&people_present=12&.*&lang=es$/)
    const pdf = page.waitForEvent('download')
    await pdfLink.click()
    expect((await pdf).suggestedFilename()).toBe('front-door-sample-basic-t-shirt-v1.pdf')

    await page.getByLabel(spanish.people, { exact: true }).fill('')
    const answer = page.getByRole('button', { name: spanish.answer, exact: true })
    await expect(answer).toBeEnabled()
    await answer.click()
    await expect(page.getByTestId('front-refusal').locator('li'))
      .toHaveText(['Personas presentes: escriba un número entero. Un campo vacío no se toma como 0.'])
    expect(await sideways(page)).toBeLessThanOrEqual(0)

    await page.getByRole('button', { name: 'Secuencias y balanceo', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Secuencias cargadas', exact: true })).toBeVisible()
    expect(await sideways(page)).toBeLessThanOrEqual(0)
  })

  // The other core apps and the calculators (the owner's rule of 2027-01-01): on a fresh page, at the front door's
  // foot, each released app links to its repository, each planned one shows "Planeada" with no link, and the list
  // keeps the page from scrolling sideways. A hint only: the front door above it still answers.
  test('the front door names the other apps, links the released ones and marks the planned ones, in Spanish', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('language', 'es'))
    await page.goto('/')
    const works = page.getByRole('complementary', { name: 'Funciona con las otras aplicaciones', exact: true })
    await expect(works).toBeVisible()
    await expect(works.locator('[data-group]')).toHaveCount(3)
    await expect(works.getByRole('link', { name: 'Obtener Sequence builder (se abre en una pestaña nueva)', exact: true }))
      .toHaveAttribute('href', 'https://github.com/ccmanuelf/sequence-builder')
    await expect(works.getByRole('link', { name: 'Obtener Calculadora de sala de corte (se abre en una pestaña nueva)', exact: true }))
      .toHaveAttribute('href', 'https://github.com/ccmanuelf/cutting-room-calculator')
    await expect(works.getByRole('link', { name: 'Obtener Calculadora de arnés de tablero (se abre en una pestaña nueva)', exact: true }))
      .toHaveAttribute('href', 'https://github.com/ccmanuelf/panel-harness-calculator')
    await expect(works.getByRole('link')).toHaveCount(3)
    for (const planned of ['vsmBuilder', 'layoutBuilder', 'lineSimulator']) {
      const item = works.locator(`[data-app="${planned}"]`)
      await expect(item.getByRole('link')).toHaveCount(0)
      await expect(item.getByTestId('works-planned')).toHaveText('Planeada: aún no se publica')
    }
    expect(await sideways(page)).toBeLessThanOrEqual(0)
    await expect(page.getByTestId('front-pick').or(page.getByTestId('none-released'))).toBeVisible()
  })
})
