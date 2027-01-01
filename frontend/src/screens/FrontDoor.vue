<script setup lang="ts">
import type { FrontDoorAnswer, SequenceRow, TaktProblem } from '@/lib/api'
import { IconAdjustmentsHorizontal, IconFileCode, IconFileTypeCsv, IconFileTypePdf, IconFileTypeXls, IconPackageImport, IconTools, IconUsersGroup } from '@tabler/icons-vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AnswerCard from '@/components/calc/AnswerCard.vue'
import ChartCanvas from '@/components/shared/ChartCanvas.vue'
import Field from '@/components/shared/Field.vue'
import WorksWith from '@/components/shared/WorksWith.vue'
import { Input } from '@/components/ui/input'
import { api, ApiError, EXPORT_KINDS, SAMPLE_KEYS } from '@/lib/api'
import { stackedChart } from '@/lib/balance'
import { balanceFileName } from '@/lib/balanceFile'
import { answerLines, FRONT_BUNDLE, frontProblemText, gapText, released, SHIFT_FIELDS, SHIFT_START, shown, verdict } from '@/lib/frontDoor'
import { useCan } from '@/lib/session'
import { readInput } from '@/lib/takt'
import CalculatorPanel from '@/screens/CalculatorPanel.vue'

// The front door, the app's first screen (SPEC S1, AC8): "Can my line make N pieces today with these people?" Pick a
// released sequence, type the demand and the people present; the shift starts from SHIFT_START, one tap away to
// change. The answer is the backend's (POST /api/front-door, backend/app/front_door.py): yes or no, the people needed
// and short, the pieces short, the line target of the people present and the balance's stacked chart. With
// no released sequence it says so and offers the two sample t-shirts in one tap (POST /api/samples). The engineer
// screens are one tap away. Under the chart, a calculator's capacity answer can be loaded beside the answer's balance
// (CalculatorPanel, SPEC S8), an optional add-on. Nothing is kept. At the foot, the other core apps and the calculators,
// with the file each takes or brings (WorksWith, the owner's rule of 2027-01-01); the calculator panel leaves its part to it.
const emit = defineEmits<{ engineer: [] }>()

const { t, locale } = useI18n()

const rows = ref<SequenceRow[] | null>(null)
const offered = computed(() => (rows.value ? released(rows.value) : null))
// The samples are offered while either is missing from the released sequences.
const samplesMissing = computed(() => offered.value !== null && SAMPLE_KEYS.some(key => !offered.value!.some(row => row.key === key)))
const loadingSamples = ref(false)
// Loading the samples loads two sequences, so it is a Creator's or above (backend/app/access.py).
const mayLoadSamples = useCan('load_samples')

const picked = ref('')
const raw = reactive({ demand: '' as string | number, people: '' as string | number, ...SHIFT_START } as Record<string, string | number>)
const shiftOpen = ref(false)
const pending = ref(false)
const answer = ref<FrontDoorAnswer | null>(null)
const problems = ref<TaktProblem[]>([])
const errors = ref<string[]>([])
const fileNote = ref('')

const row = computed(() => offered.value?.find(item => `${item.key}-${item.version}` === picked.value) ?? null)
const canAsk = computed(() => row.value !== null && !pending.value)
const refusal = computed(() => problems.value.map(problem => frontProblemText(problem, t, locale.value)))
const lines = computed(() => (answer.value ? answerLines(answer.value, t, locale.value) : []))
const chart = computed(() => (answer.value ? stackedChart(answer.value.balance, t, locale.value) : null))
const shiftSummary = computed(() => t('frontDoor.shiftSummary', {
  shift: shown(String(raw.shift_min), locale.value),
  breaks: shown(String(raw.breaks_min), locale.value),
  downtime: shown(String(raw.downtime_min), locale.value),
  efficiency: shown(String(raw.efficiency_pct), locale.value),
}))
const icons = { csv: IconFileTypeCsv, xlsx: IconFileTypeXls, pdf: IconFileTypePdf } as const

function failed(error: unknown) {
  problems.value = error instanceof ApiError ? error.refused : []
  errors.value = problems.value.length ? [] : error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
}

async function list() {
  try {
    rows.value = await api.sequences()
  }
  catch (error) {
    failed(error)
  }
}

