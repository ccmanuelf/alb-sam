import type { Balance, Cost, RateCard } from '@/lib/api'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick } from 'vue'
import { i18n } from '@/i18n'
import { maySeeRates } from '@/lib/api'
import { costMath, gradesOf, rateCardRequest, rateProblemText, rateRows, withCurrency } from '@/lib/cost'
import { asText } from '@/lib/formula'
import { provideRateCard } from '@/lib/rateCard'
import { setSession } from '@/lib/session'
import CostPanel from '@/screens/CostPanel.vue'
import RateCardEditor from '@/screens/RateCardEditor.vue'
import { SOLO, sessionAs } from './sessionFixture'

// The quote cost view (SPEC S7, D5, AC7): who sees it, the rate card's rows and request, the math view's bracketed
// formulas, and the panel drawn for each role. The cost below is the cost route's own answer for a made-up line
// (backend/tests/test_cost.py, test_the_cost_per_piece_comes_from_post_balance_minutes_at_each_level): S1 0.5 min at
// Operator 1's rate, S2 0.24 min at grade B (60%), rates 12 and 9 an hour, 1000 pieces. The real round trip runs in
// tests/e2e/cost.spec.ts.

const t = (locale: 'en' | 'es') => (key: string, values?: Record<string, unknown>) => i18n.global.t(key, values ?? {}, { locale })
const words = { roundUp: 'round up of', larger: 'larger of', smaller: 'smaller of' }

const card: RateCard = { version: 1, currency: 'units', rates: [{ level: null, per_hour: '12' }, { level: 'B', per_hour: '9' }], saved_at: '2026-12-27T00:00:00Z', placeholder: false }
const cost: Cost = {
  card,
  volume_pieces: '1000',
  reason: null,
  missing: [],
  line: { per_hour: '120', cycle_min: '0.5', people: 2, post_balance_min: '1' },
  operators: [
    { station: 1, name: 'Operator 1', people: 1, time_min: '0.5', levels: [{ level: null, level_min: '0.5', min: '0.5' }] },
    { station: 2, name: 'Operator 2', people: 1, time_min: '0.4', levels: [{ level: 'B', level_min: '0.4', min: '0.5' }] },
  ],
  levels: [{ level: null, min: '0.5', per_hour: '12.00', cost_per_piece: '0.10' }, { level: 'B', min: '0.5', per_hour: '9.00', cost_per_piece: '0.08' }],
  cost_per_piece: '0.18',
  cost_per_piece_exact: '0.175',
  cost_for_volume: '175.00',
}
const grades = [{ name: 'A', pct: 100 }, { name: 'B', pct: 60 }, { name: 'C', pct: 40 }]

describe('who sees rates', () => {
  it('is a PowerUser or an Admin, and nobody without a session', () => {
    const roles = ['reader', 'creator', 'poweruser', 'admin'] as const
    expect(roles.filter(role => maySeeRates(sessionAs(role)))).toEqual(['poweruser', 'admin'])
    expect(maySeeRates(SOLO)).toBe(true)
    expect(maySeeRates(null)).toBe(false)
  })
})

describe('the rate card on the page', () => {
  it('has a row for no grade, each grade, and any level only the saved card holds', () => {
    expect(rateRows(null, grades)).toEqual([{ level: null, rate: '' }, { level: 'A', rate: '' }, { level: 'B', rate: '' }, { level: 'C', rate: '' }])
    const kept = { ...card, rates: [...card.rates, { level: 'D', per_hour: '5.5' }] }
    expect(rateRows(kept, grades)).toEqual([{ level: null, rate: '12' }, { level: 'A', rate: '' }, { level: 'B', rate: '9' }, { level: 'C', rate: '' }, { level: 'D', rate: '5.5' }])
  })

  it('sends the version it was edited from and each rate typed, and leaves a blank one out, never as 0', () => {
    expect(rateCardRequest(1, 'units', [{ level: null, rate: 12 }, { level: 'A', rate: '' }, { level: 'B', rate: '9.5' }, { level: 'C', rate: '  ' }])).toEqual({
      base_version: 1,
      currency: 'units',
      rates: [{ level: null, per_hour: 12 }, { level: 'B', per_hour: 9.5 }],
    })
  })

  it('words each refusal by its level, in each language', () => {
    expect(rateProblemText({ input: 'per_hour', index: 2, level: 'B', reason: 'negative' }, t('en'), 'en')).toBe('B: a rate cannot be below 0.')
    expect(rateProblemText({ input: 'per_hour', index: 1, level: null, reason: 'blank' }, t('es'), 'es')).toBe('sin grado: escriba una tarifa.')
    expect(rateProblemText({ input: 'currency', index: null, level: null, reason: 'too_long', limit: 40 }, t('en'), 'en')).toBe('The currency is longer than 40 characters.')
  })

  it('shows a cost with the currency as typed beside it, and none while none is typed', () => {
    expect(withCurrency('175.00', 'units', 'en')).toBe('175.00 units')
    expect(withCurrency('175.00', '', 'es')).toBe('175,00')
  })
})

