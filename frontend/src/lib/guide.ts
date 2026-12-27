import en from '@/locales/en.json'

// The User Guide's layout, read from the English guide text: its sections in order, and in each one the keys of its
// paragraphs, formulas and worked examples. The texts themselves come from the language files, and a unit test
// holds the Spanish guide to the same keys, so both languages show the same sections. The guide is static help: it
// calls no backend (CLAUDE.md › User Guide). Its worked examples are run through the app's own code by
// backend/tests/test_guide.py, so the guide can't drift from what the app works out.

export interface GuideSection {
  key: string
  body: string[]
  formulas: string[]
  examples: string[]
}

type Section = { body: object, formulas?: object, examples: object }

export const GUIDE: GuideSection[] = Object.entries(en.guide.sections as Record<string, Section>).map(([key, section]) => ({
  key,
  body: Object.keys(section.body),
  formulas: Object.keys(section.formulas ?? {}),
  examples: Object.keys(section.examples),
}))
