// The other core apps, and the calculators, that work with ALB-SAM (SPEC, the owner's rule of 2027-01-01: each core app
// suggests the others, with their dependence and precedence). The chain: the Sequence builder's released sequence file
// comes in; the balance file goes out to the planned Layout builder, VSM builder and Line simulator; the cutting-room and
// panel harness calculators' hand-off files come in, optionally. A released app links to its public repository; a planned
// one has no link until it is released. Nothing here is needed to use ALB-SAM: its own samples keep it usable alone.

export type CoreGroup = 'before' | 'after' | 'optional'

export interface CoreApp {
  key: 'sequenceBuilder' | 'layoutBuilder' | 'vsmBuilder' | 'lineSimulator' | 'cuttingRoom' | 'panelHarness'
  group: CoreGroup
  url: string | null
}

export const CORE_GROUPS: CoreGroup[] = ['before', 'after', 'optional']

export const CORE_APPS: CoreApp[] = [
  { key: 'sequenceBuilder', group: 'before', url: 'https://github.com/ccmanuelf/sequence-builder' },
  { key: 'vsmBuilder', group: 'after', url: null },
  { key: 'layoutBuilder', group: 'after', url: null },
  { key: 'lineSimulator', group: 'after', url: null },
  { key: 'cuttingRoom', group: 'optional', url: 'https://github.com/ccmanuelf/cutting-room-calculator' },
  { key: 'panelHarness', group: 'optional', url: 'https://github.com/ccmanuelf/panel-harness-calculator' },
]
