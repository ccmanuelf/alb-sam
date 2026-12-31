import type { App } from 'vue'
import type { Balance, FrontDoorAnswer, HandoffAnswer } from '@/lib/api'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import { i18n } from '@/i18n'
import { asText } from '@/lib/formula'
import { calculatorName, capacityText, compareRequest, flagText, handoffProblemText, planMath, planText } from '@/lib/handoff'
import en from '@/locales/en.json'
import es from '@/locales/es.json'
import CalculatorPanel from '@/screens/CalculatorPanel.vue'
import cutting from './fixtures/handoff-cutting.json'
import yes from './fixtures/front-door-yes.json'
import harness from './fixtures/handoff-harness.json'

// A calculator's capacity answer beside a balance (SPEC S8; backend/app/handoff.py). The balance is the front door's yes
// answer's, the basic t-shirt sample (fixtures/front-door-yes.json), and the two answers are the comparison route's
// own for it with each calculator's example file (backend/tests/test_handoff.py checks they still are): its forecast,
// 50 pieces an hour, × the calculators' 46 hours a week is 2300, within the cutting room's 48846.26 pieces and above
// the panel harness's 29.81 panels. The round trip through the real backend runs in tests/e2e/calculators.spec.ts.

const balance = (yes as unknown as FrontDoorAnswer).balance
const cuttingAnswer = cutting as unknown as HandoffAnswer
const harnessAnswer = harness as unknown as HandoffAnswer
const t = (locale: 'en' | 'es') => (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })
const words = { roundUp: 'round up of', larger: 'larger of', smaller: 'smaller of' }

let app: App | null = null

afterEach(() => {
  app?.unmount()
  app = null
  document.body.innerHTML = ''
  i18n.global.locale.value = 'en'
  vi.unstubAllGlobals()
})

async function settle() {
  for (let i = 0; i < 6; i++) {
    await new Promise(resolve => setTimeout(resolve, 0))
    await nextTick()
  }
}

function answering(...bodies: { status: number, body: unknown }[]) {
  const calls: { url: string, body: Record<string, unknown> }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    calls.push({ url, body: JSON.parse(String(init.body)) })
    const next = bodies[Math.min(calls.length, bodies.length) - 1]!
    return new Response(JSON.stringify(next.body), { status: next.status, headers: { 'content-type': 'application/json' } })
  }))
  return calls
}

function render(shown = ref<Balance>(balance)) {
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(CalculatorPanel, { balance: shown.value }) })
  app.use(i18n).mount(host)
  return { host, shown }
}

async function load(host: HTMLElement, name: string, text: string) {
  const input = host.querySelector<HTMLInputElement>('[data-testid="calculator-file-input"]')!
  Object.defineProperty(input, 'files', { value: [new File([text], name, { type: 'application/json' })], configurable: true })
  input.dispatchEvent(new Event('change'))
  await settle()
}

const shown = (host: HTMLElement, id: string) => host.querySelector(`[data-testid="${id}"]`)?.textContent?.replace(/\s+/g, ' ').trim()

