<script setup lang="ts">
import type { ActualProblem, Balance } from '@/lib/api'
import type { ActualForm } from '@/lib/capacity'
import type { FormulaWords } from '@/lib/formula'
import { IconAlertTriangle, IconCircleCheck, IconPlus, IconTrash } from '@tabler/icons-vue'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FormulaLine from '@/components/calc/FormulaLine.vue'
import MathStep from '@/components/calc/MathStep.vue'
import Field from '@/components/shared/Field.vue'
import { Input } from '@/components/ui/input'
import { allowed } from '@/lib/balance'
import { actualProblemText, capacityMath, targetText } from '@/lib/capacity'
import { percent } from '@/lib/takt'

// Capacity in pieces and the balance measures for the stations above (SPEC S1, S2, Expectations), and an optional
// actual result's efficiencies. Every figure is the backend's (backend/app/capacity.py): output comes from the slowest
// station, never the average, and a station's output is the sum over its parallel operators of 60 ÷ each one's time. The page keeps the actual result's fields while it is open; the stations screen sends
// them with every balance request. Nothing is saved.
const props = defineProps<{ balance: Balance, problems: ActualProblem[] }>()
const form = defineModel<ActualForm>('actual', { required: true })
const { t, locale } = useI18n()
// Element ids of this panel's own, so two models on one page never share one.
const uid = useId()

const n = (text: string | null) => (text === null ? t('capacity.noLimit') : allowed(text, locale.value))
const capacity = computed(() => props.balance.capacity)
const line = computed(() => capacity.value.line)
const words = computed<FormulaWords>(() => ({ roundUp: t('calc.words.roundUp'), larger: t('calc.words.larger'), smaller: t('calc.words.smaller') }))
const math = computed(() => capacityMath(props.balance, t, words.value))
const refusal = computed(() => props.problems.map(problem => actualProblemText(problem, t, locale.value)))
const efficiency = computed(() => percent(props.balance.takt.efficiency, locale.value))

function addOff() {
  form.value = { ...form.value, off: [...form.value.off, ''] }
}

function removeOff(index: number) {
  form.value = { ...form.value, off: form.value.off.filter((_, i) => i !== index) }
}

function setOff(index: number, value: string | number) {
  form.value = { ...form.value, off: form.value.off.map((item, i) => (i === index ? value : item)) }
}
</script>

