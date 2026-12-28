<script setup lang="ts">
import type { Grade, RateCardProblem } from '@/lib/api'
import type { RateRow } from '@/lib/cost'
import { IconDeviceFloppy } from '@tabler/icons-vue'
import { computed, onMounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import Field from '@/components/shared/Field.vue'
import { Input } from '@/components/ui/input'
import { api, ApiError, maySeeRates } from '@/lib/api'
import { levelName, rateCardRequest, rateProblemText, rateRows } from '@/lib/cost'
import { useRateCard } from '@/lib/rateCard'
import { useCan } from '@/lib/session'

// The page's one rate card editor (SPEC S7, D5, AC7): a cost per hour for each skill level, for every model's cost view
// on the page (CostPanel). It reads and sets the page's shared card (lib/rateCard.ts), so a save prices every cost view
// again. A save names the version it was edited from; when another save made a newer one in the meantime (another tab
// or window), the backend refuses it, and the newest card is shown here to check and save again, never undone. Shown
// only to a session that may see rates; in the public demo the rates are placeholders and nothing is saved. Saving is
// offered only to a session that may also change them (lib/session.ts, edit_rates; POST /api/rate-card); one that may
// only see them gets the card read-only, and the backend refuses a save anyway.
const props = defineProps<{ grades: Grade[] }>()
const { t, locale } = useI18n()
const uid = useId()
const shared = useRateCard()

const currency = ref('')
const rows = ref<RateRow[]>([])
const problems = ref<RateCardProblem[]>([])
const failure = ref<string[]>([])
const savedNote = ref('')
const staleNote = ref('')
const saving = ref(false)

const allowedHere = computed(() => maySeeRates(shared.session.value))
const mayEdit = useCan('edit_rates')
const card = computed(() => shared.card.value)
const placeholder = computed(() => card.value?.placeholder === true)
const readOnly = computed(() => placeholder.value || !mayEdit.value)

function failed(error: unknown) {
  return error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
}

function takeCard() {
  currency.value = card.value?.currency ?? ''
  rows.value = rateRows(card.value, props.grades)
}

onMounted(async () => {
  await shared.ready()
  if (shared.error.value)
    failure.value = failed(shared.error.value)
  takeCard()
})

// A saved or reloaded card fills the fields again.
watch(card, takeCard)
// A renamed or added grade on any model gets its own row; the rates typed for the other levels stay.
watch(() => props.grades.map(grade => grade.name).join('\n'), () => {
  const typed = new Map(rows.value.map(row => [row.level, row.rate]))
  rows.value = rateRows(card.value, props.grades).map(row => ({ ...row, rate: typed.get(row.level) ?? row.rate }))
})

async function save() {
  if (readOnly.value)
    return
  problems.value = []
  failure.value = []
  savedNote.value = ''
  staleNote.value = ''
  saving.value = true
  try {
    const before = card.value?.version ?? null
    const kept = (await api.saveRateCard(rateCardRequest(before, currency.value, rows.value))).card
    shared.card.value = kept
    savedNote.value = kept.version === before ? t('cost.unchanged', { n: kept.version }) : t('cost.saved', { n: kept.version })
  }
  catch (error) {
    if (error instanceof ApiError && error.rateCardStale) {
      // Another save made a newer card: show it, so its rates are checked before saving over them.
      const newest = error.rateCardStale.newest_version
      try {
        shared.card.value = (await api.rateCard()).card
        staleNote.value = t('cost.stale', { n: newest })
      }
      catch (reload) {
        failure.value = failed(reload)
      }
      return
    }
    problems.value = error instanceof ApiError ? error.rateCardRefused : []
    failure.value = problems.value.length ? [] : failed(error)
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <section v-if="allowedHere" :aria-labelledby="`${uid}-card-heading`" class="flex max-w-3xl flex-col gap-3" data-testid="rate-card">
    <div>
      <h2 :id="`${uid}-card-heading`" class="mb-1 text-heading-3">{{ t('cost.card') }}</h2>
      <p class="text-subtle-foreground">{{ t('cost.cardHelp') }}</p>
      <p class="text-subtle-foreground" data-testid="rate-card-version">
        {{ card === null ? t('cost.noCard') : placeholder ? t('cost.placeholderCard') : t('cost.version', { n: card.version }) }}
      </p>
    </div>
    <form class="flex flex-col gap-3" @submit.prevent="save">
      <Field v-slot="{ id }" :label="t('cost.currency')">
        <Input :id="id" v-model="currency" type="text" :placeholder="t('cost.currencyHint')" :disabled="readOnly" maxlength="40" />
      </Field>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field v-for="row in rows" :key="row.level ?? ''" v-slot="{ id }" :label="t('cost.rateFor', { level: levelName(row.level, t) })">
          <Input :id="id" v-model="row.rate" type="number" inputmode="decimal" step="any" min="0" :disabled="readOnly" />
        </Field>
      </div>
      <button v-if="!readOnly" type="submit" class="obtn self-start" :disabled="saving" data-testid="rate-card-save">
        <IconDeviceFloppy class="ic" aria-hidden="true" />{{ t('cost.save') }}
      </button>
      <p v-if="savedNote" role="status" data-testid="rate-card-note">{{ savedNote }}</p>
      <p v-if="staleNote" role="alert" class="refused" data-testid="rate-card-stale">{{ staleNote }}</p>
      <div v-if="problems.length" role="alert" class="refused" data-testid="rate-card-refusal">
        <p class="font-semibold">{{ t('cost.refused') }}</p>
        <ul class="mt-1 list-disc pl-5">
          <li v-for="(problem, index) in problems" :key="index">{{ rateProblemText(problem, t, locale) }}</li>
        </ul>
      </div>
      <div v-if="failure.length" role="alert" class="refused" data-testid="rate-card-failure">
        <p class="font-semibold">{{ t('sequences.problem') }}</p>
        <ul class="mt-1 list-disc pl-5">
          <li v-for="(line, index) in failure" :key="index">{{ line }}</li>
        </ul>
      </div>
    </form>
  </section>
</template>

<style scoped>
p, li { overflow-wrap: anywhere; }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
</style>
