# Independent QA team and handoffs

## Delegation

Resolve native agents by full name (including plugin namespace if applicable). When a native role is unavailable, pass its linked portable prompt verbatim to a fresh delegated context with the same contract and authorized tools. Use independent agents, not inline impersonation. An independent runner with a fresh session and retained transcript is another delegation route. Preserve actual host invocation/session IDs and returned role outputs; a written role label alone is insufficient. Use the current harness and permissions. If no independent route exists, record the missing role as a blocker.

| Core role | Portable prompt | Ownership |
| --- | --- | --- |
| `phoenix-qa-general` | [General QA](phoenix-qa-general.md) | Coverage matrix, lower-level and regression checks |
| `phoenix-qa-automation` | [Automation QA](phoenix-qa-automation.md) | Feature/acceptance plan, generated executable checks and fixture lifecycle |
| `phoenix-qa-summarizer` | [QA Summarizer](phoenix-qa-summarizer.md) | Independent evidence grading, targeted replay, rework and verdict |

General and Automation plan independently from the same expectation source. Run concurrently only when fixtures, services, ports and artifact paths are isolated. Otherwise execute sequentially. Give each specialist the original contract and its assigned risk charter. Refer to [specialist-routing.md](specialist-routing.md) for additional roles.

## Handoff

Give each agent the input snapshot and SHA-256, repository/deployment and source identity, scenario inventory and source references, service/data/runner context, applicable references by resolved path, artifact directory and budget. Include phase and specific ownership, including whether it is planning, executing or rework. Use fresh contexts for core roles; continuation of an existing role for execution or rework is permitted. The initial discovery of each role must precede sharing another role's findings. For simple deterministic tasks each role may plan and execute in one delegated turn, writing its plan before its own tests. For complex scenarios collect their proposed plans, reconcile them and then send execution instructions.

Each agent returns its owned outcome IDs, relevant assertions/test levels and code references, exact commands or observations, execution status, findings, evidence paths and remaining blockers. The coordinator retains returned outputs and invocation metadata, assigns noncolliding artifact/check IDs and maps all checks to the shared report. Preserve previous role outputs and failures on rework. Avoid duplicate runs when existing evidence proves the same assertion under the same conditions.

## Review and rework

Before summoning the reviewer, retain `qa-review-input.json` as the draft report (same schema as the final report, without the three review artifacts below). Supply the original contract, draft path/hash, independent role outputs, observed session references, assertions and evidence. The summarizer can safely replay checks against the same candidate; preserve replay evidence and include it in a refreshed draft if needed. If the host cannot nest delegation, the summarizer returns rework requests to the coordinator, which routes them to the relevant role. Each request names the owner, missing/incorrect outcome or evidence, required action and observable completion criterion. Re-review the updated draft in the summarizer's independent context (or a new independent review context). Reuse completed replay evidence while its inputs remain identical; replay only newly changed or disputed checks. Preserve earlier snapshots and requests.

## Retained review contract

Use the [review schema](../assets/qa-review.schema.json) and [team schema](../assets/qa-team.schema.json). These files are artifacts in the existing report; reserve these IDs and paths:

| Artifact ID | Path | Producer |
| --- | --- | --- |
| `qa-review-input` | `qa-review-input.json` | Coordinator's final draft inspected by the summarizer |
| `qa-review` | `qa-review.json` | Independent summarizer's final output |
| `qa-team` | `qa-team.json` | Coordinator's observed role invocations and rework history |

All three use artifact kind `other` and actual SHA-256 hashes. The final report equals the reviewed draft except for its recommendation and these three artifact entries. Include retained role outputs, evidence and any additional replay artifacts in the draft before final review. The reviewer records the exact draft hash, verdict, core role and scenario/check/finding dispositions by ID, and a decision for each of the six specialist IDs. For a multi-outcome scenario, account for each outcome in the reason and evidence; accept the scenario only when all its required assertions have been graded. Every disposition is `accepted`, `rework` or `unverified` with reasons and inspected `evidence_ids`. Include the associated role output ID in accepted core/required specialist decisions, and the inspected report evidence IDs in required scenario/check and finding dispositions. Acceptance validates the finding/evidence, including a confirmed defect; the gate rules determine the verdict. The specialist review includes applicability (`required`, `advisory`, `not_applicable`), rationale, evidence scope and any role output IDs. An unavailable advisory review may be unverified with rationale; required reviews must be accepted to certify.

The team record lists observed fresh role session IDs, role names (`general`, `automation`, `summarizer`, or a specialist ID), output artifact IDs and invocation evidence. In Codex factory runs use native delegation, actual spawned thread IDs as `session_id`, and the child thread ID or corresponding spawn item ID as `trace_ref`. The factory compares those IDs to its retained CLI transcript. In other harnesses retain the corresponding native events or independent runner transcript as evidence when available, and verify the role map against the observed invocations. The summarizer's output ID is `qa-review`. Other role outputs are already artifacts of the reviewed draft. Each required core/selected role uses a distinct independent context. Record prior attempted invocations and rework details in the history; final role entries refer to the actual reviewed outputs. If a role could not run, omit its final role entry and explain the blocker in the report and history. NEVER invent invocation IDs or trace evidence.

When all three review artifacts exist, use `python3 .../scripts/validate.py /path/to/artifacts --finalize` (or the equivalent `uv run --script` invocation) to assemble the exact reviewed draft plus hashed review artifacts and settle the report recommendation. Include `--trace` with retained native JSONL when available. Write or enrich `qa-report.md` with ordered remediation and evidence before returning. The finalizer can supply a basic Markdown evidence summary if none exists. Changes to the draft other than the explicitly permitted additions require renewed review. When complete review artifacts are unavailable, write a schema-valid `not_ready` report and Markdown summary, preserve partial records and explicit omissions, and use the validator without `--finalize`. A failed or blocked run preserves the observed evidence; certification requires all three valid review artifacts, all required dispositions accepted, and actual independent role execution.
