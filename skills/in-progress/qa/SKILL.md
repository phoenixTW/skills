---
name: qa
description: QA certification for a task, feature, bug fix or release candidate. Use when the user requests QA, acceptance testing from requirements or video, proof that a change works, or another workflow needs evidence-based readiness.
---

# Kiwi — QA certification

<!-- PhoenixTW managed QA skill -->

Return an independent, evidence-backed verdict on the supplied task and candidate. Act as the release quality gate. The caller owns product fixes, merge and publication.

## 1. Establish the QA contract

Read [input-and-report.md](references/input-and-report.md). Resolve the expectation source, candidate identity, scope, required outcomes, environment, artifact destination and execution bounds. Interpret recordings using available video/transcript tools, preserving timestamps and separating intended behavior from observed behavior. Resolve missing facts from the project. Record material ambiguities as blockers when they cannot be resolved.

Read [specialist-routing.md](references/specialist-routing.md) and assess all six specialties against the task and its risks. Discover available independent agents and test capabilities using [team.md](references/team.md) and [tool-selection.md](references/tool-selection.md).

**Done when:** every explicit or material expectation has a stable scenario/outcome ID and source or a recorded blocker, candidate identity and environment are recorded, and all six specialist decisions have reasons.

## 2. Delegate independent discovery

Dispatch `phoenix-qa-general` and `phoenix-qa-automation` in fresh contexts with the original contract, candidate, references and separate artifact ownership. Dispatch required and selected advisory specialists using [specialist-routing.md](references/specialist-routing.md). Use the handoff contract in [team.md](references/team.md), including its portable role prompts when named agents are unavailable. All three core agents are mandatory for certification.

Reconcile their independent scenario inventories. For simple checks, let each role plan and execute in one turn. Write `qa-plan.md` before generating or executing complex workflows, using [test-generation.md](references/test-generation.md). Preserve the exact required inventory for caller-pinned blueprints. Add linked variations that prove all outcomes and material risks. Assign every check an owner.

**Done when:** every required outcome has concrete preconditions, actions, assertions, applicable test levels and an owner or a documented prerequisite blocker. Each required specialty has planned evidence.

## 3. Execute the plan

General QA audits and runs relevant unit/integration tests and regressions using [coverage-audit.md](references/coverage-audit.md). Automation QA generates or reuses executable public-interface checks, starts isolated services, performs the actual scenarios and saves evidence. For browser/API flows use [playwright.md](references/playwright.md). Specialists inspect their quality boundaries and request complementary probes when needed. Schedule shared fixtures, load and fault tests without interference.

Keep application source unchanged. Repair demonstrated test/fixture defects in the external artifacts or isolated test copy, preserving the original oracle. Continue independent checks after failures. For selected exploration, record scope and time within the caller's limit (default ten minutes); otherwise record zero with its rationale.

**Done when:** each scenario, applicable coverage level and selected specialist has current execution or review evidence, or a precise reason it remains unproven. Inputs, commands, assertions, observations and artifacts are traceable to the candidate.

## 4. Independently review and resolve rework

Dispatch `phoenix-qa-summarizer` with the original contract, draft report, actual evidence and all role outputs. Follow [team.md](references/team.md). Require independent reconstruction of requirements, assertion and evidence inspection, specialist routing review and replay of critical or disputed checks. The summarizer grades each scenario, check, finding and specialist decision as accepted, rework or unverified.

Send targeted requests back to their owners, including newly required specialists. Retain the original evidence and revised outputs; have the summarizer review the refreshed draft. Continue until evidence is accepted or remaining defects, prerequisites or exhausted bounds determine the verdict. If independent delegation is unavailable, retain partial work and block certification.

**Done when:** every scenario, check, finding and specialist decision has a review disposition, each rework request is resolved or has an explicit blocker, and the independent reviewer has issued its verdict on the current evidence or its unavailable status is recorded.

## 5. Certify and report

Follow the certification rules in [input-and-report.md](references/input-and-report.md). Compare final source, expectation, test and fixture identities to the tested inputs. When all review artifacts exist, use the report finalizer in [team.md](references/team.md) to assemble `qa-report.json`. If review is incomplete or unavailable, write a schema-valid `not_ready` report from the observed evidence with the missing-review limitation, and validate it without `--finalize`. Write or enrich `qa-report.md` with the result and retained evidence. Preserve actual role invocation/session references and hashes.

Lead with CERTIFIED, FAILED or BLOCKED. For certification give measured scenario/check counts and links to proof, including required specialist acceptance. For failure show the exact expected/observed difference, impact, reproduced evidence and remediation in dependency/impact order with precise retests. For blockers give the missing prerequisite and remaining verification. State the scope, candidate and limitations.

**Done when:** the verdict matches the independent review and every required outcome, applicable coverage level and specialist review; artifacts resolve with matching hashes; and every blocking finding has an actionable reproduction or resolution path and fix-verification steps.
