<script setup lang="ts">
import type { CoreGroup } from '@/lib/coreApps'
import { IconApps, IconExternalLink } from '@tabler/icons-vue'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import StatusChip from '@/components/shared/StatusChip.vue'
import { CORE_APPS, CORE_GROUPS } from '@/lib/coreApps'

// "Works with": the other core apps and the calculators beside ALB-SAM (lib/coreApps.ts), each with what it adds, the
// file to bring or take, and where to get it: a link to a released app's repository, "Planned" for one not released.
// A hint only: it blocks nothing, and ALB-SAM's own samples keep it usable alone. Where it stands it shows the groups
// that place needs (the front door all of them, with the chain in one line). Only the whole list is a landmark, named by
// its heading: a screen can hold more than one partial placement, and landmarks with the same name would not tell a
// screen reader apart, so a partial one is a plain block.
const props = withDefaults(defineProps<{ groups?: CoreGroup[] }>(), { groups: () => CORE_GROUPS })
const { t } = useI18n()
const uid = useId()

const shown = computed(() => CORE_GROUPS.filter(group => props.groups.includes(group)).map(group => ({
  group,
  apps: CORE_APPS.filter(app => app.group === group),
})))
const whole = computed(() => CORE_GROUPS.every(group => props.groups.includes(group)))
</script>

<template>
  <component :is="whole ? 'aside' : 'div'" :aria-labelledby="whole ? `${uid}-works` : undefined" class="works relative max-w-3xl" data-testid="works-with">
    <p :id="`${uid}-works`" class="flex items-center gap-2 font-semibold">
      <IconApps class="ic" aria-hidden="true" />{{ t('works.heading') }}
    </p>
    <p v-if="whole" class="mt-1 text-subtle-foreground" data-testid="works-lead">{{ t('works.lead') }}</p>
    <div v-for="part in shown" :key="part.group" class="mt-2" :data-group="part.group">
      <p v-if="shown.length > 1" class="text-label font-semibold text-muted-foreground">{{ t(`works.group.${part.group}`) }}</p>
      <ul class="flex flex-col gap-1">
        <li v-for="app in part.apps" :key="app.key" :data-app="app.key">
          <b>{{ t(`works.app.${app.key}.name`) }}</b>: {{ t(`works.app.${app.key}.adds`) }} {{ t(`works.app.${app.key}.file`) }}
          <a
            v-if="app.url"
            class="lnk"
            :href="app.url"
            target="_blank"
            rel="noopener noreferrer"
            :aria-label="t('works.getNamed', { name: t(`works.app.${app.key}.name`) })"
          >{{ t('works.get', { name: t(`works.app.${app.key}.name`) }) }}<IconExternalLink class="ext" aria-hidden="true" /></a>
          <StatusChip v-else tone="neutral" :label="t('works.planned')" data-testid="works-planned" />
        </li>
      </ul>
    </div>
    <p class="mt-2 text-label font-normal text-subtle-foreground" data-testid="works-precedence">{{ t('works.precedence') }}</p>
  </component>
</template>

<style scoped>
.works { border: 1px solid var(--border); background: var(--card); border-radius: 12px; padding: 10px 14px; }
p, li { overflow-wrap: anywhere; }
.lnk { color: var(--primary); text-decoration: underline; text-underline-offset: 2px; white-space: nowrap; }
.lnk .ext { display: inline; width: 14px; height: 14px; margin-left: 2px; vertical-align: -2px; }
</style>
