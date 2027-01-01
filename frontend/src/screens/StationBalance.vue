<script setup lang="ts">
import type { ActualProblem, Balance, BalanceStation, FileProblem, MoveProblem, SequenceRef, Skill, SkillProblem, StationOperator, TaktInputs } from '@/lib/api'
import type { ActualForm } from '@/lib/capacity'
import type { FormulaWords } from '@/lib/formula'
import type { GradeRow, OperatorRow } from '@/lib/staffing'
import { IconAlertTriangle, IconArrowsExchange, IconDownload, IconFileImport, IconLayoutColumns, IconUserPlus } from '@tabler/icons-vue'
import { useEventListener } from '@vueuse/core'
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import StatusChip from '@/components/shared/StatusChip.vue'
import ChartCanvas from '@/components/shared/ChartCanvas.vue'
import Field from '@/components/shared/Field.vue'
import WorksWith from '@/components/shared/WorksWith.vue'
import { api, ApiError } from '@/lib/api'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import { allowed, bundleMath, chartAction, flagText, perBundleText, refusalText, stackedChart } from '@/lib/balance'
import { balanceFileName, fileProblemText, restoredRows } from '@/lib/balanceFile'
import { actualRequest, emptyActual } from '@/lib/capacity'
import { droppedText, gradeRows, skillRequest, staffed, withOperator, withoutDropped } from '@/lib/staffing'
import { useCan } from '@/lib/session'
import { minutes } from '@/lib/takt'
import CalculatorPanel from '@/screens/CalculatorPanel.vue'
import CapacityPanel from '@/screens/CapacityPanel.vue'
import CostPanel from '@/screens/CostPanel.vue'
import StaffingPanel from '@/screens/StaffingPanel.vue'

// Stations for the open sequence against its takt scenario (SPEC S3, D2, AC3). The backend proposes them by ranked
// positional weight and works out every figure (backend/app/balance.py); a hand move goes through the backend too,
// which refuses one that would put a step before a step it must follow, naming both, and flags a station past the
// target line. A step is moved on the chart itself: a click on its segment selects it, a click on another station's
// bar or on the new-station column moves it there (lib/balance.ts, chartAction). A canvas can't be reached by keyboard,
// so the form below the chart makes the same move for the keyboard and a screen reader, through the same route.
// Nothing is kept: the stations last while the page is open, and the page sends them with each move, with its operators
// and grade list (StaffingPanel); a station may be given more operators, working in parallel, from its own list, so every figure for an operator, people and machines is the backend's too. After a
// proposal or a move, a station with no operator gets one (lib/staffing.ts, staffed); an edit to the operators or the
// grades works the same stations out again shortly after the typing pauses. A grade the backend drops, because its
// step is no longer in its operator's station, is taken off the operator's row too, and the page says so. The
// capacity panel under them shows the backend's output from the slowest station and the balance measures; its actual
// result's fields go with every request too, and an edit to them works the same stations out again the same way. The
// calculator panel under it (CalculatorPanel, SPEC S8) shows an optional calculator's capacity answer beside this
// balance's plan. The cost view under it (CostPanel, SPEC S7) shows only to a PowerUser or an Admin, and prices each
// answer's balance.
//
// Bundles and waiting (SPEC S5): a step whose time basis is per bundle sits in its station with its share per piece,
// the backend's allowed minutes per bundle ÷ the scenario's bundle size, and each station shows its waiting per piece,
// the slowest station's cycle less its own, with the math under the stations. Each model planned on the scenario has
// a screen of its own (SequenceList): its own stations, chart, people and capacity. `title` names the model when there
// is more than one; each answer, or none, goes up as `balanced`, for the list of models past the target line.
//
// The balance file is the balance on the page as JSON (backend/app/balance_file.py): the backend writes it from what
// the page sends and the page downloads it; a balance file loaded back is checked by the backend, refused by name when
// it balances another sequence version or one not loaded, and restores this balance's stations, operators and grades,
// and the scenario above (sent up as `restoreScenario`).
const props = defineProps<{ sequence: SequenceRef, scenario: TaktInputs | null, title?: string }>()
// Moving steps by hand, on the chart or the form, and loading a balance file back go through the hand-move route
// (POST /api/balance/stations); a session that may not call it (lib/session.ts, edit_balance) is offered neither, and
// the backend refuses the call anyway.
const mayEdit = useCan('edit_balance')
const emit = defineEmits<{ balanced: [balance: Balance | null], restoreScenario: [inputs: TaktInputs] }>()
const { t, locale } = useI18n()
// Element ids of this screen's own, so two models on one page never share one.
const uid = useId()

