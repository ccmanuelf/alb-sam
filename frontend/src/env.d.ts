// Vite's own declarations: CSS and asset imports, import.meta.env.
/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "1" in the browser tests' build only (playwright.config.ts): the chart exposes where it draws, for clicks. */
  readonly VITE_TEST_HOOKS?: string
}
