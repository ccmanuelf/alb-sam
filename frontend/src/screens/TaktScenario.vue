<script setup lang="ts">
import type { TaktInputs, TaktProblem, TaktResult } from '@/lib/api'
import type { FormulaWords } from '@/lib/formula'
import { IconClockHour4 } from '@tabler/icons-vue'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AnswerCard from '@/components/calc/AnswerCard.vue'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import ChartCanvas from '@/components/shared/ChartCanvas.vue'
import Field from '@/components/shared/Field.vue'
import { Input } from '@/components/ui/input'
import { api, ApiError } from '@/lib/api'
import { chartMarks, COUNTS, DEFAULT_BUNDLE, FIELDS, mathSteps, minutes, percent, problemText, scenario } from '@/lib/takt'

// Takt and the labelled target line for the open sequence (SPEC S2, S9, AC2). The backend works every figure out
// (backend/app/takt.py) and refuses a scenario with no available time or no demand before any division, naming the
// input; this screen only shows its answer. A blank goes as a blank and is refused as one, never read as 0. Nothing
// is kept: the scenario lasts while the page is open, and starts fresh for each sequence opened (SequenceList keys it).
const { t, locale } = useI18n()
// The inputs the backend accepted, for the stations below to balance against; null while the scenario is refused.
const emit = defineEmits<{ worked: [inputs: TaktInputs | null] }>()

type Raw = Record<(typeof FIELDS)[number] | (typeof COUNTS)[number], string | number>
// Planned efficiency starts at 85% (SPEC D3) and the bundle size at 12 pieces (SPEC D4), both editable. The other
// inputs start blank, with no default; the pack-out quantity among them (the approved build plan's levelling piece,
// K-26, Lean Lexicon "Pitch"), so pitch is shown only once a pack-out quantity is entered.
const raw = reactive<Raw>({ shift_min: '', breaks_min: '', downtime_min: '', demand_pieces: '', efficiency_pct: 85, bundle_pieces: DEFAULT_BUNDLE, packout_pieces: '' })

const result = ref<TaktResult | null>(null)
const problems = ref<TaktProblem[]>([])
const failure = ref<string[]>([])
const touched = ref(false)
const pending = ref(false)
let asked = 0
let timer: ReturnType<typeof setTimeout> | undefined

async function work() {
  const ask = ++asked
  try {
    const answer = await api.takt(scenario(raw))
    if (ask !== asked)
      return
    result.value = answer
    problems.value = []
    failure.value = []
    emit('worked', answer.inputs)
  }
  catch (error) {
    if (ask !== asked)
      return
    result.value = null
    emit('worked', null)
    problems.value = error instanceof ApiError ? error.refused : []
    failure.value = problems.value.length ? [] : error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
  }
  finally {
    if (ask === asked)
      pending.value = false
  }
}

// Asked again shortly after the typing pauses; an answer to an earlier ask is dropped.
watch(raw, () => {
  touched.value = true
  pending.value = true
  clearTimeout(timer)
  timer = setTimeout(work, 200)
})
onBeforeUnmount(() => clearTimeout(timer))

// A balance file loaded back sets the scenario it was made with (StationBalance, through SequenceList); each input
// takes the file's value, a blank pack-out quantity staying blank, and the scenario is worked out again as if typed.
function fill(inputs: TaktInputs) {
  for (const name of [...FIELDS, ...COUNTS])
    raw[name] = inputs[name] ?? ''
}
defineExpose({ fill })

const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const steps = computed(() => (result.value ? mathSteps(result.value, t, locale.value, words.value) : []))
const marks = computed(() => (result.value ? chartMarks(result.value, t, locale.value) : null))
const refusal = computed(() => [...problems.value.map(problem => problemText(problem, t, locale.value)), ...failure.value])
// The efficiency the backend used (rounded to 4 decimals of a fraction), so 85.555 typed shows as the 85.56 it worked with.
const efficiencyShown = computed(() => (result.value ? percent(result.value.efficiency, locale.value) : ''))
</script>

