<script setup lang="ts">
import { IconArrowLeft } from '@tabler/icons-vue'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { GUIDE } from '@/lib/guide'

// The in-app User Guide (CLAUDE.md › User Guide): one short section per feature built so far, in the interface
// language, each with its formulas, worked examples and their sources. Static help: no backend, nothing kept.
// The page moves to the guide's heading when it opens, so a keyboard or screen-reader user starts there.
defineEmits<{ close: [] }>()
const { t } = useI18n()
const heading = ref<HTMLElement | null>(null)

onMounted(() => {
  window.scrollTo?.(0, 0)
  heading.value?.focus()
})
</script>

<template>
  <article class="shell-wrap flex flex-col gap-8 py-8" aria-labelledby="guide-heading" data-testid="user-guide">
    <header class="max-w-3xl">
      <button type="button" class="obtn mb-4" data-testid="guide-back" @click="$emit('close')">
        <IconArrowLeft class="ic" aria-hidden="true" />{{ t('guide.back') }}
      </button>
      <h2 id="guide-heading" ref="heading" tabindex="-1" class="mb-1 text-heading-3">{{ t('guide.heading') }}</h2>
      <p class="text-subtle-foreground">{{ t('guide.lead') }}</p>
    </header>

    <section
      v-for="section in GUIDE"
      :key="section.key"
      :aria-labelledby="`guide-${section.key}`"
      class="max-w-3xl"
      data-testid="guide-section"
    >
      <h3 :id="`guide-${section.key}`" class="mb-2 text-heading-3">{{ t(`guide.sections.${section.key}.title`) }}</h3>
      <p v-for="part in section.body" :key="part" class="mb-2">{{ t(`guide.sections.${section.key}.body.${part}`) }}</p>

      <template v-if="section.formulas.length">
        <h4 class="mt-3 font-semibold">{{ t('guide.formulas') }}</h4>
        <ul class="formulas" data-testid="guide-formulas">
          <li v-for="name in section.formulas" :key="name">{{ t(`guide.sections.${section.key}.formulas.${name}`) }}</li>
        </ul>
      </template>

      <div v-for="(name, index) in section.examples" :key="name" class="example" data-testid="guide-example">
        <h4 class="font-semibold">{{ t('guide.example', { n: index + 1 }) }}</h4>
        <dl>
          <dt>{{ t('guide.given') }}</dt>
          <dd data-testid="example-given">{{ t(`guide.sections.${section.key}.examples.${name}.given`) }}</dd>
          <dt>{{ t('guide.result') }}</dt>
          <dd data-testid="example-result">{{ t(`guide.sections.${section.key}.examples.${name}.result`) }}</dd>
          <dt>{{ t('guide.source') }}</dt>
          <dd class="text-subtle-foreground" data-testid="example-source">{{ t(`guide.sections.${section.key}.examples.${name}.source`) }}</dd>
        </dl>
      </div>
    </section>
  </article>
</template>

<style scoped>
p, li, dd { overflow-wrap: anywhere; }
.formulas { margin: 4px 0 8px; padding: 0; list-style: none; }
.formulas li { padding: 6px 0; border-top: 1px dashed var(--border); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 14px; }
.example { margin-top: 12px; padding: 10px 14px; border: 1px solid var(--border); border-radius: 12px; background: var(--card); }
.example dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 12px; margin: 4px 0 0; }
.example dt { font-weight: 600; color: var(--muted-foreground); }
.example dd { margin: 0; }
@container (max-width: 700px) { .example dl { grid-template-columns: 1fr; gap: 0; } .example dd { margin-bottom: 6px; } }
</style>
