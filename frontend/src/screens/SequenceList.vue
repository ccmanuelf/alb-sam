<script setup lang="ts">
import type { Balance, SequenceFile, SequenceRow, TaktInputs } from '@/lib/api'
import type { PlannedModel } from '@/lib/balance'
import { IconFileUpload, IconFolderOpen, IconStack2, IconX } from '@tabler/icons-vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import StatusChip from '@/components/shared/StatusChip.vue'
import WorksWith from '@/components/shared/WorksWith.vue'
import { api, ApiError } from '@/lib/api'
import { modelSummary } from '@/lib/balance'
import { gradesOf } from '@/lib/cost'
import { provideRateCard } from '@/lib/rateCard'
import { useCan } from '@/lib/session'
import RateCardEditor from '@/screens/RateCardEditor.vue'
import StationBalance from '@/screens/StationBalance.vue'
import TaktScenario from '@/screens/TaktScenario.vue'
import TeamPanel from '@/screens/TeamPanel.vue'

// The engineer screens, one tap from the front door: load a sequence file saved by the Sequence builder, see every
// loaded one, open one, read only, set takt and the target line for it, and balance it into stations. ALB-SAM never edits a sequence. A file that fails the format v1
// reader is refused, with one line for each problem, each naming the step at fault (SPEC S9, AC1). Beside the load
// button, where to get the Sequence builder (WorksWith).
// Each model (SPEC S4, AC5): another loaded sequence can be planned on the open sequence's scenario, and each one is
// balanced on its own, one after another, with its own stations, chart, people and capacity. The list above them
// names, model by model, the stations past the target line in that model's own balance; nothing is averaged across
// models. Opening another sequence starts over with that one alone.
// The rate card (SPEC S7, D5): one editor below every model's balance, shared with each model's cost view, so a save
// prices them all again (lib/rateCard.ts).
// By role (backend/app/access.py): a Reader opens the loaded sequences and their steps; a Creator also loads files,
// sets the scenario and balances it (the scenario, the stations, the models); the rate card shows only to a PowerUser
// or an Admin (RateCardEditor); team mode and its accounts are the Admin's (TeamPanel). The backend is the guard.
const { t, locale } = useI18n()
const mayLoad = useCan('load_sequences')
const mayBalance = useCan('set_scenario')
const mayManage = useCan('manage_accounts')
provideRateCard()

const rows = ref<SequenceRow[] | null>(null)
// The scenario screen, so a balance file loaded back can set the scenario it was made with.
const taktScreen = ref<InstanceType<typeof TaktScenario> | null>(null)
const shown = ref<SequenceFile | null>(null)
// The open sequence's scenario as the backend accepted it, for its stations; null until then.
const scenario = ref<TaktInputs | null>(null)
// Another sequence or version starts its scenario fresh (TaktScenario is keyed to it), so its stations wait for it.
watch(() => shown.value && `${shown.value.sequence.key}-${shown.value.sequence.version}`, () => {
  scenario.value = null
  models.value = []
  balances.clear()
})

// The other models planned on the open sequence's scenario, in the order they were added.
const models = ref<SequenceRow[]>([])
// Each model's latest balance, by its key and version; null while it has none.
const balances = reactive(new Map<string, Balance | null>())
const keyOf = (row: { key: string, version: number }) => `${row.key}-${row.version}`
// Every grade the models' balances use, for the one rate card editor's rows; it shows once any model has a balance.
const balanced = computed(() => [...balances.values()].filter(balance => balance !== null))
const gradesOnPage = computed(() => gradesOf(balanced.value))

function planned(row: SequenceRow): boolean {
  return Boolean(shown.value && keyOf(row) === keyOf(shown.value.sequence)) || models.value.some(model => keyOf(model) === keyOf(row))
}

function addModel(row: SequenceRow) {
  if (!planned(row))
    models.value = [...models.value, row]
}

function removeModel(row: SequenceRow) {
  models.value = models.value.filter(model => keyOf(model) !== keyOf(row))
  balances.delete(keyOf(row))
}