const balance = ref<Balance | null>(null)
const refused = ref<MoveProblem[]>([])
const failure = ref<string[]>([])
const movedNote = ref('')
const droppedNote = ref<string[]>([])
const pending = ref(false)
const moveStep = ref('')
const moveTo = ref('')
// The step selected on the chart, to be moved by the next click on another station's bar.
const selected = ref<string | null>(null)
const operators = ref<OperatorRow[]>([])
// The grade list, from the backend's built-in one at the first answer (SPEC D6); sent once the page holds it.
const grades = ref<GradeRow[]>([])
const gradesHeld = ref(false)
const skillProblems = ref<SkillProblem[]>([])
// The actual result's fields (CapacityPanel), sent with each request while any is filled in.
const actual = ref<ActualForm>(emptyActual())
const actualProblems = ref<ActualProblem[]>([])
const fileProblems = ref<FileProblem[]>([])
const fileFailure = ref<string[]>([])
const fileNote = ref('')
const fileRefusedName = ref('')
const balancePicker = ref<HTMLInputElement | null>(null)
let asked = 0
let againAfter = false
let timer: ReturnType<typeof setTimeout> | undefined

function skill(): Skill {
  const request = skillRequest(grades.value, operators.value)
  return gradesHeld.value ? request : { operators: request.operators } as Skill
}

// After the stations change, each operator takes the station the backend moved it to, and every station gets one.
// `sent` is the operator rows as they were when the request went out, so each answer is matched to its own row.
function restaff(answer: Balance, sent: OperatorRow[]) {
  if (!gradesHeld.value) {
    grades.value = gradeRows(answer.grades)
    gradesHeld.value = true
  }
  operators.value = staffed(operators.value, sent, answer.operators, answer.stations.length, n => t('staffing.defaultName', { n }))
}

function failed(error: unknown) {
  return error instanceof ApiError ? error.messages : [t('sequences.unreachable')]
}

// A proposal or a move may put the stations elsewhere, so a selection made on the old ones ends there, and the chart
// and the move form wait for its answer. Working the same stations out again (a new scenario, an edit to the operators
// or the grades) is quiet: the stations stay, so the selection does too, and nothing waits on it.
async function ask(work: () => Promise<Balance>, after?: (answer: Balance) => void, quiet = false) {
  const mine = ++asked
  if (!quiet) {
    selected.value = null
    pending.value = true
  }
  try {
    const answer = await work()
    if (mine !== asked)
      return
    balance.value = answer
    emit('balanced', answer)
    refused.value = []
    failure.value = []
    skillProblems.value = []
    actualProblems.value = []
    after?.(answer)
    if (answer.grades_dropped.length) {
      operators.value = withoutDropped(operators.value, answer.grades_dropped)
      droppedNote.value = droppedText(answer.grades_dropped, t)
    }
  }
  catch (error) {
    if (mine !== asked)
      return
    refused.value = error instanceof ApiError ? error.moveRefused : []
    skillProblems.value = error instanceof ApiError ? error.skillRefused : []
    actualProblems.value = error instanceof ApiError ? error.actualRefused : []
    failure.value = refused.value.length || skillProblems.value.length || actualProblems.value.length ? [] : failed(error)
  }
  finally {
    if (mine === asked) {
      pending.value = false
      // Asked again while a proposal or a move was out: done now, with the stations that answer gave.
      if (againAfter) {
        againAfter = false
        again()
      }
    }
  }
}

