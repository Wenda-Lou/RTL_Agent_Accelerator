# Mutation benchmarks

Reserved for controlled RTL mutations and their measured verification
outcomes.

**Current state:** Phase 1 accelerator RTL exists and passes directed
bring-up, but no mutation benchmark has been defined or run yet. This
directory contains only this README.

Phase 3 targets at least six meaningful mutations. Each will identify the
original and mutated behavior, the changed source location, expected effect,
and whether verification detects it. A mutation that does not change behavior
or cannot be applied must not be counted as detected; exclusions need a
reason. The manifest and mutation details must stay out of the repair agent's
prompt and editable artifacts.

The old proposal's target of 20 mutants is archived history, not a Phase 0
result or a current requirement.
