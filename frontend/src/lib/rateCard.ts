import type { InjectionKey, Ref } from 'vue'
import type { RateCard, Session } from '@/lib/api'
import { inject, provide, ref } from 'vue'
import { api, maySeeRates } from '@/lib/api'
import { loadSession, useSession } from '@/lib/session'

// The rate card one page shares (SPEC S7, D5): one editor (screens/RateCardEditor.vue) and every model's cost view
// (screens/CostPanel.vue) read the same session (lib/session.ts, the app's own) and card, so a save shows in every cost view at once, and the editor
// always saves from the newest card it was given. The engineer screens provide it (screens/SequenceList.vue); a cost
// view drawn on its own keeps one of its own.

export interface SharedRateCard {
  session: Ref<Session | null>
  /** The latest card the page has: none saved yet is null. A save or a reload sets it, and every cost view re-prices. */
  card: Ref<RateCard | null>
  /** Why the session or the card could not be read, for the screens to word; null when both were. */
  error: Ref<unknown>
  /** Reads the session when the app has not yet, and, for a session that may see rates, the latest card: once, however
   * many screens ask. */
  ready: () => Promise<void>
}

const KEY: InjectionKey<SharedRateCard> = Symbol('rate-card')

export function createRateCard(): SharedRateCard {
  const session = useSession()
  const card = ref<RateCard | null>(null)
  const error = ref<unknown>(null)
  let loading: Promise<void> | null = null
  function ready() {
    loading ??= (async () => {
      try {
        if (session.value === null)
          await loadSession()
        if (maySeeRates(session.value))
          card.value = (await api.rateCard()).card
      }
      catch (failure) {
        error.value = failure
      }
    })()
    return loading
  }
  return { session, card, error, ready }
}

/** The page's shared rate card, for the screens under it. */
export function provideRateCard(): SharedRateCard {
  const shared = createRateCard()
  provide(KEY, shared)
  return shared
}

/** The page's shared rate card, or one of this screen's own when no page shares one. */
export function useRateCard(): SharedRateCard {
  return inject(KEY, null) ?? createRateCard()
}