async function loadSamples() {
  if (loadingSamples.value)
    return
  loadingSamples.value = true
  try {
    const loaded = await api.loadSamples()
    await list()
    const first = offered.value?.find(item => item.key === (loaded.loaded[0] ?? SAMPLE_KEYS[0]))
    if (first && !picked.value)
      pick(`${first.key}-${first.version}`)
  }
  catch (error) {
    failed(error)
  }
  finally {
    loadingSamples.value = false
  }
}

function pick(value: string) {
  picked.value = value
  answer.value = null
  problems.value = []
  errors.value = []
  fileNote.value = ''
}

async function ask() {
  const chosen = row.value
  if (!chosen || pending.value)
    return
  pending.value = true
  fileNote.value = ''
  try {
    const scenario = {
      shift_min: readInput(raw.shift_min),
      breaks_min: readInput(raw.breaks_min),
      downtime_min: readInput(raw.downtime_min),
      demand_pieces: readInput(raw.demand),
      efficiency_pct: readInput(raw.efficiency_pct),
      bundle_pieces: FRONT_BUNDLE,
      packout_pieces: null,
    }
    answer.value = await api.frontDoor({ key: chosen.key, version: chosen.version }, scenario, readInput(raw.people))
    problems.value = []
    errors.value = []
  }
  catch (error) {
    answer.value = null
    failed(error)
  }
  finally {
    pending.value = false
  }
}

// The balance file (JSON) of the balance the answer rests on, its parallel operators included, written by the backend.
async function downloadBalanceFile() {
  const shownAnswer = answer.value
  if (!shownAnswer)
    return
  try {
    const balance = shownAnswer.balance
    const data = await api.balanceFile(balance.sequence, balance.takt.inputs, balance.stations.map(station => station.op_ids), { grades: balance.grades, operators: balance.operators })
    const name = balanceFileName(balance.sequence.key, balance.sequence.version)
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
    link.download = name
    link.click()
    URL.revokeObjectURL(link.href)
    fileNote.value = t('balanceFile.saved', { name })
  }
  catch (error) {
    failed(error)
  }
}

onMounted(list)
</script>