function propose() {
  if (!props.scenario)
    return
  const scenario = props.scenario
  const sent = operators.value.slice()
  movedNote.value = ''
  droppedNote.value = []
  ask(() => api.balance(props.sequence, scenario, skill(), actualRequest(actual.value)), answer => restaff(answer, sent))
}

// One move, from the form or from the chart, through the backend's route.
function send(opId: string, to: number) {
  if (!mayEdit.value || !balance.value || !props.scenario)
    return
  const scenario = props.scenario
  const stations = balance.value.stations.map(station => station.op_ids)
  const sent = operators.value.slice()
  movedNote.value = ''
  droppedNote.value = []
  ask(() => api.restation(props.sequence, scenario, stations, { op_id: opId, to }, skill(), actualRequest(actual.value)), (answer) => {
    restaff(answer, sent)
    if (answer.moved)
      movedNote.value = t('balance.moved', { step: answer.moved.op_id, to: answer.moved.to })
    moveTo.value = ''
  })
}

function move() {
  if (moveStep.value && moveTo.value)
    send(moveStep.value, Number(moveTo.value))
}

function picked(column: number, layer: number | null) {
  if (!mayEdit.value || !balance.value || pending.value)
    return
  const action = chartAction(balance.value, selected.value, column, layer)
  if (action.kind === 'select')
    selected.value = action.opId
  else if (action.kind === 'clear')
    selected.value = null
  else if (action.kind === 'move')
    send(action.opId, action.to)
}