<template>
  <section aria-labelledby="takt-heading" data-testid="takt">
    <h2 id="takt-heading" class="mb-1 text-heading-3">{{ t('takt.heading') }}</h2>
    <p class="mb-4 max-w-3xl text-subtle-foreground">{{ t('takt.help') }}</p>

    <div class="flex flex-col gap-6">
      <form class="grid max-w-4xl grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3" data-testid="takt-form" @submit.prevent>
        <Field v-for="name in FIELDS" :key="name" v-slot="{ id }" :label="name === 'efficiency_pct' ? t('takt.efficiencyLabel') : t(`takt.field.${name}`)">
          <Input :id="id" v-model="raw[name]" type="number" inputmode="decimal" step="any" :aria-describedby="name === 'efficiency_pct' ? 'pfd-help' : undefined" />
          <p v-if="name === 'efficiency_pct'" id="pfd-help" class="text-label font-normal text-subtle-foreground">{{ t('takt.efficiencyHelp') }}</p>
        </Field>
        <Field v-for="name in COUNTS" :key="name" v-slot="{ id }" :label="t(`takt.field.${name}`)">
          <Input :id="id" v-model="raw[name]" type="number" inputmode="numeric" step="1" min="1" :aria-describedby="`${name}-help`" :data-testid="`field-${name}`" />
          <p :id="`${name}-help`" class="text-label font-normal text-subtle-foreground">{{ t(name === 'bundle_pieces' ? 'takt.bundleHelp' : 'takt.packoutHelp') }}</p>
        </Field>
      </form>

      <div class="max-w-3xl" :aria-busy="pending">
        <AnswerCard
          :label="t('takt.answerLabel')"
          :value="result ? minutes(result.takt_min, locale) : null"
          :unit="t('takt.unit')"
          :second="result ? t('takt.second', { target: minutes(result.target_cycle_min, locale), pct: efficiencyShown }) : ''"
          :empty="refusal.length ? t('takt.refused') : t('takt.empty')"
          :tone="refusal.length ? 'warning' : 'normal'"
        >
          <template #icon>
            <IconClockHour4 class="ic" aria-hidden="true" />
          </template>
          <template #empty>
            <ul v-if="touched && refusal.length" class="mt-1 list-disc pl-5" role="status" data-testid="takt-refusal">
              <li v-for="(line, index) in refusal" :key="index">{{ line }}</li>
            </ul>
          </template>
        </AnswerCard>
        <p v-if="result && result.pitch_min !== null && result.inputs.packout_pieces !== null" class="mt-2" role="status" data-testid="pitch">
          {{ t('takt.pitch', { value: minutes(result.pitch_min, locale), n: result.inputs.packout_pieces.toLocaleString(locale) }) }}
        </p>
      </div>

      <figure v-if="result && marks" class="max-w-3xl" data-testid="takt-chart">
        <ChartCanvas :labels="[]" :series="[]" :lines="marks.lines" :band="marks.band" :axis-label="t('takt.chart.axis')" :ariaLabel="marks.ariaLabel" />
        <figcaption>
          <ul class="mt-2 flex flex-col gap-1 text-label font-normal text-muted-foreground" data-testid="chart-key">
            <li>{{ t('takt.chart.keyTakt', { value: minutes(result.takt_min, locale) }) }}</li>
            <li>{{ t('takt.chart.keyTarget', { value: minutes(result.target_cycle_min, locale), pct: efficiencyShown }) }}</li>
            <li>{{ t('takt.chart.keyBand') }}</li>
          </ul>
        </figcaption>
      </figure>

      <section v-if="result" aria-labelledby="takt-math-heading" class="max-w-3xl" data-testid="takt-math">
        <h3 id="takt-math-heading" class="text-heading-3">{{ t('calc.mathTitle') }}</h3>
        <p class="text-subtle-foreground">{{ t('calc.mathLead') }}</p>
        <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
        <MathStep v-for="(item, index) in steps" :key="index" :index="index + 1" :title="item.title" :result="item.result">
          <FormulaLine :formula="item.formula" />
        </MathStep>
        <p class="pfd mt-3" data-testid="pfd-note">{{ t('takt.math.pfdNote') }}</p>
      </section>
    </div>
  </section>
</template>

<style scoped>
.pfd { border-top: 1px solid var(--border); padding-top: 10px; }
</style>