<template>
  <div class="shell-wrap flex flex-col gap-6 py-8" data-testid="front-door">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="min-w-0 max-w-2xl">
        <h2 class="mb-1 text-heading-3">{{ t('frontDoor.heading') }}</h2>
        <p class="text-subtle-foreground">{{ t('frontDoor.lead') }}</p>
      </div>
      <button type="button" class="obtn" data-testid="to-engineer" @click="emit('engineer')">
        <IconTools class="ic" aria-hidden="true" />{{ t('frontDoor.toEngineer') }}
      </button>
    </div>

    <p v-if="errors.length" role="alert" class="text-destructive" data-testid="front-errors">{{ errors.join(' ') }}</p>

    <p v-if="offered && offered.length === 0" data-testid="none-released">{{ t('frontDoor.none') }}</p>
    <div v-if="samplesMissing && mayLoadSamples" class="flex flex-wrap items-center gap-3">
      <button type="button" class="obtn" :disabled="loadingSamples" data-testid="load-samples" @click="loadSamples">
        <IconPackageImport class="ic" aria-hidden="true" />{{ t('frontDoor.loadSamples') }}
      </button>
      <span class="min-w-0 text-subtle-foreground">{{ t('frontDoor.samplesHelp') }}</span>
    </div>

    <form v-if="offered && offered.length" class="flex max-w-3xl flex-col gap-4" data-testid="front-form" @submit.prevent="ask">
      <Field v-slot="{ id }" :label="t('frontDoor.sequence')" class="min-w-0">
        <select :id="id" :value="picked" class="pick w-full" data-testid="front-pick" @change="pick(($event.target as HTMLSelectElement).value)">
          <option value="" disabled>{{ t('frontDoor.pick') }}</option>
          <option v-for="item in offered" :key="`${item.key}-${item.version}`" :value="`${item.key}-${item.version}`">
            {{ t('frontDoor.option', { name: item.product_name, n: item.version }) }}
          </option>
        </select>
      </Field>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field v-slot="{ id }" :label="t('frontDoor.demand')">
          <Input :id="id" v-model="raw.demand" type="number" inputmode="decimal" step="any" min="0" />
        </Field>
        <Field v-slot="{ id }" :label="t('frontDoor.people')">
          <Input :id="id" v-model="raw.people" type="number" inputmode="numeric" step="1" min="1" />
        </Field>
      </div>

      <div class="flex flex-col gap-2">
        <p class="text-subtle-foreground" data-testid="shift-summary">{{ shiftSummary }}</p>
        <button type="button" class="obtn self-start" :aria-expanded="shiftOpen" aria-controls="front-shift" data-testid="change-shift" @click="shiftOpen = !shiftOpen">
          <IconAdjustmentsHorizontal class="ic" aria-hidden="true" />{{ t('frontDoor.changeShift') }}
        </button>
        <div v-show="shiftOpen" id="front-shift" class="grid grid-cols-1 gap-4 sm:grid-cols-2" data-testid="front-shift">
          <Field v-for="name in SHIFT_FIELDS" :key="name" v-slot="{ id }" :label="name === 'efficiency_pct' ? t('takt.efficiencyLabel') : t(`takt.field.${name}`)">
            <Input :id="id" v-model="raw[name]" type="number" inputmode="decimal" step="any" />
          </Field>
        </div>
      </div>

      <button type="submit" class="obtn self-start" :disabled="!canAsk" data-testid="front-ask">
        <IconUsersGroup class="ic" aria-hidden="true" />{{ t('frontDoor.ask') }}
      </button>
    </form>

    <div v-if="refusal.length" role="alert" class="refused max-w-3xl" data-testid="front-refusal">
      <p class="font-semibold">{{ t('frontDoor.refused') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(line, index) in refusal" :key="index">{{ line }}</li>
      </ul>
    </div>

    <template v-if="answer">
      <div class="max-w-3xl" :aria-busy="pending">
        <AnswerCard
          :label="t('frontDoor.answerLabel', { n: shown(answer.target?.demand_per_shift ?? String(answer.balance.takt.inputs.demand_pieces), locale), p: answer.people_present })"
          :value="verdict(answer, t)"
          unit=""
          :second="gapText(answer, t, locale)"
          :empty="t('frontDoor.empty')"
          :tone="answer.answer === 'yes' ? 'normal' : 'warning'"
        />
        <ul class="mt-3 flex flex-col gap-1" role="status" data-testid="front-lines">
          <li v-for="line in lines" :key="line.key" :class="{ short: line.short }" :data-line="line.key">{{ line.text }}</li>
        </ul>
        <p class="mt-2 text-label font-normal text-subtle-foreground" data-testid="front-method">{{ t('frontDoor.method') }}</p>
      </div>

      <figure v-if="chart" class="max-w-3xl min-w-0" data-testid="front-chart">
        <ChartCanvas stacked :labels="chart.labels" :series="chart.series" :bad-indexes="chart.badIndexes" :lines="chart.lines" :axis-label="t('balance.chart.axis')" :ariaLabel="chart.ariaLabel" />
        <figcaption class="mt-2 text-label font-normal text-muted-foreground">{{ t('frontDoor.chartKey') }}</figcaption>
      </figure>

      <CalculatorPanel :balance="answer.balance" :works-with="false" />

      <section aria-labelledby="front-export-heading" class="max-w-3xl">
        <h3 id="front-export-heading" class="mb-2 text-heading-compact">{{ t('frontDoor.exportHeading') }}</h3>
        <div class="flex flex-wrap items-center gap-2" role="group" :aria-label="t('frontDoor.exportGroup')" data-testid="front-exports">
          <a
            v-for="kind in EXPORT_KINDS"
            :key="kind"
            class="obtn"
            :href="api.frontDoorExportUrl(kind, answer, locale)"
            :aria-label="t('frontDoor.exportNamed', { kind: t(`frontDoor.kind.${kind}`) })"
            :data-export="kind"
            download
          >
            <component :is="icons[kind]" class="ic" aria-hidden="true" />{{ t(`frontDoor.kind.${kind}`) }}
          </a>
          <button type="button" class="obtn" :aria-label="t('frontDoor.exportNamed', { kind: t('frontDoor.kind.json') })" data-export="json" @click="downloadBalanceFile">
            <IconFileCode class="ic" aria-hidden="true" />{{ t('frontDoor.kind.json') }}
          </button>
        </div>
        <p v-if="fileNote" role="status" class="mt-2" data-testid="front-file-note">{{ fileNote }}</p>
      </section>
    </template>

    <WorksWith />
  </div>
</template>

<style scoped>
a.obtn { text-decoration: none; }
.obtn:disabled { opacity: 0.55; cursor: not-allowed; }
.pick { min-height: 44px; border: 1px solid var(--input); border-radius: var(--radius-md); background: var(--card); color: var(--foreground); padding: 0 12px; }
.short { font-weight: 600; }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
li { overflow-wrap: anywhere; }
</style>