// The balance on the page, written by the backend as the balance file, downloaded under the sequence's name.
async function download() {
  if (!balance.value || !props.scenario)
    return
  fileProblems.value = []
  fileFailure.value = []
  try {
    const data = await api.balanceFile(props.sequence, props.scenario, balance.value.stations.map(station => station.op_ids), skillRequest(grades.value, operators.value))
    const name = balanceFileName(props.sequence.key, props.sequence.version)
    const url = URL.createObjectURL(new Blob([`${JSON.stringify(data, null, 2)}\n`], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url
    link.download = name
    link.click()
    URL.revokeObjectURL(url)
    fileNote.value = t('balanceFile.saved', { name })
  }
  catch (error) {
    fileNote.value = ''
    fileFailure.value = failed(error)
  }
}

// A balance file loaded back: the backend checks it against this balance's sequence, then the page takes its
// operators, grades and scenario, and asks for its stations.
async function pickedBalance(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !mayEdit.value)
    return
  fileProblems.value = []
  fileFailure.value = []
  fileNote.value = ''
  try {
    const restore = await api.readBalanceFile(file, props.sequence)
    const rows = restoredRows(restore.skill)
    grades.value = rows.grades
    gradesHeld.value = true
    operators.value = rows.operators
    actual.value = emptyActual()
    emit('restoreScenario', restore.scenario)
    movedNote.value = ''
    droppedNote.value = []
    fileNote.value = restore.figures_match
      ? t('balanceFile.restored', { name: file.name })
      : t('balanceFile.restoredDiffer', { name: file.name, parts: restore.differences.map(part => t(`balanceFile.part.${part}`)).join(', ') })
    const skillNow: Skill = { grades: restore.skill.grades, operators: restore.skill.operators }
    ask(() => api.restation(props.sequence, restore.scenario, restore.stations, undefined, skillNow))
  }
  catch (error) {
    fileRefusedName.value = file.name
    fileProblems.value = error instanceof ApiError ? error.fileRefused : []
    fileFailure.value = fileProblems.value.length ? [] : failed(error)
  }
}

useEventListener(window, 'keydown', (event: KeyboardEvent) => {
  if (event.key === 'Escape' && selected.value !== null)
    selected.value = null
})

// A changed scenario keeps the stations and works them out again against the new target line; Propose again starts
// over. While the scenario is refused above, the stations wait for it.
function again() {
  // Never in place of a proposal or a move still out, which would drop its answer: after it instead.
  if (pending.value) {
    againAfter = true
    return
  }
  if (props.scenario && balance.value) {
    const scenario = props.scenario
    const stations = balance.value.stations.map(station => station.op_ids)
    ask(() => api.restation(props.sequence, scenario, stations, undefined, skill(), actualRequest(actual.value)), undefined, true)
  }
}

watch(() => props.scenario, again, { deep: true })
// An edit to the operators, the grades or the actual result: asked again shortly after the typing pauses.
watch([operators, grades, actual], () => {
  clearTimeout(timer)
  timer = setTimeout(again, 200)
}, { deep: true })
onBeforeUnmount(() => clearTimeout(timer))

// The operators who work a station, in list order: parallel operators, each doing the whole station's work on
// different pieces. Each has a column in the station's step list, with its time for each step (the backend's, matched
// by name) and its grade on that step ('' for none: the step is worked at the operator's rate). A station the page
// names no operator for has one column, worked at 100%, with no grade to pick.
interface Column {
  row: OperatorRow | undefined
  timed: StationOperator | undefined
}

function columns(station: BalanceStation): Column[] {
  const rows = operators.value.filter(op => op.station === station.number)
  if (!rows.length)
    return [{ row: undefined, timed: station.operators[0] }]
  return rows.map(row => ({ row, timed: station.operators.find(op => op.name !== null && op.name === row.name.trim()) }))
}

function stepTime(column: Column, opId: string): string {
  return column.timed?.steps_operator.find(line => line.op_id === opId)?.operator_min ?? ''
}

function setGrade(row: OperatorRow, opId: string, grade: string) {
  const marks = { ...row.grades }
  if (grade)
    marks[opId] = grade
  else
    delete marks[opId]
  row.grades = marks
}

// One more operator at a station, working in parallel with the ones it has.
function addToStation(number: number) {
  operators.value = withOperator(operators.value, number, n => t('staffing.defaultName', { n }))
}

function operatorText(operator: StationOperator): string {
  return operator.name
    ? t('staffing.stationOperator', { name: operator.name, rate: allowed(operator.rate_pct, locale.value), value: allowed(operator.operator_min, locale.value) })
    : t('staffing.noOperator', { value: allowed(operator.operator_min, locale.value) })
}

const chart = computed(() => (balance.value ? stackedChart(balance.value, t, locale.value, selected.value) : null))
const flags = computed(() => (balance.value ? balance.value.flags.map(flag => flagText(flag, balance.value!, t, locale.value)) : []))
const steps = computed(() => new Map((balance.value?.steps ?? []).map(step => [step.op_id, step])))
const stationOf = computed(() => new Map((balance.value?.stations ?? []).flatMap(station => station.op_ids.map(id => [id, station.number] as const))))
const targets = computed(() => {
  const count = balance.value?.stations.length ?? 0
  const from = stationOf.value.get(moveStep.value)
  return [
    ...Array.from({ length: count }, (_, i) => i + 1).filter(n => n !== from).map(n => ({ value: String(n), label: t('balance.station', { n }) })),
    { value: String(count + 1), label: t('balance.newStation') },
  ]
})
const shown = computed(() => Boolean(balance.value && props.scenario))
const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const math = computed(() => (balance.value ? bundleMath(balance.value, t, words.value) : []))
// While the scenario is refused above, this model has no balance to count in the list of models.
watch(shown, (now) => {
  if (!now)
    emit('balanced', null)
})
</script>

<template>
  <section :aria-labelledby="`${uid}-heading`" data-testid="balance">
    <h2 :id="`${uid}-heading`" class="mb-1 text-heading-3">{{ title ? `${t('balance.heading')} · ${title}` : t('balance.heading') }}</h2>
    <p class="mb-3 max-w-3xl text-subtle-foreground">{{ t('balance.help') }}</p>
    <p v-if="!scenario" class="mb-3" data-testid="balance-waiting">{{ t('balance.waiting') }}</p>
    <div class="flex flex-wrap gap-2">
      <button type="button" class="obtn" :disabled="!scenario" data-testid="propose" @click="propose">
        <IconLayoutColumns class="ic" aria-hidden="true" />{{ balance ? t('balance.again') : t('balance.propose') }}
      </button>
      <input ref="balancePicker" type="file" accept=".json,application/json" class="sr-only" tabindex="-1" aria-hidden="true" data-testid="balance-file-input" @change="pickedBalance">
      <button v-if="mayEdit" type="button" class="obtn" data-testid="balance-file-load" @click="balancePicker?.click()">
        <IconFileImport class="ic" aria-hidden="true" />{{ t('balanceFile.load') }}
      </button>
    </div>
    <p v-if="fileNote" role="status" class="mt-3 max-w-3xl" data-testid="balance-file-note">{{ fileNote }}</p>
    <div v-if="fileProblems.length || fileFailure.length" role="alert" class="refused mt-3 max-w-3xl" data-testid="balance-file-refusal">
      <p class="font-semibold">{{ fileProblems.length ? t('balanceFile.refused', { name: fileRefusedName }) : t('sequences.problem') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(problem, index) in fileProblems" :key="index">{{ fileProblemText(problem, t) }}</li>
        <li v-for="(line, index) in fileFailure" :key="`f-${index}`">{{ line }}</li>
      </ul>
    </div>

    <div v-if="failure.length" role="alert" class="refused mt-3 max-w-3xl" data-testid="balance-failure">
      <p class="font-semibold">{{ t('sequences.problem') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(line, index) in failure" :key="index">{{ line }}</li>
      </ul>
    </div>

    <div v-if="shown && balance && chart" class="mt-4 flex flex-col gap-6" :aria-busy="pending">
      <p class="max-w-3xl text-subtle-foreground" data-testid="balance-settings">
        {{ t('balance.settings', { pf: balance.settings.personal_fatigue_percent.toLocaleString(locale), md: balance.settings.machine_delay_percent.toLocaleString(locale) }) }}
        <span v-if="balance.steps.some(step => step.bundle_allowed_min !== null)" data-testid="bundle-size">{{ t('balance.bundleSize', { n: balance.bundle_pieces.toLocaleString(locale) }) }}</span>
      </p>

      <figure class="max-w-3xl" data-testid="balance-chart">
        <ChartCanvas stacked :labels="chart.labels" :series="chart.series" :selected-segment="chart.selectedSegment" :bad-indexes="chart.badIndexes" :lines="chart.lines" :axis-label="t('balance.chart.axis')" :ariaLabel="chart.ariaLabel" @pick="picked" />
        <p v-if="mayEdit" class="mt-2 text-label font-normal" role="status" data-testid="chart-selection">
          {{ selected ? t('balance.chart.selected', { step: selected, n: stationOf.get(selected) }) : t('balance.chart.howToMove') }}
        </p>
        <figcaption>
          <ul class="mt-2 flex flex-col gap-1 text-label font-normal text-muted-foreground" data-testid="balance-key">
            <li>{{ t('balance.chart.keyBars') }}</li>
            <li>{{ t('takt.chart.keyTakt', { value: minutes(balance.takt.takt_min, locale) }) }}</li>
            <li>{{ t('balance.chart.keyTarget', { value: minutes(balance.takt.target_cycle_min, locale) }) }}</li>
          </ul>
        </figcaption>
      </figure>

      <div v-if="flags.length" class="refused max-w-3xl" role="status" data-testid="balance-flags">
        <p class="flex items-center gap-2 font-semibold"><IconAlertTriangle class="ic" aria-hidden="true" />{{ t('balance.flagged') }}</p>
        <ul class="mt-1 list-disc pl-5">
          <li v-for="(line, index) in flags" :key="index">{{ line }}</li>
        </ul>
      </div>

      <form v-if="mayEdit" class="max-w-3xl" data-testid="move-form" @submit.prevent="move">
        <h3 class="mb-2 text-heading-3">{{ t('balance.moveHeading') }}</h3>
        <p class="mb-2 text-subtle-foreground">{{ t('balance.moveFormHelp') }}</p>
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <Field v-slot="{ id }" :label="t('balance.moveStep')">
            <select :id="id" v-model="moveStep" class="pick">
              <option value="" disabled>{{ t('balance.choose') }}</option>
              <option v-for="step in balance.steps" :key="step.op_id" :value="step.op_id">{{ t('balance.stepOption', { step: step.op_id, operation: step.operation, n: stationOf.get(step.op_id) }) }}</option>
            </select>
          </Field>
          <Field v-slot="{ id }" :label="t('balance.moveTo')">
            <select :id="id" v-model="moveTo" class="pick" :disabled="!moveStep">
              <option value="" disabled>{{ t('balance.choose') }}</option>
              <option v-for="option in targets" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
          </Field>
          <button type="submit" class="obtn" :disabled="!moveStep || !moveTo || pending" data-testid="move">
            <IconArrowsExchange class="ic" aria-hidden="true" />{{ t('balance.moveButton') }}
          </button>
        </div>
        <div v-if="refused.length" role="alert" class="refused mt-3" data-testid="move-refusal">
          <p class="font-semibold">{{ t('balance.refused') }}</p>
          <ul class="mt-1 list-disc pl-5">
            <li v-for="(problem, index) in refused" :key="index">{{ refusalText(problem, t) }}</li>
          </ul>
        </div>
        <p v-if="movedNote" role="status" class="mt-3" data-testid="moved-note">{{ movedNote }}</p>
        <p v-for="(line, index) in droppedNote" :key="index" role="status" class="mt-1" data-testid="dropped-note">{{ line }}</p>
      </form>

      <div class="flex max-w-3xl flex-col gap-4" data-testid="station-list">
        <section v-for="station in balance.stations" :key="station.number" :aria-labelledby="`${uid}-station-${station.number}`" data-testid="station">
          <h3 :id="`${uid}-station-${station.number}`" class="mb-1 flex flex-wrap items-center gap-2 font-semibold">
            <span data-testid="station-total">{{ t('balance.stationTotal', { n: station.number, value: allowed(station.allowed_min, locale) }) }}</span>
            <StatusChip v-if="station.over_target" tone="danger" chip :label="t('balance.pastTarget')" />
          </h3>
          <p class="mb-1 flex flex-wrap gap-x-4 text-label font-normal">
            <span v-for="(operator, k) in station.operators" :key="k" data-testid="station-operator">{{ operatorText(operator) }}</span>
            <span v-if="station.operators.length > 1" data-testid="station-cycle">{{ t('staffing.cycle', { count: station.operators.length, value: allowed(station.cycle_min, locale) }) }}</span>
            <span data-testid="station-people">{{ t('staffing.people', { n: station.people }) }}</span>
            <span v-if="balance.stations.length > 1" data-testid="station-waiting">{{ t('balance.waitingAt', { value: allowed(station.waiting_min, locale) }) }}</span>
            <span v-if="station.machine_tools.length" data-testid="station-machines">{{ t('staffing.machinesAt', { tools: station.machine_tools.join(', ') }) }}</span>
          </p>
          <div class="overflow-x-auto">
            <table class="w-full text-left">
              <thead>
                <tr>
                  <th scope="col">{{ t('sequences.step') }}</th>
                  <th scope="col">{{ t('sequences.operation') }}</th>
                  <th scope="col" class="num">{{ t('balance.allowedCol') }}</th>
                  <th scope="col" class="num">{{ t('balance.weightCol') }}</th>
                  <template v-for="(column, c) in columns(station)" :key="c">
                    <th scope="col" class="num">{{ columns(station).length > 1 ? t('staffing.operatorColFor', { name: column.row?.name }) : t('staffing.operatorCol') }}</th>
                    <th scope="col">{{ columns(station).length > 1 ? t('staffing.gradeColFor', { name: column.row?.name }) : t('staffing.gradeCol') }}</th>
                  </template>
                </tr>
              </thead>
              <tbody>
                <tr v-for="id in station.op_ids" :key="id" data-testid="station-step" :class="{ chosen: id === selected }">
                  <td>{{ id }}</td>
                  <td>{{ steps.get(id)?.operation }}</td>
                  <td class="num">
                    {{ allowed(steps.get(id)?.allowed_min ?? '0', locale) }}
                    <span v-if="steps.get(id)?.bundle_allowed_min" class="block text-label font-normal text-subtle-foreground" data-testid="per-bundle">{{ perBundleText(steps.get(id)!, balance, t, locale) }}</span>
                  </td>
                  <td class="num">{{ allowed(steps.get(id)?.weight_min ?? '0', locale) }}</td>
                  <template v-for="(column, c) in columns(station)" :key="c">
                    <td class="num" data-testid="step-operator-min">{{ allowed(stepTime(column, id), locale) }}</td>
                    <td>
                      <select
                        class="pick grade"
                        :value="column.row?.grades[id] ?? ''"
                        :disabled="!column.row"
                        :aria-label="t('staffing.gradeFor', { name: column.row?.name ?? t('staffing.noStation'), step: id })"
                        data-testid="grade-pick"
                        @change="column.row && setGrade(column.row, id, ($event.target as HTMLSelectElement).value)"
                      >
                        <option value="">{{ t('staffing.atRate') }}</option>
                        <option v-for="grade in grades" :key="grade.name" :value="grade.name">{{ grade.name }}</option>
                      </select>
                    </td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
          <button type="button" class="obtn mt-2" data-testid="add-to-station" @click="addToStation(station.number)">
            <IconUserPlus class="ic" aria-hidden="true" />{{ t('staffing.addToStation', { n: station.number }) }}
          </button>
        </section>
      </div>

      <section v-if="math.length" :aria-labelledby="`${uid}-bundle-math`" class="max-w-3xl" data-testid="bundle-math">
        <h3 :id="`${uid}-bundle-math`" class="text-heading-3">{{ t('balance.math.heading') }}</h3>
        <p class="text-subtle-foreground">{{ t('calc.mathLead') }}</p>
        <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
        <MathStep v-for="(item, index) in math" :key="index" :index="index + 1" :title="item.title" :result="item.result">
          <FormulaLine v-for="(f, k) in item.formulas" :key="k" :formula="f" />
        </MathStep>
        <p class="rules mt-3" data-testid="bundle-rule">{{ t('balance.math.rule') }}</p>
      </section>

      <StaffingPanel v-model:operators="operators" v-model:grades="grades" :balance="balance" :problems="skillProblems" />

      <CapacityPanel v-model:actual="actual" :balance="balance" :problems="actualProblems" />

      <CalculatorPanel :balance="balance" />

      <CostPanel :balance="balance" />

      <section :aria-labelledby="`${uid}-file-heading`" class="max-w-3xl" data-testid="balance-file">
        <h3 :id="`${uid}-file-heading`" class="mb-1 text-heading-3">{{ t('balanceFile.heading') }}</h3>
        <p class="mb-3 text-subtle-foreground">{{ t('balanceFile.help') }}</p>
        <button type="button" class="obtn" :disabled="pending" data-testid="balance-file-download" @click="download">
          <IconDownload class="ic" aria-hidden="true" />{{ t('balanceFile.download') }}
        </button>
        <!-- The apps that take this balance file next (WorksWith), all planned for now. -->
        <WorksWith :groups="['after']" class="mt-3" />
      </section>
    </div>
  </section>
</template>

<style scoped>
p, li, td { overflow-wrap: anywhere; }
th, td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); }
/* The step selected on the chart, in the list too, in the chart's selected color. */
tr.chosen td { background: var(--primary-soft); }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
.pick { width: 100%; min-width: 0; min-height: 42px; border: 1px solid var(--input); border-radius: var(--radius-md); background: var(--card); color: var(--foreground); padding: 0 8px; }
.pick:disabled { opacity: 0.5; cursor: not-allowed; }
.pick.grade { min-height: 32px; min-width: 88px; }
.rules { border-top: 1px solid var(--border); padding-top: 10px; }
</style>