describe('the calculator panel', () => {
  it('says the calculators are optional and that ALB-SAM governs, and asks for nothing until a file is loaded', () => {
    const calls = answering()
    const { host } = render()
    expect(shown(host, 'calculators')).toContain('The calculators are optional add-ons: ALB-SAM runs on its own without them.')
    expect(shown(host, 'calculators-precedence')).toBe(en.calculators.precedence)
    expect(host.querySelector('[data-testid="calculator-figures"]')).toBeNull()
    expect(calls).toHaveLength(0)
  })

  it('sends the file and the balance, and shows the cutting room\'s answer beside ALB-SAM\'s plan, within it', async () => {
    const calls = answering({ status: 200, body: cuttingAnswer })
    const { host } = render()
    await load(host, 'handoff.json', '{"the": "file"}')
    expect(calls).toHaveLength(1)
    expect(calls[0]!.url).toBe('/api/handoff/compare')
    expect(calls[0]!.body).toEqual({ file: '{"the": "file"}', ...compareRequest(balance) })
    expect(shown(host, 'calculator-capacity')).toBe('Cutting room: 48846.26 pieces a week, limited by crew Its answer used 46 hours a week at 80% efficiency, as its file says.')
    expect(shown(host, 'calculator-plan')).toBe('2300 pieces a week: this balance\'s forecast, 50 an hour, × the calculator\'s 46 hours a week.')
    expect(shown(host, 'calculator-flag')).toBe('ALB-SAM\'s plan is within the calculator\'s capacity.')
    expect(host.querySelector('[data-testid="calculator-flag"]')!.getAttribute('role')).toBe('status')
    expect(shown(host, 'calculator-file')).toBe('handoff.json: from the Cutting room calculator, version 0.1.0, made 2026-12-31T20:44:03+00:00, for the order Example order 1 (4800 pieces).')
    expect(host.querySelectorAll('[data-testid="calculator-notes"] li')).toHaveLength(4)
  })

  it('flags a plan above the panel harness\'s capacity, in its own unit, and in Spanish', async () => {
    answering({ status: 200, body: harnessAnswer })
    i18n.global.locale.value = 'es'
    const { host } = render()
    await load(host, 'harness.json', '{}')
    expect(shown(host, 'calculator-capacity')).toContain('Arnés de tablero: 29,81 panels por semana, limitada por Formboard area')
    expect(shown(host, 'calculator-capacity')).toContain('Su área limitante, Formboard area, usó 46 horas por semana por persona')
    expect(shown(host, 'calculator-plan')).toBe('2300 panels por semana: el pronóstico de este balanceo, 50 por hora, × las 46 horas por semana por persona del área limitante de la calculadora, Formboard area.')
    expect(shown(host, 'calculator-flag')).toContain('El plan de ALB-SAM está por encima de la capacidad de la calculadora')
    expect(host.querySelector('[data-testid="calculator-flag"]')!.getAttribute('role')).toBe('alert')
  })

  it('says a file with no capacity answer skips the comparison, and nothing else changes', async () => {
    answering({ status: 200, body: { file: cuttingAnswer.file, comparison: null, skipped: 'no_capacity_block' } })
    const { host } = render()
    await load(host, 'thread.json', '{}')
    expect(shown(host, 'calculator-skipped')).toBe('thread.json carries no capacity answer, so the comparison is skipped. Nothing else changes.')
    expect(host.querySelector('[data-testid="calculator-figures"]')).toBeNull()
  })

  it('names each problem of a refused file, and holds no file after it', async () => {
    const calls = answering({ status: 422, body: { handoff_refused: [{ field: 'format_version', reason: 'newer', value: 3 }, { field: 'capacity.labor_rate', reason: 'rate_or_cost' }] } })
    const { host, shown: current } = render()
    await load(host, 'new.json', '{}')
    const refusal = host.querySelector('[data-testid="calculator-refusal"]')!
    expect(refusal.querySelector('p')?.textContent).toBe('new.json was not loaded:')
    expect([...refusal.querySelectorAll('li')].map(li => li.textContent)).toEqual([
      'format_version: version 3 is newer than the versions 1 and 2 this app reads.',
      'capacity.labor_rate: names a rate or a cost, and a hand-off file carries minutes and quantities only.',
    ])
    current.value = { ...balance }
    await settle()
    expect(calls).toHaveLength(1)
  })

  it('compares the same file again when the balance changes, and forgets it when removed', async () => {
    const calls = answering({ status: 200, body: cuttingAnswer })
    const { host, shown: current } = render()
    await load(host, 'handoff.json', '{}')
    current.value = { ...balance }
    await settle()
    expect(calls).toHaveLength(2)
    host.querySelector<HTMLButtonElement>('[data-testid="calculator-file-remove"]')!.click()
    await settle()
    expect(host.querySelector('[data-testid="calculator-figures"]')).toBeNull()
    current.value = { ...balance }
    await settle()
    expect(calls).toHaveLength(2)
  })
})

describe('the calculator panel\'s words', () => {
  it('names the calculators and words a plan with no weekly figure', () => {
    expect(calculatorName('panel-harness-calculator', t('en'))).toBe('Panel harness')
    expect(calculatorName('another-tool', t('en'))).toBe('another-tool')
    const none = { ...cuttingAnswer.comparison!, plan_per_week: null, plan_reason: 'no_hours' as const, above: null }
    expect(planText(none, t('en'), 'en')).toBe(en.calculators.plan.no_hours)
    expect(flagText(none, t('en'))).toBeNull()
    expect(planMath(none, t('en'), words)).toEqual([])
    expect(handoffProblemText({ field: 'capacity.limiting_area', reason: 'not_an_area', value: 'Roof' }, t('es'))).toBe('capacity.limiting_area: Roof no es una de sus áreas.')
    expect(capacityText(cuttingAnswer, cuttingAnswer.comparison!, t('es'), 'es')).toBe('Sala de corte: 48846,26 piezas por semana, limitada por crew')
  })

  it('writes the guide\'s formula, bracketed, as the panel\'s math view builds it, with the backend\'s result', () => {
    for (const [locale, messages] of [['en', en], ['es', es]] as const) {
      const [built] = planMath(cuttingAnswer.comparison!, t(locale), words)
      expect(asText(built!.formula)).toBe(messages.guide.sections.calculators.formulas.plan)
      expect(asText(built!.values)).toBe('= ((50) × (46)) = 2300')
    }
  })
})
