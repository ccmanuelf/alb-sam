# Calculator hand-off files

The two hand-off files here are the calculators' own example files, each copied byte for byte from its public repository
at the commit named, where the calculator's guide worked example made it (each calculator's README):

- `cutting-room-handoff.json`: `examples/handoff.json` of https://github.com/ccmanuelf/cutting-room-calculator at commit
  `90d8739` (format version 2, conventions version 1.4).
- `panel-harness-handoff.json`: `examples/example-handoff.json` of https://github.com/ccmanuelf/panel-harness-calculator
  at commit `4b40366` (format version 2, conventions version 1.4).

Their orders are made-up examples. `backend/tests/test_handoff.py`, `backend/tests/test_guide.py` and
`frontend/tests/e2e/calculators.spec.ts` read them. To take a newer export, replace a file with the calculator's own
output and update its commit above.