<template>
  <section :aria-labelledby="`${uid}-capacity-heading`" class="flex max-w-3xl flex-col gap-4" data-testid="capacity">
    <div>
      <h3 :id="`${uid}-capacity-heading`" class="mb-1 text-heading-3">{{ t('capacity.heading') }}</h3>
      <p class="text-subtle-foreground">{{ t('capacity.help') }}</p>
    </div>

    <p v-if="!line" data-testid="capacity-none">{{ t('capacity.none') }}</p>
    <template v-else>
      <div :class="line.short ? 'refused' : 'met'" :role="line.short ? 'alert' : 'status'" data-testid="capacity-target">
        <p class="flex items-center gap-2 font-semibold">
          <IconAlertTriangle v-if="line.short" class="ic" aria-hidden="true" />
          <IconCircleCheck v-else class="ic" aria-hidden="true" />{{ line.short ? t('capacity.shortHeading') : t('capacity.meetsHeading') }}
        </p>
        <p class="mt-1">{{ targetText(line, t, locale) }}</p>
      </div>

      <dl class="figures" data-testid="capacity-figures">
        <dt>{{ t('capacity.bottleneck') }}</dt>
        <dd data-testid="capacity-bottleneck">{{ t('capacity.bottleneckValue', { n: line.bottleneck, name: line.bottleneck_operators.map(name => name ?? t('capacity.noOperator')).join(', '), people: line.bottleneck_people, value: n(line.bottleneck_cycle_min) }) }}</dd>
        <dt>{{ t('capacity.output') }}</dt>
        <dd data-testid="capacity-output">{{ t('capacity.pair', { hour: n(line.per_hour), shift: n(line.per_shift), available: n(capacity.inputs.available_min) }) }}</dd>
        <dt>{{ t('capacity.forecast', { pct: efficiency }) }}</dt>
        <dd data-testid="capacity-forecast">{{ t('capacity.pair', { hour: n(line.forecast_per_hour), shift: n(line.forecast_per_shift), available: n(capacity.inputs.available_min) }) }}</dd>
        <dt>{{ t('capacity.theoretical') }}</dt>
        <dd data-testid="capacity-theoretical">{{ t('capacity.perHour', { value: n(line.theoretical_per_hour) }) }}</dd>
        <dt>{{ t('capacity.balanceEfficiency') }}</dt>
        <dd data-testid="capacity-balance">{{ n(line.balance_efficiency_pct) }}%</dd>
        <dt>{{ t('capacity.perOperator', { n: capacity.inputs.operators }) }}</dt>
        <dd data-testid="capacity-per-operator">{{ t('capacity.pair', { hour: n(line.per_operator_per_hour), shift: n(line.per_operator_per_shift), available: n(capacity.inputs.available_min) }) }}</dd>
      </dl>
    </template>

    <div class="overflow-x-auto">
      <table class="w-full text-left" data-testid="capacity-stations">
        <thead>
          <tr>
            <th scope="col">{{ t('capacity.stationCol') }}</th>
            <th scope="col" class="num">{{ t('capacity.peopleCol') }}</th>
            <th scope="col" class="num">{{ t('capacity.cycleCol') }}</th>
            <th scope="col" class="num">{{ t('capacity.hourCol') }}</th>
            <th scope="col" class="num">{{ t('capacity.forecastHourCol') }}</th>
            <th scope="col" class="num">{{ t('capacity.forecastShiftCol') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="station in capacity.stations" :key="station.number" :class="{ slowest: line && station.number === line.bottleneck }" data-testid="capacity-station">
            <td>{{ station.number }}</td>
            <td class="num">{{ station.people }}</td>
            <td class="num">{{ n(station.cycle_min) }}</td>
            <td class="num">{{ n(station.per_hour) }}</td>
            <td class="num">{{ n(station.forecast_per_hour) }}</td>
            <td class="num">{{ n(station.forecast_per_shift) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <form class="flex flex-col gap-3" data-testid="actual-form" @submit.prevent>
      <div>
        <h4 class="mb-1 font-semibold">{{ t('capacity.actual.heading') }}</h4>
        <p class="text-subtle-foreground">{{ t('capacity.actual.help') }}</p>
      </div>
      <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field v-slot="{ id }" :label="t('capacity.actual.field.pieces_made')">
          <Input :id="id" v-model="form.pieces" type="number" inputmode="decimal" step="any" />
        </Field>
        <Field v-slot="{ id }" :label="t('capacity.actual.field.minutes_worked')">
          <Input :id="id" v-model="form.worked" type="number" inputmode="decimal" step="any" />
        </Field>
      </div>
      <div>
        <p class="mb-1 font-semibold">{{ t('capacity.actual.field.off_standard_min') }}</p>
        <ul class="flex flex-col gap-2" data-testid="off-standard-list">
          <li v-for="(item, index) in form.off" :key="index" class="flex items-center gap-2" data-testid="off-standard-row">
            <Input :model-value="item" type="number" inputmode="decimal" step="any" :aria-label="t('capacity.actual.item', { n: index + 1 })" @update:model-value="setOff(index, $event)" />
            <button type="button" class="ibtn" :aria-label="t('capacity.actual.removeItem', { n: index + 1 })" @click="removeOff(index)">
              <IconTrash class="ic" aria-hidden="true" />
            </button>
          </li>
        </ul>
        <button type="button" class="obtn mt-2" data-testid="add-off-standard" @click="addOff">
          <IconPlus class="ic" aria-hidden="true" />{{ t('capacity.actual.addItem') }}
        </button>
      </div>

      <div v-if="refusal.length" role="alert" class="refused" data-testid="actual-refusal">
        <p class="font-semibold">{{ t('capacity.actual.refused') }}</p>
        <ul class="mt-1 list-disc pl-5">
          <li v-for="(text, index) in refusal" :key="index">{{ text }}</li>
        </ul>
      </div>

      <dl v-if="capacity.actual" class="figures" data-testid="actual-figures">
        <dt>{{ t('capacity.math.earned') }}</dt>
        <dd data-testid="actual-earned">{{ n(capacity.actual.earned_min) }} {{ t('takt.unit') }}</dd>
        <dt>{{ t('capacity.math.onStandard') }}</dt>
        <dd data-testid="actual-on-standard">{{ n(capacity.actual.on_standard_pct) }}%</dd>
        <dt>{{ t('capacity.math.global') }}</dt>
        <dd data-testid="actual-global">{{ n(capacity.actual.global_pct) }}%</dd>
        <template v-if="capacity.actual.scenario_pct !== null">
          <dt>{{ t('capacity.math.scenario') }}</dt>
          <dd data-testid="actual-scenario">{{ n(capacity.actual.scenario_pct) }}%</dd>
        </template>
      </dl>
    </form>

    <section :aria-labelledby="`${uid}-capacity-math-heading`" data-testid="capacity-math">
      <h4 :id="`${uid}-capacity-math-heading`" class="text-heading-3">{{ t('capacity.math.heading') }}</h4>
      <p class="text-subtle-foreground">{{ t('calc.mathLead') }}</p>
      <p class="mb-2 text-label font-normal text-subtle-foreground">{{ t('calc.mathRead') }}</p>
      <MathStep v-for="(item, index) in math" :key="index" :index="index + 1" :title="item.title" :result="item.result">
        <FormulaLine v-for="(f, k) in item.formulas" :key="k" :formula="f" />
      </MathStep>
      <p class="rules mt-3" data-testid="capacity-rules">{{ t('capacity.math.rules') }}</p>
    </section>
  </section>
</template>

<style scoped>
p, li, td, dd { overflow-wrap: anywhere; }
th, td { padding: 6px 8px 6px 0; border-bottom: 1px solid var(--border); vertical-align: middle; }
th { font-weight: 600; color: var(--muted-foreground); text-align: left; font-size: 13px; }
tr.slowest td { background: var(--warning-soft); }
.figures { display: grid; grid-template-columns: max-content 1fr; gap: 4px 12px; margin: 0; }
.figures dt { font-weight: 600; color: var(--muted-foreground); }
.figures dd { margin: 0; }
@container (max-width: 700px) { .figures { grid-template-columns: 1fr; gap: 0; } .figures dd { margin-bottom: 6px; } }
.refused { border: 1px solid var(--warning-line); background: var(--warning-soft); border-radius: 12px; padding: 10px 14px; }
.met { border: 1px solid var(--border); background: var(--card); border-radius: 12px; padding: 10px 14px; }
.rules { border-top: 1px solid var(--border); padding-top: 10px; }
</style>
