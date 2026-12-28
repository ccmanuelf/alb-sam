import type { MayAction, Role, Session } from '@/lib/api'
import { MAY_ACTIONS } from '@/lib/api'

// Sessions as GET /api/session answers them (backend/app/main.py, session_answer), made up for the page's tests; what
// each role may do comes from the backend's permission table (backend/app/access.py), copied here per role. As in the
// Sequence builder's frontend/tests/unit/sessionFixture.ts (main 621b14c), with ALB-SAM's actions.
const MAY: Record<Role, MayAction[]> = {
  reader: [],
  creator: ['load_sequences', 'load_samples', 'set_scenario', 'edit_balance'],
  poweruser: ['load_sequences', 'load_samples', 'set_scenario', 'edit_balance', 'see_rates', 'edit_rates'],
  admin: [...MAY_ACTIONS],
}

export function sessionAs(role: Role, mode: Session['mode'] = 'team', name: string | null = role, demo = false): Session {
  return {
    mode,
    signed_in: true,
    role,
    name: mode === 'solo' ? null : name,
    demo,
    may: Object.fromEntries(MAY_ACTIONS.map(action => [action, MAY[role].includes(action)])) as Session['may'],
  }
}

export const SOLO = sessionAs('admin', 'solo')

export const SIGNED_OUT: Session = {
  mode: 'team',
  signed_in: false,
  role: null,
  name: null,
  demo: false,
  may: Object.fromEntries(MAY_ACTIONS.map(action => [action, false])) as Session['may'],
}
