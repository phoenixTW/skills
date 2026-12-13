---
name: correct
description: Prevent recurring coding mistakes by changing the repository and verifying the fix against past examples.
disable-model-invocation: true
---

# Correct

1. **Find the repeat.** Start with the user's correction or examples. Use available commits, review notes, repo instructions, or workarounds to find two distinct occurrences with the same cause. With less evidence, address the immediate issue as requested and explain what evidence would justify a broader change.
2. **Change what allows it.** Start with the most frequent or costly pattern. Apply the first practical option within the requested scope:
   - Change the design so the supported path is the easiest one to use, such as exposing a single public entry point or deriving duplicated data from one source.
   - Use types to make invalid states unrepresentable.
   - Reuse or extend a lint or CI check before adding one. Make its error point to the supported alternative. When cleanup is out of scope, block new violations.
   - Add a regression test that exercises observable behavior.
   - Record a short instruction in the repo's shared guidance for decisions that need human judgment.
3. **Verify and report.** Replay a past mistake in an isolated fixture or scratch copy. Confirm that it fails for the intended reason and that a similar valid case still passes. If you use a faithful substitute, say what differs. Run the relevant repo checks using the same command as CI when available. For a judgment call, show how the guidance applies to a real example. Remove redundant guidance when a change makes it obsolete. Summarize the evidence, the change, why stronger options were impractical, and any verification limits.
