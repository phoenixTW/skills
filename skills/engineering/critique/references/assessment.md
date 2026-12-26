# Finding assessment

For each claim, compare the reviewed revision with current code. Trace the trigger through callers and guards. Check the spec, repository rules and tests. Try to reproduce the impact and seek a counterexample. Judge the claim separately from the suggested fix.

- **Valid** requires a reachable failure or documented requirement violation.
- **Invalid** requires concrete counterevidence. A failed reproduction alone is inconclusive.
- **Already fixed** requires the correcting change and verification at head.
- **Open** records missing evidence, conflicting requirements or a preference needing a decision.

Use repository priorities or default to P0 for immediate severe harm and P1 for serious, reachable failures. For any reported or assessed **P0/P1**, have an independent reviewer subagent challenge the verdict using a reproduction or explicit path proof. Record impact, agreement and any priority change. Keep disagreements open and block push while any such finding remains uncertain.
