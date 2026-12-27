<script setup lang="ts">
import { IconBook2 } from '@tabler/icons-vue'
import { nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppShell from '@/components/shared/AppShell.vue'
import UserGuide from '@/screens/UserGuide.vue'
import SequenceList from '@/screens/SequenceList.vue'

const { t } = useI18n()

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
    <SequenceList v-show="!guideOpen" />
    <UserGuide v-if="guideOpen" @close="closeGuide" />
    <template #footer>
      {{ t('app.footer') }}
    </template>
  </AppShell>
</template>
