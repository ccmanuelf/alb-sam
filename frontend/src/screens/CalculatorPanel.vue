<script setup lang="ts">
import type { Balance, HandoffAnswer, HandoffProblem } from '@/lib/api'
import type { FormulaWords } from '@/lib/formula'
import { IconAlertTriangle, IconCircleCheck, IconFileImport, IconX } from '@tabler/icons-vue'
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import WorksWith from '@/components/shared/WorksWith.vue'
import { api, ApiError } from '@/lib/api'
import { calculatorName, capacityText, compareRequest, flagText, handoffProblemText, planMath, planText, settingsText } from '@/lib/handoff'

// A calculator's capacity answer beside this balance (SPEC S8; backend/app/handoff.py). The calculators are optional
// add-ons: nothing here is needed for the balance above, and loading a file changes none of its figures. A loaded
// hand-off file's text stays on the page while it is open and goes with each comparison, worked again by the backend
// whenever the balance changes; the backend checks the file, and shows its capacity answer, when it has one, beside
// ALB-SAM's own plan, its forecast put in the calculator's week, with a plain flag when the plan is above it. Nothing
// is kept. Under the help, where to get the two calculators (WorksWith), unless the page shows the whole list itself
// (the front door).
const props = withDefaults(defineProps<{ balance: Balance, worksWith?: boolean }>(), { worksWith: true })
const { t, locale } = useI18n()
const uid = useId()

const text = ref<string | null>(null)
const name = ref('')
const answer = ref<HandoffAnswer | null>(null)
const problems = ref<HandoffProblem[]>([])
const failure = ref<string[]>([])
const picker = ref<HTMLInputElement | null>(null)
let asked = 0

async function work() {
  const file = text.value
  const mine = ++asked
  if (file === null)
    return
  const request = compareRequest(props.balance)
  try {
    const found = await api.compareHandoff(file, request.sequence, request.scenario, request.stations, request.skill)
    if (mine !== asked)
      return
    answer.value = found
    problems.value = []
    failure.value = []
  }
  catch (error) {
    if (mine !== asked)
      return
    answer.value = null
    problems.value = error instanceof ApiError ? error.handoffRefused : []
    failure.value = problems.value.length ? [] : error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
    // A refused file is not held: the next balance asks nothing until another file is loaded.
    if (problems.value.length)
      text.value = null
  }
}

async function picked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file)
    return
  name.value = file.name
  answer.value = null
  text.value = await file.text()
  await work()
}

function remove() {
  asked++
  text.value = null
  answer.value = null
  problems.value = []
  failure.value = []
  name.value = ''
}

// The balance changed (a move, an operator, the scenario): the same file is compared again with its answer.
watch(() => props.balance, () => void work())

const comparison = computed(() => answer.value?.comparison ?? null)
const flag = computed(() => (comparison.value ? flagText(comparison.value, t) : null))
const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const math = computed(() => (comparison.value ? planMath(comparison.value, t, words.value) : []))
</script>

<template>
  <section :aria-labelledby="`${uid}-calculators-heading`" class="flex max-w-3xl flex-col gap-3" data-testid="calculators">
    <div>
      <h3 :id="`${uid}-calculators-heading`" class="mb-1 text-heading-3">{{ t('calculators.heading') }}</h3>
      <p class="text-subtle-foreground">{{ t('calculators.help') }}</p>
      <p class="mt-1 text-subtle-foreground" data-testid="calculators-precedence">{{ t('calculators.precedence') }}</p>
    </div>
    <WorksWith v-if="worksWith" :groups="['optional']" />

    <div class="flex flex-wrap gap-2">
      <input ref="picker" type="file" accept=".json,application/json" class="sr-only" tabindex="-1" aria-hidden="true" data-testid="calculator-file-input" @change="picked">
      <button type="button" class="obtn" data-testid="calculator-file-load" @click="picker?.click()">
        <IconFileImport class="ic" aria-hidden="true" />{{ t('calculators.load') }}
      </button>
      <button v-if="answer" type="button" class="obtn" data-testid="calculator-file-remove" @click="remove">
        <IconX class="ic" aria-hidden="true" />{{ t('calculators.remove') }}
      </button>
    </div>

    <div v-if="problems.length || failure.length" role="alert" class="refused" data-testid="calculator-refusal">
      <p class="font-semibold">{{ problems.length ? t('calculators.refused', { name }) : t('sequences.problem') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(problem, index) in problems" :key="index">{{ handoffProblemText(problem, t) }}</li>
        <li v-for="(line, index) in failure" :key="`f-${index}`">{{ line }}</li>
      </ul>
    </div>

    <template v-if="answer">
      <p class="text-label font-normal text-subtle-foreground" data-testid="calculator-file">
        {{ t('calculators.file', { name, calculator: calculatorName(answer.file.calculator, t), version: answer.file.app_version, made: answer.file.created_at, order: answer.file.order.name, quantity: answer.file.order.quantity, unit: answer.file.order.unit }) }}
      </p>
      <p v-if="!comparison" role="status" data-testid="calculator-skipped">{{ t(`calculators.skipped.${answer.skipped ?? 'no_capacity_block'}`, { name }) }}</p>
      <template v-else>
        <dl class="figures" data-testid="calculator-figures">
          <dt>{{ t('calculators.theirs') }}</dt>
          <dd data-testid="calculator-capacity">
            {{ capacityText(answer, comparison, t, locale) }}
            <span class="block text-label font-normal text-subtle-foreground" data-testid="calculator-settings">{{ settingsText(comparison, t, locale) }}</span>
          </dd>
          <dt>{{ t('calculators.ours') }}</dt>
          <dd data-testid="calculator-plan">{{ planText(comparison, t, locale) }}</dd>
        </dl>
        <div v-if="flag" :class="comparison.above ? 'refused' : 'met'" :role="comparison.above ? 'alert' : 'status'" data-testid="calculator-flag">
          <p class="flex items-center gap-2 font-semibold">
            <IconAlertTriangle v-if="comparison.above" class="ic" aria-hidden="true" />
            <IconCircleCheck v-else class="ic" aria-hidden="true" />{{ flag }}
          </p>
        </div>
        <section v-if="math.length" :aria-labelledby="`${uid}-calculators-math`" data-testid="calculator-math">
          <h4 :id="`${uid}-calculators-math`" class="font-semibold">{{ t('calculators.math.heading') }}</h4>
          <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
          <MathStep :index="1" :title="t('calculators.math.title')" :result="comparison.plan_per_week ?? ''">
            <FormulaLine v-for="(f, k) in math" :key="k" :formula="f" />
          </MathStep>
        </section>
      </template>
      <div v-if="answer.file.flags.length" data-testid="calculator-notes">
        <p class="font-semibold">{{ t('calculators.notes') }}</p>
        <ul class="mt-1 list-disc pl-5 text-label font-normal">
          <li v-for="(line, index) in answer.file.flags" :key="index">{{ line }}</li>
        </ul>
      </div>
    </template>
  </section>
</template>

<style scoped>
p, li, dd { overflow-wrap: anywhere; }
.figures { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; }
.figures dt { font-weight: 600; color: var(--muted-foreground); }
.figures dd { margin: 0; }
@container (max-width: 700px) { .figures { grid-template-columns: 1fr; gap: 0; } .figures dd { margin-bottom: 8px; } }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
.met { border: 1px solid var(--border); background: var(--card); border-radius: 12px; padding: 10px 14px; }
.obtn { white-space: normal; }
</style>
