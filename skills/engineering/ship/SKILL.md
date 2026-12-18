---
name: ship
description: Assess release readiness with specialist reviews and a rollback plan.
disable-model-invocation: true
---

# Ship

<!-- PhoenixTW managed command -->

1. Invoke `shipping-and-launch` for the release checklist. Resolve the target revision, baseline, scope, acceptance criteria, quality thresholds and intended rollout. Capture the baseline-to-target diff and collect applicable test results and other release evidence against that revision.
2. For a consequential release, dispatch independent, read-only reviews in parallel when the harness supports agents. Give each the same revision, baseline, diff, contract, relevant paths and evidence. Supply the diff and any runtime reports as text or readable artifact paths. Use `phoenix-code-reviewer` for correctness and spec fit, `phoenix-security-auditor` for security, and `phoenix-test-engineer` for verification and test gaps. Resolve plugin-qualified agent names when necessary. If named agents are unavailable but delegation is supported, dispatch fresh agents with the corresponding [code reviewer](references/phoenix-code-reviewer.md), [security auditor](references/phoenix-security-auditor.md), and [test engineer](references/phoenix-test-engineer.md) role prompts. For a small release or a harness without delegation, apply those perspectives in the current session. Record the review method.
3. Reconcile findings against the actual revision. Check applicable infrastructure, migrations, monitoring, and UI audit evidence directly. Deduplicate issues, retain their severity and source, and flag unresolved evidence. Recheck findings if the revision changes.
4. Return a single GO, HOLD, or NO-GO recommendation using the release decision in `shipping-and-launch`. Include blockers, accepted risks, rollout scope, and rollback triggers, steps, owner, and recovery checks. Treat this command as a readiness assessment. Deployment requires its own authorization.
