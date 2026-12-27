<script setup lang="ts">
import { IconBook2, IconDoorEnter } from '@tabler/icons-vue'
import { nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppShell from '@/components/shared/AppShell.vue'
import FrontDoor from '@/screens/FrontDoor.vue'
import SequenceList from '@/screens/SequenceList.vue'
import UserGuide from '@/screens/UserGuide.vue'

const { t } = useI18n()

// No router: the front door (SPEC S1), the app's first screen, and the engineer screens one tap away, the loaded
// sequences with their scenario, stations, people and capacity. The address's "#sequences" opens the engineer screens,
// so a reload or the browser's back button keeps the screen. Each screen starts fresh when it is opened.
const ENGINEER = '#sequences'
const engineer = ref(window.location.hash === ENGINEER)
function toEngineer(on: boolean) {
  engineer.value = on
  if ((window.location.hash === ENGINEER) !== on)
    window.location.hash = on ? ENGINEER : ''
}
window.addEventListener('hashchange', () => toEngineer(window.location.hash === ENGINEER))

// The Guide button opens the User Guide in place of the screen, and again closes it. The screen stays mounted while
// the guide is open, so a loaded sequence and its scenario are still there on the way back.
const guideOpen = ref(false)
const guideButton = ref<HTMLButtonElement | null>(null)

async function closeGuide() {
  guideOpen.value = false
  await nextTick()
  guideButton.value?.focus()
}

function toggleGuide() {
  if (guideOpen.value)
    closeGuide()
  else
    guideOpen.value = true
}
</script>

<template>
  <AppShell :subtitle="t('app.subtitle')">
    <template #controls>
      <button ref="guideButton" type="button" class="tbtn" :aria-pressed="guideOpen" data-testid="guide-open" @click="toggleGuide">
        <IconBook2 class="ic @max-[700px]:hidden" aria-hidden="true" />{{ t('guide.open') }}
      </button>
    </template>
    <div v-show="!guideOpen">
      <FrontDoor v-if="!engineer" @engineer="toEngineer(true)" />
      <template v-else>
        <div class="shell-wrap pt-8">
          <button type="button" class="obtn" data-testid="to-front-door" @click="toEngineer(false)">
            <IconDoorEnter class="ic" aria-hidden="true" />{{ t('frontDoor.back') }}
          </button>
        </div>
        <SequenceList />
      </template>
    </div>
    <UserGuide v-if="guideOpen" @close="closeGuide" />
    <template #footer>
      {{ t('app.footer') }}
    </template>
  </AppShell>
</template>
