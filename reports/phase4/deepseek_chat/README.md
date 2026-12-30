# Phase 4 DeepSeek live benchmark — curated evidence

**Status:** local curated snapshot for independent review; no commit. Run ID `phase4-deepseek-chat`.

- **Backend:** DeepSeek API (OpenAI-compatible completion adapter)
- **Model requested:** `deepseek-chat`
- **Model snapshot returned by every live response:** `deepseek-flash` (29/29 live attempts)
- **Acceptance level:** `full` (fast simulation + targeted formal + full Phase 2 acceptance for surviving candidates)
- **Arms:** baseline (zero-edit), one-shot (K=1), feedback iterative (K=3)
- **Tasks:** public M01–M10 eligible plus E01 equivalent no-bug control, excluded from repair denominator
- **Wall time:** 1404.285 s (~23m24s)
- **Live API calls:** 29; **tokens:** 26693 input / 21528 output
- **Estimated cost:** $0.0338415; budget cap $2.00

| Arm | API calls | Repaired / eligible | Rate | E01 control | Output tokens | Generation wall s | Estimated cost USD |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| baseline | 0 | 0 / 10 | 0.0% | unchanged_and_passed | — | — | $0 |
| one_shot | 11 | 6 / 10 | 60.0% | not_passed (patch_apply_failed) | 5558 | 15.031 | 0.0096450 |
| iterative | 18 | 9 / 10 | 90.0% | perturbed_and_passed | 15970 | 31.431 | 0.0241965 |

**Estimated cost is not an invoice.** `benchmark_summary.json` records the default planning rates of $0.30 per million input tokens and $1.20 per million output tokens, multiplied by API-reported usage. Provider billing is authoritative. Generation-wall totals cover model generations only; the 1,404.285 s run wall includes isolated compile, simulation, formal and full-acceptance verification.

**Holdout has not been evaluated.** No H01–H04 answers or results exist in this artifact. E01 is excluded from all repair-success numerators/denominators; its one-shot run did not pass, and its iterative run perturbed RTL and passed all public gates—not a clean no-change control result.

`benchmark_summary.json` is a byte-identical copy of the local generated run summary after privacy scanning: no credential value, authorization data, or absolute private host path was found. The summary contains relative/redacted paths only. `SHA256SUMS.txt` covers every file here except itself. See `docs/PHASE4_REPAIR_REPORT.md` for the report and limitations.
