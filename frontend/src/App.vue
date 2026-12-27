<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppShell from '@/components/shared/AppShell.vue'
import SequenceList from '@/screens/SequenceList.vue'

const { t } = useI18n()
</script>

<template>
  <AppShell :subtitle="t('app.subtitle')">
    <SequenceList />
    <template #footer>
      {{ t('app.footer') }}
    </template>
  </AppShell>
</template>