describe('the math behind the cost', () => {
  it('brackets every group, numerator and denominator each in its own, and ends on the backend\'s figures', () => {
    const steps = costMath(cost, t('en'), words)
    expect(steps.map(step => step.title)).toEqual(['Post-balance minutes', 'Minutes at each skill level', 'Cost per piece'])
    const [post, levels, priced] = steps
    expect(post!.formulas.map(f => asText(f.formula))).toEqual([
      'Line cycle, min = ((60) ÷ (Line output per hour))',
      'Post-balance minutes per piece = ((People on the line) × (Line cycle, min))',
    ])
    expect(levels!.formulas.map(f => asText(f.formula))[1]).toBe(
      'Station 2, Operator 2, at B, min = (((People per operator) × (Line cycle, min)) × ((Minutes on steps at B) ÷ (Operator\'s time, min)))',
    )
    expect(asText(levels!.formulas[1]!.values)).toBe('= (((1) × (0.5)) × ((0.4) ÷ (0.4))) = 0.5')
    expect(priced!.formulas.map(f => asText(f.values))).toEqual([
      '= (((0.5) × (12.00)) ÷ (60)) = 0.10',
      '= (((0.5) × (9.00)) ÷ (60)) = 0.08',
      '= ((0.10) + (0.08)) = 0.18',
      // The cost for the volume is worked from the exact cost per piece, not the shown 0.18.
      '= ((0.175) × (1000)) = 175.00',
    ])
  })

  it('stops at the minutes when no cost is given', () => {
    const missing: Cost = { ...cost, reason: 'missing_rates', missing: ['B'], cost_per_piece: null, cost_per_piece_exact: null, cost_for_volume: null }
    expect(costMath(missing, t('en'), words).map(step => step.title)).toEqual(['Post-balance minutes', 'Minutes at each skill level'])
  })
})

