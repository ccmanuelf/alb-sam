<script setup lang="ts">
import { useI18n } from 'vue-i18n'

// The public demo's lines, at the top of every screen while the backend says it runs as the demo (SPEC D1), as the
// owner's calculators show them: nothing is kept, and where what a visitor loads or types goes. When the demo answered
// with a fresh copy in place of the visitor's discarded one (backend/app/demo.py), a third line says so; and when the
// demo is full, with no room for the visitor's copy, a line says that, even before the session could be read.
defineProps<{ demo: boolean, fresh: boolean, full: boolean }>()

const { t } = useI18n()
</script>

<template>
  <div v-if="demo || full" role="note" class="shell-wrap pt-3 text-body-compact">
    <template v-if="demo">
      <p data-testid="demo-line">
        {{ t('demo.line') }}
      </p>
      <p data-testid="demo-sent">
        {{ t('demo.sent') }}
      </p>
    </template>
    <p v-if="full" role="status" class="font-semibold" data-testid="demo-full">
      {{ t('demo.full') }}
    </p>
    <p v-if="fresh" role="status" class="font-semibold" data-testid="demo-fresh">
      {{ t('demo.fresh') }}
    </p>
  </div>
</template>
