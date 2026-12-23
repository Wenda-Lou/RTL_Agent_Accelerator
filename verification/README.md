# Verification

This area is reserved for accelerator verification once a design is approved.
It contains directed tests, randomized testing, scoreboards, and the cocotb
runner. Independent evaluation tests live separately in
[`holdout/`](../holdout/README.md).

## Current status

No accelerator RTL or accelerator verification exists in Phase 0. The only
files here are infrastructure checks:

- `infrastructure/test_repository.py` checks repository and Phase 0 hygiene.
  It is run with `pytest` and says nothing about hardware correctness.
- `smoke/` contains trivial probes used by `scripts/run_smoke.py` to check
  that installed EDA tools run. They are not accelerator tests.

See [ROADMAP.md](../docs/ROADMAP.md) for the Phase 2 and Phase 3 verification
deliverables.
