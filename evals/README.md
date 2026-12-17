# Eval Harness

Eval-driven development: measure, compare, and improve agent behavior.

Each eval is a task + reference solution + grader. The harness runs each trial
in an isolated environment with full tracing and compares against baselines.

```bash
make eval                    # run the full suite
make eval-compare REF=v0.3   # compare against a previous version
```

Will be populated in Phase 9.