describe('the cost panel and the page\'s one rate card editor', () => {
  const balanceOf = (key: string, names: string[]) => ({
    sequence: { key, version: 1 },
    takt: { inputs: { shift_min: 60, breaks_min: 0, downtime_min: 0, demand_pieces: 1000, efficiency_pct: 100, bundle_pieces: 12, packout_pieces: null } },
    stations: [{ op_ids: ['S1'] }, { op_ids: ['S2'] }],
    grades: names.map(name => ({ name, pct: 100 })),
    operators: [],
  }) as unknown as Balance
  const balance = balanceOf('k', ['A', 'B', 'C'])

  // What a test's made-up backend answers: a path's answer, or a function of the request for one that changes.
  type Answer = unknown | ((init: RequestInit | undefined) => { status: number, body: unknown })
  interface Asked { path: string, method: string, body: unknown }

  // The engineer screens' shape (screens/SequenceList.vue): a page that shares one rate card, a cost view for each
  // balance and one editor below them for every grade they use.
  function page(balances: Balance[]) {
    return defineComponent({
      setup() {
        provideRateCard()
        return () => h('div', [...balances.map(b => h(CostPanel, { balance: b })), h(RateCardEditor, { grades: gradesOf(balances) })])
      },
    })
  }

  async function settle() {
    for (let i = 0; i < 8; i++) {
      await new Promise(resolve => setTimeout(resolve, 0))
      await nextTick()
    }
  }

  async function draw(answers: Record<string, Answer>, component: unknown = page([balance])) {
    const asked: Asked[] = []
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      asked.push({ path, method, body: init?.body ? JSON.parse(String(init.body)) : null })
      const answer = answers[`${method} ${path}`] ?? answers[path]
      const { status, body } = typeof answer === 'function' ? answer(init) : { status: 200, body: answer }
      return new Response(JSON.stringify(body), { status })
    })
    const host = document.createElement('div')
    document.body.append(host)
    createApp({ render: () => h(component as never) }).use(i18n).mount(host)
    await settle()
    return { host, asked }
  }

  const text = (host: HTMLElement, id: string) => [...host.querySelectorAll(`[data-testid="${id}"]`)].map(node => node.textContent?.trim())

  afterEach(() => {
    vi.unstubAllGlobals()
    setSession(null)
    document.body.innerHTML = ''
  })

  it('draws nothing for a role that may not see rates, and never asks for them', async () => {
    const { host, asked } = await draw({ '/api/session': sessionAs('creator') })
    expect(host.querySelector('[data-testid="cost"]')).toBeNull()
    expect(host.querySelector('[data-testid="rate-card"]')).toBeNull()
    // The page asks once for the session, however many screens share it.
    expect(asked.map(call => call.path)).toEqual(['/api/session'])
  })

  it('shows an Admin the cost per piece and for the volume, with the currency', async () => {
    const { host } = await draw({ '/api/session': SOLO, '/api/rate-card': { card }, '/api/cost': cost })
    expect(host.querySelector('[data-testid="cost-per-piece"]')?.textContent).toBe('0.18 units')
    expect(host.querySelector('[data-testid="cost-for-volume"]')?.textContent).toBe('175.00 units')
    expect(text(host, 'rate-card-version')).toEqual(['Version 1'])
    expect(text(host, 'cost-card-version')).toEqual(['Priced with version 1 of the rate card.'])
    expect(host.querySelector('[data-testid="cost-placeholder"]')).toBeNull()
  })

  it('labels the public demo\'s placeholder rates and offers no save', async () => {
    const placeholder: RateCard = { version: null, currency: '', rates: [{ level: null, per_hour: '10' }], saved_at: null, placeholder: true }
    const { host } = await draw({ '/api/session': SOLO, '/api/rate-card': { card: placeholder }, '/api/cost': { ...cost, card: placeholder } })
    expect(host.querySelector('[data-testid="cost-placeholder"]')?.textContent).toContain('Placeholder rates, not real figures')
    expect(host.querySelector('[data-testid="rate-card-save"]')).toBeNull()
    expect([...host.querySelectorAll('[data-testid="rate-card"] input')].every(input => (input as HTMLInputElement).disabled)).toBe(true)
  })

  it('shows its error, never a half-drawn cost, when the cost answer fails or is not a cost', async () => {
    const malformed = await draw({ '/api/session': SOLO, '/api/rate-card': { card }, '/api/cost': { sequence: { key: 'k', version: 1 }, stations: [] } })
    expect([...malformed.host.querySelectorAll('[data-testid="cost-failure"] li')].map(node => node.textContent)).toEqual(['The cost could not be read: the backend\'s answer is not a cost.'])
    expect(malformed.host.querySelector('[data-testid="cost-figures"]')).toBeNull()
    expect(malformed.host.querySelector('[data-testid="cost-levels"]')).toBeNull()
    document.body.innerHTML = ''
    setSession(null)
    const refused = await draw({ '/api/session': SOLO, '/api/rate-card': { card }, '/api/cost': () => ({ status: 500, body: { detail: 'boom' } }) })
    expect(refused.host.querySelector('[data-testid="cost-failure"]')).not.toBeNull()
    expect(refused.host.querySelector('[data-testid="cost-figures"]')).toBeNull()
  })

  // The page follows the session answer's own two actions for the card: see_rates to show it, edit_rates to save it.
  // Today's table (backend/app/access.py) gives both to the same roles; a session that may see and not change shows
  // the card read-only, with no save, and never posts one.
  it('shows the card read-only, with no save, to a session that may see rates and not change them', async () => {
    const viewer = sessionAs('poweruser')
    viewer.may = { ...viewer.may, edit_rates: false }
    const { host, asked } = await draw({ '/api/session': viewer, '/api/rate-card': { card }, '/api/cost': cost })
    expect(host.querySelector('[data-testid="cost-per-piece"]')?.textContent).toBe('0.18 units')
    expect(text(host, 'rate-card-version')).toEqual(['Version 1'])
    expect(host.querySelector('[data-testid="rate-card-save"]')).toBeNull()
    const inputs = [...host.querySelectorAll<HTMLInputElement>('[data-testid="rate-card"] input')]
    expect(inputs.length).toBeGreaterThan(0)
    expect(inputs.every(input => input.disabled)).toBe(true)
    host.querySelector('[data-testid="rate-card"] form')!.dispatchEvent(new Event('submit', { cancelable: true }))
    await settle()
    expect(asked.filter(call => call.method === 'POST' && call.path === '/api/rate-card')).toEqual([])
  })

  // Two models on one page: one editor with every grade either uses, and a save prices both cost views again with the
  // new version. The second model's cost is made up: whatever the card, 0.30 a piece, so each view shows its own.
  function twoModels() {
    let newest: RateCard = card
    const saved: RateCard = { ...card, version: 2, rates: [{ level: null, per_hour: '14' }, { level: 'B', per_hour: '9' }] }
    const answers: Record<string, Answer> = {
      '/api/session': SOLO,
      'GET /api/rate-card': () => ({ status: 200, body: { card: newest } }),
      'POST /api/cost': (init: RequestInit | undefined) => {
        const key = JSON.parse(String(init?.body)).sequence.key
        const piece = key === 'k' ? (newest.version === 1 ? '0.18' : '0.20') : '0.30'
        return { status: 200, body: { ...cost, card: newest, cost_per_piece: piece } }
      },
    }
    return { answers, saved, become: (next: RateCard) => { newest = next } }
  }

  async function typeRate(host: HTMLElement, label: string, value: string) {
    const field = [...host.querySelectorAll('[data-testid="rate-card"] label')].find(node => node.textContent?.trim() === label)
    const input = host.querySelector(`#${CSS.escape(field!.getAttribute('for')!)}`) as HTMLInputElement
    input.value = value
    input.dispatchEvent(new Event('input'))
    await nextTick()
  }

  async function save(host: HTMLElement) {
    host.querySelector('[data-testid="rate-card"] form')!.dispatchEvent(new Event('submit', { cancelable: true }))
    await settle()
  }

  it('has one editor for two models, and a save there prices both cost views again with the new version', async () => {
    const models = twoModels()
    models.answers['POST /api/rate-card'] = () => {
      models.become(models.saved)
      return { status: 201, body: { card: models.saved } }
    }
    const { host, asked } = await draw(models.answers, page([balance, balanceOf('m', ['A', 'X'])]))
    expect(host.querySelectorAll('[data-testid="rate-card"]')).toHaveLength(1)
    expect(host.querySelectorAll('[data-testid="cost"]')).toHaveLength(2)
    expect([...host.querySelectorAll('[data-testid="rate-card"] label')].map(node => node.textContent?.trim())).toEqual([
      'Currency',
      'Rate per hour, no grade', 'Rate per hour, A', 'Rate per hour, B', 'Rate per hour, C', 'Rate per hour, X',
    ])
    expect(text(host, 'cost-per-piece')).toEqual(['0.18 units', '0.30 units'])
    expect(asked.filter(call => call.path === '/api/cost')).toHaveLength(2)

    await typeRate(host, 'Rate per hour, no grade', '14')
    await save(host)
    const posted = asked.filter(call => call.method === 'POST' && call.path === '/api/rate-card')
    expect(posted.map(call => (call.body as { base_version: number | null }).base_version)).toEqual([1])
    expect(text(host, 'rate-card-note')).toEqual(['Saved as version 2.'])
    expect(text(host, 'rate-card-version')).toEqual(['Version 2'])
    // Both cost views asked again, once each, and show the new version's figures.
    expect(asked.filter(call => call.path === '/api/cost')).toHaveLength(4)
    expect(text(host, 'cost-card-version')).toEqual(['Priced with version 2 of the rate card.', 'Priced with version 2 of the rate card.'])
    expect(text(host, 'cost-per-piece')).toEqual(['0.20 units', '0.30 units'])
  })

  it('shows the newest card when a save was edited from an older one, and keeps nothing of its own', async () => {
    const models = twoModels()
    // Another tab saved version 2 after this page read version 1, so the backend refuses this save.
    models.answers['POST /api/rate-card'] = () => {
      models.become(models.saved)
      return { status: 409, body: { detail: 'stale', rate_card_stale: { base_version: 1, newest_version: 2 } } }
    }
    const { host, asked } = await draw(models.answers, page([balance, balanceOf('m', ['A'])]))
    await typeRate(host, 'Rate per hour, no grade', '11')
    await save(host)
    expect(text(host, 'rate-card-stale')).toEqual([
      'Not saved: the rate card was saved as version 2 somewhere else since this page read it, and saving this one would undo that. Version 2 is shown now; check its rates and save again.',
    ])
    expect(text(host, 'rate-card-note')).toEqual([])
    expect(text(host, 'rate-card-version')).toEqual(['Version 2'])
    const field = [...host.querySelectorAll('[data-testid="rate-card"] input[type="number"]')][0] as HTMLInputElement
    expect(field.value).toBe('14')
    expect(asked.filter(call => call.method === 'POST' && call.path === '/api/rate-card')).toHaveLength(1)
    expect(text(host, 'cost-card-version')).toEqual(['Priced with version 2 of the rate card.', 'Priced with version 2 of the rate card.'])
  })
})

describe('the grades for the one editor', () => {
  it('takes each grade name once, in the order the balances first use it', () => {
    const of = (names: string[]) => ({ grades: names.map(name => ({ name, pct: 50 })) }) as unknown as Balance
    expect(gradesOf([of(['A', 'B']), null, of(['B', 'X'])]).map(grade => grade.name)).toEqual(['A', 'B', 'X'])
  })
})
