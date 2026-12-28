<script setup lang="ts">
import type { Balance, Cost } from '@/lib/api'
import type { FormulaWords } from '@/lib/formula'
import { IconCalculator } from '@tabler/icons-vue'
import { computed, onMounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import { api, ApiError, maySeeRates } from '@/lib/api'
import { allowed } from '@/lib/balance'
import { costMath, levelName, withCurrency } from '@/lib/cost'
import { useRateCard } from '@/lib/rateCard'

// The quote cost view for the balance above (SPEC S7, D5, AC7): cost per piece from post-balance minutes and the rate
// card, a cost per hour for each skill level, for the scenario's demand as the volume. Shown only to a session that
// may see rates (lib/api.ts, maySeeRates; the backend checks the same on every route that returns or accepts a rate);
// for any other role nothing of it is drawn. The backend works every figure out again from the balance's own stations,
// operators and grades (backend/app/costing.py); the page sends them after each answer. The card is the page's one,
// shared with its one editor (lib/rateCard.ts, RateCardEditor): every cost view is priced again when it is saved. In
// the public demo the rates are placeholders, labelled as such here too.
const props = defineProps<{ balance: Balance }>()
const { t, locale } = useI18n()
const uid = useId()
const shared = useRateCard()

const cost = ref<Cost | null>(null)
const failure = ref<string[]>([])
const mathOpen = ref(false)
let asked = 0
let started = false

const allowedHere = computed(() => maySeeRates(shared.session.value))
const placeholder = computed(() => shared.card.value?.placeholder === true)

function failed(error: unknown) {
  return error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
}

// An answer the view can draw: the cost route's own shape (lib/api.ts, Cost). Anything else (a proxy's page, an older
// backend) shows the view's error, never a half-drawn cost.
function drawable(answer: unknown): answer is Cost {
  if (typeof answer !== 'object' || answer === null)
    return false
  const a = answer as Partial<Cost>
  return Array.isArray(a.levels) && Array.isArray(a.operators) && Array.isArray(a.missing) && typeof a.volume_pieces === 'string'
    && typeof a.line === 'object'
}

// The cost for the balance on the page, asked again after each answer and each saved card; an older answer never
// replaces a newer one.
async function price() {
  if (!started || !allowedHere.value)
    return
  const mine = ++asked
  const balance = props.balance
  try {
    const answer: unknown = await api.cost(balance.sequence, balance.takt.inputs, balance.stations.map(station => station.op_ids), { grades: balance.grades, operators: balance.operators })
    if (mine !== asked)
      return
    if (drawable(answer)) {
      cost.value = answer
      failure.value = []
    }
    else {
      cost.value = null
      failure.value = [t('cost.malformed')]
    }
  }
  catch (error) {
    if (mine === asked) {
      cost.value = null
      failure.value = failed(error)
    }
  }
}

onMounted(async () => {
  await shared.ready()
  if (shared.error.value) {
    failure.value = failed(shared.error.value)
    return
  }
  started = true
  await price()
})

watch(() => props.balance, price)
watch(shared.card, price)

const shownCurrency = computed(() => cost.value?.card?.currency ?? '')
const money = (text: string) => withCurrency(text, shownCurrency.value, locale.value)
const n = (text: string) => allowed(text, locale.value)
const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const math = computed(() => (cost.value ? costMath(cost.value, t, words.value) : []))
const reasonText = computed(() => {
  const reason = cost.value?.reason
  if (!reason)
    return ''
  return t(`cost.reason.${reason}`, { levels: (cost.value?.missing ?? []).map(level => levelName(level, t)).join(', ') })
})
</script>

<template>
  <section v-if="allowedHere" :aria-labelledby="`${uid}-cost-heading`" class="flex max-w-3xl flex-col gap-4" data-testid="cost">
    <div>
      <h3 :id="`${uid}-cost-heading`" class="mb-1 text-heading-3">{{ t('cost.heading') }}</h3>
      <p class="text-subtle-foreground">{{ t('cost.help') }}</p>
    </div>

    <p v-if="placeholder" role="note" class="placeholder" data-testid="cost-placeholder">{{ t('cost.placeholder') }}</p>

    <div v-if="failure.length" role="alert" class="refused" data-testid="cost-failure">
      <p class="font-semibold">{{ t('sequences.problem') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(line, index) in failure" :key="index">{{ line }}</li>
      </ul>
    </div>

    <template v-if="cost">
      <p v-if="cost.card && !cost.card.placeholder" class="text-subtle-foreground" data-testid="cost-card-version">{{ t('cost.pricedWith', { n: cost.card.version }) }}</p>
      <p v-if="reasonText" role="status" class="refused" data-testid="cost-reason">{{ reasonText }}</p>
      <dl v-if="cost.line" class="figures" data-testid="cost-figures">
        <dt>{{ t('cost.postBalance') }}</dt>
        <dd data-testid="cost-post-balance">{{ t('cost.postBalanceValue', { value: n(cost.line.post_balance_min), people: cost.line.people, cycle: n(cost.line.cycle_min) }) }}</dd>
        <template v-if="cost.cost_per_piece !== null && cost.cost_for_volume !== null">
          <dt>{{ t('cost.perPiece') }}</dt>
          <dd data-testid="cost-per-piece">{{ money(cost.cost_per_piece) }}</dd>
          <dt>{{ t('cost.forVolume', { n: n(cost.volume_pieces) }) }}</dt>
          <dd data-testid="cost-for-volume">{{ money(cost.cost_for_volume) }}</dd>
        </template>
      </dl>

      <div v-if="cost.levels.length" class="overflow-x-auto">
        <table class="w-full text-left" data-testid="cost-levels">
          <thead>
            <tr>
              <th scope="col">{{ t('cost.levelCol') }}</th>
              <th scope="col" class="num">{{ t('cost.minCol') }}</th>
              <th scope="col" class="num">{{ t('cost.rateCol') }}</th>
              <th scope="col" class="num">{{ t('cost.costCol') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in cost.levels" :key="row.level ?? ''" data-testid="cost-level">
              <td>{{ levelName(row.level, t) }}</td>
              <td class="num">{{ n(row.min) }}</td>
              <td class="num">{{ row.per_hour === null ? t('cost.noRate') : money(row.per_hour) }}</td>
              <td class="num">{{ row.cost_per_piece === null ? t('cost.noRate') : money(row.cost_per_piece) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="math.length">
        <button type="button" class="obtn" :aria-expanded="mathOpen" :aria-controls="`${uid}-cost-math`" data-testid="cost-math-toggle" @click="mathOpen = !mathOpen">
          <IconCalculator class="ic" aria-hidden="true" />{{ mathOpen ? t('cost.hideMath') : t('cost.showMath') }}
        </button>
        <section v-show="mathOpen" :id="`${uid}-cost-math`" :aria-labelledby="`${uid}-cost-math-heading`" class="mt-3" data-testid="cost-math">
          <h4 :id="`${uid}-cost-math-heading`" class="text-heading-3">{{ t('cost.math.heading') }}</h4>
          <p class="text-subtle-foreground">{{ t('calc.mathLead') }}</p>
          <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
          <MathStep v-for="(item, index) in math" :key="index" :index="index + 1" :title="item.title" :result="item.result">
            <FormulaLine v-for="(f, k) in item.formulas" :key="k" :formula="f" />
          </MathStep>
          <p class="rules mt-3" data-testid="cost-rules">{{ t('cost.math.rules') }}</p>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
p, li, td, dd { overflow-wrap: anywhere; }
th, td { padding: 6px 8px 6px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); text-align: left; font-size: 13px; }
.figures { display: grid; grid-template-columns: max-content 1fr; gap: 4px 12px; margin: 0; }
.figures dt { font-weight: 600; color: var(--muted-foreground); }
.figures dd { margin: 0; }
@container (max-width: 700px) { .figures { grid-template-columns: 1fr; gap: 0; } .figures dd { margin-bottom: 6px; } }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
.placeholder { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; font-weight: 600; }
.rules { border-top: 1px solid var(--border); padding-top: 10px; }
</style>