const summary = computed(() => {
  if (!shown.value || !models.value.length)
    return []
  const all: PlannedModel[] = [
    { name: shown.value.sequence.product_name, version: shown.value.sequence.version, balance: balances.get(keyOf(shown.value.sequence)) ?? null },
    ...models.value.map(model => ({ name: model.product_name, version: model.version, balance: balances.get(keyOf(model)) ?? null })),
  ]
  return modelSummary(all, t)
})
const refusal = ref<string[]>([])
const refusedName = ref('')
const loadedNote = ref('')
const picker = ref<HTMLInputElement | null>(null)

function failed(error: unknown) {
  return error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
}

async function list() {
  try {
    rows.value = await api.sequences()
  }
  catch (error) {
    refusedName.value = ''
    refusal.value = failed(error)
  }
}

async function picked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file)
    return
  refusal.value = []
  loadedNote.value = ''
  try {
    shown.value = await api.load(file)
    loadedNote.value = t('sequences.loaded', { name: file.name })
    await list()
  }
  catch (error) {
    shown.value = null
    refusedName.value = file.name
    refusal.value = failed(error)
  }
}

async function open(row: SequenceRow) {
  try {
    shown.value = await api.sequence(row.key, row.version)
    refusal.value = []
    loadedNote.value = ''
  }
  catch (error) {
    refusedName.value = ''
    refusal.value = failed(error)
  }
}

function minutes(value: number) {
  return value.toLocaleString(locale.value, { maximumFractionDigits: 6 })
}

onMounted(list)
</script>

