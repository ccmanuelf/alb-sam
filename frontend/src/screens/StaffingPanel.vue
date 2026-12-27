<script setup lang="ts">
import type { Balance, SkillProblem } from '@/lib/api'
import type { FormulaWords } from '@/lib/formula'
import type { GradeRow, OperatorRow } from '@/lib/staffing'
import { IconPlus, IconTrash } from '@tabler/icons-vue'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import { Input } from '@/components/ui/input'
import { allowed } from '@/lib/balance'
import { clearedText, clearGrade, skillProblemText, staffingMath, withOperator } from '@/lib/staffing'

// Operators, the grade list, people and machines for the stations above (SPEC S6, D6). Several operators may share a
// station, working in parallel. The page keeps the operators and grades while it is open; the stations screen sends them with every balance request, and every figure here is
// the backend's (backend/app/staffing.py). Each grade pick per step sits in the station list, beside its step.
const props = defineProps<{ balance: Balance, problems: SkillProblem[] }>()
const operators = defineModel<OperatorRow[]>('operators', { required: true })
const grades = defineModel<GradeRow[]>('grades', { required: true })
const { t, locale } = useI18n()
// Element ids of this panel's own, so two models on one page never share one.
const uid = useId()

const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const math = computed(() => staffingMath(props.balance, t, words.value))
const refusal = computed(() => props.problems.map(problem => skillProblemText(problem, t)))

function addOperator() {
  operators.value = withOperator(operators.value, null, n => t('staffing.defaultName', { n }))
}

function removeOperator(index: number) {
  operators.value = operators.value.filter((_, i) => i !== index)
}

function setStation(index: number, value: string) {
  operators.value = operators.value.map((op, i) => (i === index ? { ...op, station: value === '' ? null : Number(value) } : op))
}

function addGrade() {
  grades.value = [...grades.value, { name: '', pct: '' }]
}

// A grade renamed or removed: the marks that used its old name are cleared, and the page says which. The new list is
// passed on, since a model's value changes only once the parent takes it.
const gradeNote = ref('')

function setGrades(next: GradeRow[], old: string) {
  grades.value = next
  const { rows, cleared } = clearGrade(operators.value, next, old)
  if (cleared.length) {
    operators.value = rows
    gradeNote.value = clearedText(old, cleared, t)
  }
}

function renameGrade(index: number, value: string) {
  const old = grades.value[index]?.name ?? ''
  if (old !== value)
    setGrades(grades.value.map((grade, i) => (i === index ? { ...grade, name: value } : grade)), old)
}

function removeGrade(index: number) {
  setGrades(grades.value.filter((_, i) => i !== index), grades.value[index]?.name ?? '')
}
</script>

