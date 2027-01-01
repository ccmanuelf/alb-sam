# SPEC — ALB-SAM

**Status:** approved (2026-12-26, the owner's recorded approval: 【M】 *"Approve both"*, for this SPEC and the Sequence
builder's)

Provenance: 【M】 the owner said it, with the date · 【C】 an agent's inference, removable while a draft. The marks stay
when the SPEC is published.

## Problem

A supervisor asks whether today's order can be made with today's people, and the answer comes from a balance sheet
that averages away the overloaded station or hides planned losses under takt. ALB-SAM takes a saved sequence and
proposes a balance, people, machines and plain capacity against a goal, with the gap shown, not hidden.

## Who it is for (enterprise | didactic)

Line leaders and supervisors who ask the floor question and adjust the balance, production planners-schedulers who
build scenarios and set efficiency, available time, skill levels and rates, and operations managers who read
capacity, all without an engineer; an industrial engineer is an optional role a shop turns on where it still has one
(【M】 Dec 26: the tools exist "because of the lack or shortage of engineers") (【M】 first users are supervisors and
line leaders, Dec 23).

## Scenarios

### S1 — The floor question
Given a released sequence, when the line leader asks "Can my line make N pieces today with these people?", then the
answer is yes or no, the gap, the people needed and the stacked chart (【M】 Dec 26).

### S2 — Takt and target line
Given available time, breaks, planned downtime and demand, when the scenario is set, then takt is pure available
time ÷ demand, a labelled target cycle line sits at takt × planned efficiency (85% by default, editable, labelled
"line losses beyond PFD"; the personal-and-fatigue and machine-delay allowances are already inside each step's SAM,
applied once as ×(1 + allowance), never as ÷0.85, and the math view shows the two steps apart so no loss is counted
twice, 【M】 Dec 26), and the band between them is shaded and labelled as planned losses, not spare time; people are
sized to the target line (【M】 Dec 25).

### S3 — Proposed balance, then hand edits
Given the sequence's predecessors, when the planner or supervisor asks for a balance, then stations are proposed by
the ranked positional weight method (【M】 Dec 26), which respects predecessors, and they can move steps by hand on the
live chart; a move that breaks a predecessor is refused, and a move that puts a station past the target line is
flagged in plain words (【M】 Dec 25).

### S4 — A mix of models
Given two models, when both are planned, then each model is balanced on its own and one model's overload is shown,
never averaged away (【M】 Dec 25).

### S5 — Small lots and bundles
Given a bundle size (12 pieces by default, editable, 【M】 Dec 26), when the balance runs, then bundle handling (a
timed step per bundle) is spread over the pieces in a bundle, so smaller lots cost more per piece, and imbalance shows
as waiting (【M】 Dec 25).

### S6 — Machines and crews
Given unattended run time and crew size per step, when capacity is worked out, then machine counts come from run time
and people from crew size (【M】 Dec 9).

### S7 — Quote cost
Given a known volume and the balance, when a PowerUser opens the cost view, then cost per piece comes from
post-balance minutes and the rate card, a cost per hour for each skill level (【M】 Dec 26); the public demo uses
placeholder rates (【C】); other roles never see rates (【M】 Dec 26).

### S8 — Calculator limits
Given a cutting-room hand-off (order hours) or a harness crew capacity, when it is loaded, then it caps the plan
beside the balance (【M】 Dec 25).
Dec 31, 2026: the cutting-room and panel-harness calculators send their own capacity answer in the hand-off file and
ALB-SAM only compares it with its own plan and flags a plan above it (【M】 *"Yes, that is fine."*); the calculators are
optional (【M】 *"the calculators are add-ons hence optional. If I user only wants to use the ALB-SAM app but it is not
interested on the add-ons, then the user should be able to use the app on its own."*); ALB-SAM's own math takes
precedence (【M】 *"once the data from the calculators is imported or pulled into the CORE apps, then the CORE apps take
priority and precedence. ... That doesn't make the calculator as incorrect or defective, and must be clear on that."*).

### S9 — Errors
A sequence file that fails the format v1 reader is refused row by row with messages that name the step; a scenario
with zero available time or zero demand is refused before any division.

## Expectations

- ALB-SAM never edits a sequence; it reads a saved version (【M】 Dec 25).
- Allowed minutes are recomputed from the file's basic minutes and settings, with the same code the Sequence builder
  uses (【M】 exact copies only, Dec 10).
- Capacity is plain and deterministic, in output units with hours as working detail; variation (absences,
  breakdowns, queues) belongs to the Line simulator (【M】 Dec 16 and Dec 25).
- Output comes from the slowest station, never the average.
- Skill levels per operator are a built-in, editable list (【M】 Dec 26): a performance rate per operator, 100% by
  default, plus an optional grade per operator per step for plants that keep a skill matrix, starting at A 100%,
  B 60% and C 40% of the hourly target, all editable (【M】 Dec 26; ILO Factory Improvement Toolset, "Setting new
  lines: Sewing room operations", 2019, p. 17, Table 2,
  https://asiagarmenthub.net/resources/2021/sl4-setting-new-lines-sewing-room-operations-pdfen.pdf, retrieved
  2026-12-10).
- The math view brackets every group and splits long formulas into named steps (【M】).
- No step needs an engineer. Each step has a default owner among line leader, supervisor, planner-scheduler and
  operations manager; "engineer" is an optional role, off by default. Where a step needs trained judgment, the app
  carries it as a safe default, a plain guide or a guard (【M】 Dec 26).
- Jan 1, 2027: each core app suggests the others (【M】 *"it would be recommended that each CORE app suggests the user
  to pull or use the other CORE apps and understand their dependence and precedence. So the user can build their
  entire toolset."*).

## Goals

A supervisor gets a trustworthy yes or no with the gap in a few taps; a planner gets a defendable balance whose planned
losses are visible; a quote rests on post-balance minutes at a known volume.

## Approaches considered

1. **Standard method proposes, the planner or supervisor adjusts on a live chart (chosen, 【M】 Dec 25).** Right when
   the person who runs or plans the line must own the final balance.
2. **Fully automatic optimal balance.** Right when lines are large and stable and nobody edits by hand; it hides why a
   step sits where it does.
3. **Hand balance only.** Right for very small lines; slow and inconsistent between people.

## Acceptance criteria

| ID | Criterion (observable) | Verified by |
|---|---|---|
| AC1 | A sequence file that fails the v1 reader is refused with messages naming each step; a valid one loads | Contract tests, shared example files |
| AC2 | Takt and the target cycle line match their known answers; the band between them is labelled planned losses | Known answers, chart test |
| AC3 | The proposed balance never breaks a predecessor, and a hand move that would is refused | Tests through the API and the live chart |
| AC4 | Capacity comes from the slowest station, in output units | Known answers |
| AC5 | Each model is balanced on its own; an overloaded model is flagged | Test with two models |
| AC6 | Bundle handling is divided by pieces per bundle | Known answer |
| AC7 | Rates and costs show only to PowerUser and Admin, in solo and team mode | Role tests |
| AC8 | The floor question answers yes or no, the gap and people needed, in EN and ES | Playwright floor path |
| AC9 | Allowed minutes shown here equal the Sequence builder's for the same file | Shared known answer in both repos |
| AC10 | Every scenario completes with the engineer role switched off, by the default owner named in its step; a hand move past the target line is flagged | Playwright floor paths run with no engineer role |

## Known-answer checks

Each known answer carries a public source or the owner's dated decision; a sample:

| Input | Expected | Tolerance | Source |
|---|---|---|---|
| Shift 480 min, break 40 min, demand 85 | Available 440 min; takt 5.18 min | ±0.01 min | Takt = available time ÷ demand, regular breaks left out: Roser, "How to determine Takt Times", AllAboutLean, https://www.allaboutlean.com/takt-times/ (retrieved 2026-12-10) |
| 480 min, demand 240 | Takt 2.00 min | exact | Lean Enterprise Institute, Lean Lexicon, "Takt Time", https://www.lean.org/lexicon-terms/takt-time/ (retrieved 2026-12-10) |
| Takt 60 s, planned efficiency 80% | Target cycle 48 s | exact | Target cycle = takt × efficiency: Roser, "Line Balancing Part 3 – OEE Caveats", AllAboutLean, https://www.allaboutlean.com/line-balancing-3/ (retrieved 2026-12-10) |
| Basic t-shirt sample: 12 operators, 480 min, SAM 6.840 with PFD inside, efficiency 85% | Line target 715.8 pieces (842.1 at 100%) | ±0.1 | SAM: Rahman, Baten, Hoque and Mahmud (2023), International Journal of Industrial Management 17(3), https://journal.ump.edu.my/ijim/article/download/8955/2955 (retrieved 2026-12-26); target = operators × working hours × 60 × efficiency ÷ SMV: Islam et al. (2019), European Scientific Journal 15(33), pp. 149-150, https://core.ac.uk/download/493002794.pdf (retrieved 2026-12-10); 85% kept apart from PFD (【M】 Dec 26) |
| Bundle step 1.380 allowed min, 12 pieces | 0.115 min per piece | exact | The owner's bundle decision (【M】 Dec 25) |
| Demand 0 | no rule applies: refused before division | exact | This SPEC, S9 |

## Where data goes

Nothing leaves the machine, as far as the design shows: no hosted service, AI call or telemetry is planned.

## Out of scope

Editing sequences or step times (Sequence builder); variation, queues and forecasting (Line simulator); layout
drawings (Layout builder); the live link between apps.

## Stack and deployment

Delivery rung: 2 for the demo, 1 for a local install.
Licence: MIT (【M】 Dec 26).
Interface language: English and Spanish.
Platforms: macOS and Windows desktop browsers.
Public demo: free, like the owner's calculators, with the two t-shirt sample sequences, nothing kept, and exports
working (【M】 Dec 26).
Web interface: follows the visual standard, from the web starter and the approved calculator look.
Stack: Vue 3 + Vite, shadcn-vue, AG Grid Community, ECharts, FastAPI, SQLite. Ports 8721 and 5721.

## Open questions

- [x] D1 — Public demo: free, like the calculators, with the two t-shirt sample sequences, nothing kept, exports
  working (【M】 Dec 26)
- [x] D2 — Station method: ranked positional weight (【M】 Dec 26)
- [x] D3 — Planned efficiency: 85% by default, editable, labelled "line losses beyond PFD" (balance losses, learning,
  small stoppages); the PFD allowances live inside SAM, applied once as ×(1 + allowance), never ÷0.85; the math view
  shows both steps apart (【M】 Dec 26)
- [x] D4 — Starting bundle size: 12 pieces, editable (【M】 Dec 26)
- [x] D5 — Rate card unit: cost per hour for each skill level, seen and edited only by PowerUser and Admin; the public
  demo uses placeholder rates (【M】 Dec 26; placeholders 【C】)
- [x] D6 — Skill levels: a performance rate per operator, 100% by default, plus an optional grade per operator per
  step, starting at A 100%, B 60% and C 40% of the hourly target, all editable (【M】 Dec 26; ILO, source above)

## Approval

Approved on 2026-12-26 by the owner's recorded approval. Changes after approval: —
