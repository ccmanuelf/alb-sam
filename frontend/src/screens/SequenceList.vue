<script setup lang="ts">
import type { SequenceFile, SequenceRow, TaktInputs } from '@/lib/api'
import { IconFileUpload, IconFolderOpen } from '@tabler/icons-vue'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import StatusChip from '@/components/shared/StatusChip.vue'
import { api, ApiError } from '@/lib/api'
import StationBalance from '@/screens/StationBalance.vue'
import TaktScenario from '@/screens/TaktScenario.vue'

// The front door so far: load a sequence file saved by the Sequence builder, see every loaded one, open one, read
// only, set takt and the target line for it, and balance it into stations. ALB-SAM never edits a sequence. A file that fails the format v1
// reader is refused, with one line for each problem, each naming the step at fault (SPEC S9, AC1).
const { t, locale } = useI18n()

const rows = ref<SequenceRow[] | null>(null)
const shown = ref<SequenceFile | null>(null)
// The open sequence's scenario as the backend accepted it, for its stations; null until then.
const scenario = ref<TaktInputs | null>(null)
// Another sequence or version starts its scenario fresh (TaktScenario is keyed to it), so its stations wait for it.
watch(() => shown.value && `${shown.value.sequence.key}-${shown.value.sequence.version}`, () => {
  scenario.value = null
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
    <section aria-labelledby="load-heading" class="max-w-2xl">
      <h2 id="load-heading" class="mb-1 text-heading-3">{{ t('sequences.loadHeading') }}</h2>
      <p class="mb-3 text-subtle-foreground">{{ t('sequences.loadHelp') }}</p>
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
      <div v-else-if="rows" class="overflow-x-auto">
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
                <button type="button" class="obtn" :aria-label="t('sequences.openNamed', { name: row.product_name, n: row.version })" @click="open(row)">
                  <IconFolderOpen class="ic" aria-hidden="true" />{{ t('sequences.open') }}
                </button>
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
      <div class="overflow-x-auto">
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

    <!-- Keyed to the opened sequence and version, so opening another one starts its scenario fresh. -->
    <TaktScenario v-if="shown" :key="`${shown.sequence.key}-${shown.sequence.version}`" @worked="scenario = $event" />
    <StationBalance
      v-if="shown"
      :key="`balance-${shown.sequence.key}-${shown.sequence.version}`"
      :sequence="{ key: shown.sequence.key, version: shown.sequence.version }"
      :scenario="scenario"
    />
  </div>
</template>

<style scoped>
th, td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
</style>
