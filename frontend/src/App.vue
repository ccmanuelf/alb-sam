<script setup lang="ts">
import { IconBook2, IconDoorEnter, IconLogout } from '@tabler/icons-vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppShell from '@/components/shared/AppShell.vue'
import { api, SIGNED_OUT } from '@/lib/api'
import { loadSession, setSession, useSession } from '@/lib/session'
import FrontDoor from '@/screens/FrontDoor.vue'
import SequenceList from '@/screens/SequenceList.vue'
import SignIn from '@/screens/SignIn.vue'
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

// Who is using the app (lib/session.ts), read once here and shared by every screen, as in the Sequence builder's
// App.vue. In solo mode, the default, it runs on its user's own machine with no sign-in, and that one user is Admin.
// In team mode everyone signs in first: until then only the sign-in screen and the guide show. A call the backend
// refuses for want of a sign-in (a session that expired, say) reads the session again, so the sign-in screen comes
// back.
const session = useSession()
const read = ref(false)
const signInNeeded = computed(() => session.value?.mode === 'team' && !session.value.signed_in)
// Signed out, by hand or because a session ended: the next account to sign in starts at the front door.
watch(signInNeeded, (needed) => {
  if (needed)
    toEngineer(false)
})
async function readSession() {
  try {
    await loadSession()
  }
  catch {
    // The app bar's API status already says the backend can't be reached.
  }
  finally {
    read.value = true
  }
}
const reread = () => void readSession()
onMounted(() => {
  window.addEventListener(SIGNED_OUT, reread)
  void readSession()
})
onBeforeUnmount(() => window.removeEventListener(SIGNED_OUT, reread))

async function signOut() {
  try {
    setSession(await api.signOut())
  }
  catch {
    await readSession()
  }
}
</script>

<template>
  <AppShell :subtitle="t('app.subtitle')">
    <template #controls>
      <!-- On a phone the session words take their own line, so the buttons beside them keep one row. -->
      <span v-if="session" class="min-w-0 text-label @max-[700px]:basis-full" data-testid="session">
        {{ t(`session.mode.${session.mode}`) }}<template v-if="session.name"> · {{ session.name }}</template><template v-if="session.role"> · {{ t(`session.role.${session.role}`) }}</template>
      </span>
      <button v-if="session?.mode === 'team' && session.signed_in" type="button" class="tbtn" data-testid="sign-out" @click="signOut">
        <IconLogout class="ic @max-[700px]:hidden" aria-hidden="true" />{{ t('session.signOut') }}
      </button>
      <button ref="guideButton" type="button" class="tbtn" :aria-pressed="guideOpen" data-testid="guide-open" @click="toggleGuide">
        <IconBook2 class="ic @max-[700px]:hidden" aria-hidden="true" />{{ t('guide.open') }}
      </button>
    </template>
    <div v-if="read" v-show="!guideOpen">
      <SignIn v-if="signInNeeded" />
      <FrontDoor v-else-if="!engineer" @engineer="toEngineer(true)" />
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