<template>
  <div class="shell-wrap flex flex-col gap-8 py-8">
    <section v-if="mayLoad" aria-labelledby="load-heading" class="max-w-2xl">
      <h2 id="load-heading" class="mb-1 text-heading-3">{{ t('sequences.loadHeading') }}</h2>
      <p class="mb-3 text-subtle-foreground">{{ t('sequences.loadHelp') }}</p>
      <WorksWith :groups="['before']" class="mb-3" />
      <input ref="picker" type="file" accept=".json,application/json" class="sr-only" tabindex="-1" aria-hidden="true" data-testid="file-input" @change="picked">
      <button type="button" class="obtn" @click="picker?.click()">
        <IconFileUpload class="ic" aria-hidden="true" />{{ t('sequences.pick') }}
      </button>
      <p v-if="loadedNote" role="status" class="mt-3" data-testid="loaded-note">{{ loadedNote }}</p>
      <div v-if="refusal.length" role="alert" class="refused mt-3" data-testid="refusal">
        <p class="font-semibold">{{ refusedName ? t('sequences.refused', { name: refusedName }) : t('sequences.problem') }}</p>
        <ul class="mt-1 list-disc pl-5">
          <li v-for="(message, index) in refusal" :key="index">{{ message }}</li>
        </ul>
      </div>
    </section>

    <section aria-labelledby="sequences-heading">
      <h2 id="sequences-heading" class="mb-3 text-heading-3">{{ t('sequences.heading') }}</h2>
      <p v-if="rows && rows.length === 0" data-testid="no-sequences">{{ t('sequences.none') }}</p>
      <!-- On a narrow screen the table scrolls inside its own box, so the page itself never scrolls sideways. -->
      <div v-else-if="rows" class="relative overflow-x-auto">
        <table class="w-full text-left" data-testid="sequence-table">
          <thead>
            <tr>
              <th scope="col">{{ t('sequences.product') }}</th>
              <th scope="col" class="num">{{ t('sequences.version') }}</th>
              <th scope="col">{{ t('sequences.status') }}</th>
              <th scope="col" class="num">{{ t('sequences.steps') }}</th>
              <th scope="col"><span class="sr-only">{{ t('sequences.open') }}</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rows" :key="`${row.key}-${row.version}`">
              <td>{{ row.product_name }}</td>
              <td class="num">{{ row.version }}</td>
              <td><StatusChip :tone="row.status === 'released' ? 'success' : 'neutral'" :label="t(`sequences.statusWord.${row.status}`)" /></td>
              <td class="num">{{ row.steps }}</td>
              <td>
                <div class="flex flex-wrap gap-2">
                  <button type="button" class="obtn" :aria-label="t('sequences.openNamed', { name: row.product_name, n: row.version })" @click="open(row)">
                    <IconFolderOpen class="ic" aria-hidden="true" />{{ t('sequences.open') }}
                  </button>
                  <button v-if="mayBalance && shown && !planned(row)" type="button" class="obtn" :aria-label="t('sequences.addModelNamed', { name: row.product_name, n: row.version })" data-testid="add-model" @click="addModel(row)">
                    <IconStack2 class="ic" aria-hidden="true" />{{ t('sequences.addModel') }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="shown" aria-labelledby="shown-heading" data-testid="shown-sequence">
      <h2 id="shown-heading" class="mb-1 text-heading-3">
        {{ t('sequences.shownHeading', { name: shown.sequence.product_name, n: shown.sequence.version }) }}
      </h2>
      <p class="mb-3 text-subtle-foreground">{{ t('sequences.readOnly') }}</p>
      <div class="relative overflow-x-auto">
        <table class="w-full text-left" data-testid="step-table">
          <thead>
            <tr>
              <th scope="col" class="num">{{ t('sequences.step') }}</th>
              <th scope="col">{{ t('sequences.operation') }}</th>
              <th scope="col">{{ t('sequences.kind') }}</th>
              <th scope="col" class="num">{{ t('sequences.basicMinutes') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="op in shown.operations" :key="op.op_id">
              <td class="num">{{ op.step }}</td>
              <td>{{ op.operation }}</td>
              <td>{{ t(`sequences.kindWord.${op.kind}`) }}</td>
              <td class="num">{{ minutes(op.basic_time_min) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <p v-if="!mayBalance" class="max-w-3xl" data-testid="reader-note">{{ t('sequences.readerNote') }}</p>

    <!-- Keyed to the opened sequence and version, so opening another one starts its scenario fresh. -->
    <TaktScenario v-if="shown && mayBalance" ref="taktScreen" :key="`${shown.sequence.key}-${shown.sequence.version}`" @worked="scenario = $event" />

    <section v-if="summary.length" aria-labelledby="models-heading" class="max-w-3xl" data-testid="models">
      <h2 id="models-heading" class="mb-1 text-heading-3">{{ t('models.heading') }}</h2>
      <p class="mb-2 text-subtle-foreground">{{ t('models.help') }}</p>
      <ul class="flex flex-col gap-1" role="status">
        <li v-for="(line, index) in summary" :key="index" :class="{ over: line.over }" data-testid="model-line">{{ line.text }}</li>
      </ul>
    </section>

    <StationBalance
      v-if="shown && mayBalance"
      :key="`balance-${shown.sequence.key}-${shown.sequence.version}`"
      :sequence="{ key: shown.sequence.key, version: shown.sequence.version }"
      :scenario="scenario"
      :title="models.length ? t('models.model', { name: shown.sequence.product_name, n: shown.sequence.version }) : undefined"
      @balanced="balances.set(keyOf(shown.sequence), $event)"
      @restore-scenario="taktScreen?.fill($event)"
    />
    <div v-for="model in (mayBalance ? models : [])" :key="`model-${keyOf(model)}`" class="flex flex-col gap-3" data-testid="model">
      <button type="button" class="obtn self-start" :aria-label="t('models.removeNamed', { name: model.product_name, n: model.version })" data-testid="remove-model" @click="removeModel(model)">
        <IconX class="ic" aria-hidden="true" />{{ t('models.remove') }}
      </button>
      <StationBalance
        :sequence="{ key: model.key, version: model.version }"
        :scenario="scenario"
        :title="t('models.model', { name: model.product_name, n: model.version })"
        @balanced="balances.set(keyOf(model), $event)"
        @restore-scenario="taktScreen?.fill($event)"
      />
    </div>
    <RateCardEditor v-if="balanced.length" :grades="gradesOnPage" />
    <TeamPanel v-if="mayManage" />
  </div>
</template>

<style scoped>
th, td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); }
.over { font-weight: 600; color: var(--destructive); }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
</style>