<template>
  <section :aria-labelledby="`${uid}-staffing-heading`" class="flex max-w-3xl flex-col gap-4" data-testid="staffing">
    <div>
      <h3 :id="`${uid}-staffing-heading`" class="mb-1 text-heading-3">{{ t('staffing.heading') }}</h3>
      <p class="text-subtle-foreground">{{ t('staffing.help') }}</p>
    </div>

    <div v-if="refusal.length" role="alert" class="refused" data-testid="skill-refusal">
      <p class="font-semibold">{{ t('staffing.refused') }}</p>
      <ul class="mt-1 list-disc pl-5">
        <li v-for="(line, index) in refusal" :key="index">{{ line }}</li>
      </ul>
    </div>

    <div>
      <h4 class="mb-1 font-semibold">{{ t('staffing.operatorsHeading') }}</h4>
      <table class="compact" data-testid="operator-list">
        <colgroup><col class="w-[40%]"><col class="w-[22%]"><col class="w-[26%]"><col class="w-[12%]"></colgroup>
        <thead>
          <tr>
            <th scope="col">{{ t('staffing.operatorName') }}</th>
            <th scope="col">{{ t('staffing.rate') }}</th>
            <th scope="col">{{ t('staffing.station') }}</th>
            <th scope="col"><span class="sr-only">{{ t('staffing.remove') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(op, index) in operators" :key="index" data-testid="operator-row">
            <td><Input v-model="op.name" :aria-label="t('staffing.operatorName')" /></td>
            <td><Input v-model="op.rate" type="number" inputmode="decimal" step="any" :aria-label="t('staffing.rate')" /></td>
            <td>
              <select class="pick" :value="op.station ?? ''" :aria-label="t('staffing.station')" @change="setStation(index, ($event.target as HTMLSelectElement).value)">
                <option value="">{{ t('staffing.noStation') }}</option>
                <option v-for="station in balance.stations" :key="station.number" :value="station.number">{{ station.number }}</option>
              </select>
            </td>
            <td>
              <button type="button" class="ibtn" :aria-label="t('staffing.removeNamed', { name: op.name || t('staffing.operatorN', { n: index + 1 }) })" @click="removeOperator(index)">
                <IconTrash class="ic" aria-hidden="true" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <button type="button" class="obtn mt-2" data-testid="add-operator" @click="addOperator">
        <IconPlus class="ic" aria-hidden="true" />{{ t('staffing.addOperator') }}
      </button>
    </div>

    <div>
      <h4 class="mb-1 font-semibold">{{ t('staffing.gradesHeading') }}</h4>
      <p class="mb-1 text-subtle-foreground">{{ t('staffing.gradesHelp') }}</p>
      <table class="compact" data-testid="grade-list">
        <colgroup><col class="w-[44%]"><col class="w-[44%]"><col class="w-[12%]"></colgroup>
        <thead>
          <tr>
            <th scope="col">{{ t('staffing.gradeName') }}</th>
            <th scope="col">{{ t('staffing.gradePct') }}</th>
            <th scope="col"><span class="sr-only">{{ t('staffing.remove') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(grade, index) in grades" :key="index" data-testid="grade-row">
            <td><Input :model-value="grade.name" :aria-label="t('staffing.gradeName')" @update:model-value="renameGrade(index, String($event))" /></td>
            <td><Input v-model="grade.pct" type="number" inputmode="decimal" step="any" :aria-label="t('staffing.gradePct')" /></td>
            <td>
              <button type="button" class="ibtn" :aria-label="t('staffing.removeNamed', { name: grade.name || t('staffing.gradeN', { n: index + 1 }) })" @click="removeGrade(index)">
                <IconTrash class="ic" aria-hidden="true" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <button type="button" class="obtn mt-2" data-testid="add-grade" @click="addGrade">
        <IconPlus class="ic" aria-hidden="true" />{{ t('staffing.addGrade') }}
      </button>
      <p v-if="gradeNote" role="status" class="mt-1" data-testid="grade-note">{{ gradeNote }}</p>
    </div>

    <p class="font-semibold" data-testid="people-total">{{ t('staffing.peopleTotal', { n: balance.people_total }) }}</p>

    <div>
      <h4 class="mb-1 font-semibold">{{ t('staffing.machinesHeading') }}</h4>
      <p class="mb-1 text-subtle-foreground">{{ t('staffing.machinesHelp') }}</p>
      <p v-if="!balance.machines.length" data-testid="no-machines">{{ t('staffing.noMachines') }}</p>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-left" data-testid="machines">
          <thead>
            <tr>
              <th scope="col">{{ t('staffing.machineCol') }}</th>
              <th scope="col">{{ t('staffing.stepsCol') }}</th>
              <th scope="col" class="num">{{ t('staffing.pieceCol') }}</th>
              <th scope="col" class="num">{{ t('staffing.neededCol') }}</th>
              <th scope="col" class="num">{{ t('staffing.wholeCol') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="machine in balance.machines" :key="machine.machine_tool" data-testid="machine-row">
              <td>{{ machine.machine_tool }}</td>
              <td>{{ machine.op_ids.join(', ') }}</td>
              <td class="num">{{ allowed(machine.piece_min, locale) }}</td>
              <td class="num">{{ allowed(machine.needed, locale) }}</td>
              <td class="num">{{ machine.whole }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mt-1 text-label font-normal text-subtle-foreground" data-testid="round-note">{{ t('staffing.roundNote') }}</p>
    </div>

    <section :aria-labelledby="`${uid}-staffing-math-heading`" data-testid="staffing-math">
      <h4 :id="`${uid}-staffing-math-heading`" class="text-heading-3">{{ t('staffing.math.heading') }}</h4>
      <p class="text-subtle-foreground">{{ t('calc.mathLead') }}</p>
      <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
      <MathStep v-for="(item, index) in math" :key="index" :index="index + 1" :title="item.title" :result="item.result">
        <FormulaLine v-for="(f, n) in item.formulas" :key="n" :formula="f" />
      </MathStep>
      <p class="rules mt-3" data-testid="staffing-rules">{{ t('staffing.math.rules') }}</p>
    </section>
  </section>
</template>

<style scoped>
p, li, td { overflow-wrap: anywhere; }
th, td { padding: 6px 8px 6px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); text-align: left; }
.compact { width: 100%; table-layout: fixed; }
.compact th { font-size: 13px; }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
.pick { width: 100%; min-width: 0; min-height: 32px; border: 1px solid var(--input); border-radius: var(--radius-md); background: var(--card); color: var(--foreground); padding: 0 4px; }
.rules { border-top: 1px solid var(--border); padding-top: 10px; }
</style>
