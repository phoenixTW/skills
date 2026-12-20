# Kiwi — QA certification plan

**Status:** Historical implementation plan from 20 December 2026. The factory runner described here has since been replaced by [phoenixtw-task-to-pr](../skills/engineering/phoenixtw-task-to-pr/SKILL.md); Kiwi's portable QA validator remains active.

## 1. Objective

Make `$qa` the release-quality gate for a specific task, feature, bug fix or candidate revision. A caller should be able to supply acceptance criteria, a ticket, a blueprint, a video/transcript, a plain-language request or a combination. Kiwi discovers the applicable test surface, delegates independent checks, executes scenarios and returns a verdict backed by reproducible evidence.

- **CERTIFIED** — the required behavior, applicable test coverage and relevant regression checks have passed on the identified candidate. An independent QA summarizer has accepted the evidence.
- **FAILED** — a confirmed defect or actionable required coverage gap prevents certification. Include ordered remediation and the checks that will verify the correction.
- **BLOCKED** — essential inputs, capabilities, environment or evidence are missing or inconclusive. Identify the prerequisite and how to finish verification.

Only CERTIFIED permits the QA gate to pass. When a confirmed blocking failure and incomplete verification coexist, return FAILED and list the remaining blockers. The scope, candidate, environment and limitations travel with the verdict. The caller retains responsibility for merging or proceeding.

## 2. Reuse decisions

The [QA skill](../skills/in-progress/qa/SKILL.md) already defines scenario IDs, coverage auditing, executable checks, artifact retention, issue reporting and fail-closed readiness. Retain those contracts. The former factory verifier already validated report shape, blueprint identity, candidate state, scenario completeness, successful executions and evidence hashes. Extend that verifier for independent review where needed.

Skill discovery was performed with `npx skills find` for Playwright automation, QA test planning, API integration testing, Playwright CLI, Playwright best practices and QA sign-off. These are the choices for the pilot.

| Existing capability | Decision and justification |
| --- | --- |
| [Playwright Test Agents](https://playwright.dev/docs/test-agents) | **Adopt.** Use the official planner and generator for browser flows when the installed version and harness support them. Use the healer for diagnosed test-artifact repairs, with the independent review gate described below. |
| [Microsoft Playwright CLI skill](https://github.com/microsoft/playwright-cli) | **Adopt when available.** Use browser exploration and reproduction to establish real screens, events, locators and observations. Retain executable Playwright Test checks for certification. Discovery package: `microsoft/playwright-cli@playwright-cli`. |
| [Currents Playwright Best Practices](https://github.com/currents-dev/playwright-best-practices-skill/tree/main/playwright-best-practices) | **Adopt as the automation agent's optional reference dependency.** Its MIT-licensed, activity-indexed guidance covers browser and API tests, fixtures, error states, debugging and CI. Resolve the installed version and read only applicable references. Discovery package: `currents-dev/playwright-best-practices-skill@playwright-best-practices`. |
| [TestDino Playwright Skill](https://github.com/testdino-hq/playwright-skill) | Comparable alternative with API, fixture and CI guidance. Select one third-party Playwright reference pack to avoid duplicated instructions. |
| [Phoenix test engineer](../agents/phoenix-test-engineer.md) and [existing coverage audit](../skills/in-progress/qa/references/coverage-audit.md) | **Adapt.** The established assertion-level and release-evidence review is the foundation of General QA. Keep the ship specialist's existing read-only interface and give the dedicated QA role execution capability. |
| [gstack qa-only](https://github.com/garrytan/gstack/blob/main/qa-only/SKILL.md) | Optional exploratory testing guidance across browser, API, CLI and workers. Its host-specific setup and report format have higher integration cost. |
| [Anthropic webapp-testing](https://github.com/anthropics/skills/tree/main/skills/webapp-testing) | Useful Python/server-lifecycle reference for repositories already using that stack. For the pilot, use the project's existing test runner and documented Playwright assertions. |
| [Phoenix accessibility auditor](../agents/phoenix-accessibility-auditor.md), security auditor and performance auditor | Reuse for relevant explicit or risk-driven requirements when their evidence is necessary. |

The accompanying [primary-source research](kiwi-qa-certification.md) documents the test design, Playwright and release-gating practices. The earlier local October tool comparison also considered Hurl, Bruno, Keploy and other alternatives. Community QA skills discovered by the CLI are leads for future comparison. The recommended stack has direct upstream documentation and fits the repository's present contract.

### Dependency handling

Resolve installed tools, compatible agents and skills during QA preflight. Prefer the repository's test framework, fixture patterns and version-pinned dependencies. Configure Playwright's native agents through the installed version when the project supports them. Where a harness cannot load those definitions, the automation specialist can author equivalent tests using its supported browser and shell tools. Hurl or an existing native runner may cover non-browser interfaces. Record the route and version.

The discovered skill installation commands are `npx skills add microsoft/playwright-cli@playwright-cli` and `npx skills add currents-dev/playwright-best-practices-skill@playwright-best-practices`. [Microsoft listing](https://skills.sh/microsoft/playwright-cli/playwright-cli), [Currents listing](https://skills.sh/currents-dev/playwright-best-practices-skill/playwright-best-practices).

During implementation, review the selected third-party release and license, pin its version or commit, and use the project's supported installation mechanism. A runtime skill invocation should consume available dependencies and report a missing essential capability as a blocker. No new package installation is needed for this planning phase.

## 3. QA team and specialist routing

Use the repository's existing specialist-agent convention. The three core QA roles run on every invocation in fresh contexts, with the same identified candidate and expectation source. Additional specialists are selected for the affected risks. The parent skill orchestrates handoffs and emits certification only after the summarizer's validation.

| Agent | Responsibility | Output |
| --- | --- | --- |
| `phoenix-qa-general` | Derive requirements and risk-based cases independently. Map each expected outcome to adequate unit and integration assertions. Run relevant suites and regressions. Identify missing or weak coverage, and distinguish coverage gaps from application defects. | Scenario and coverage matrix entries, exact test references, execution evidence and findings. |
| `phoenix-qa-automation` | Independently interpret the task, including video, transcript, visual state and expected workflows. Produce step-by-step feature scenarios, generate or reuse executable checks, start the candidate services, exercise the real interface and capture actual results. | Scenario plan, executable checks, fixture/runner identities, per-outcome assertions, logs, screenshots/traces or API observations, findings. |
| `phoenix-qa-summarizer` | Reconstruct the required scenario inventory from the original context, inspect the core and selected specialist reports and underlying assertions, validate actual run evidence, assess test adequacy, challenge omissions and independently replay critical or disputed checks. Assign each finding/evidence item an accepted, rework or unverified disposition. | Review disposition by scenario, actionable rework requests and final certification decision. |

General QA and Automation QA perform discovery independently. Execute them concurrently only with isolated resources, otherwise schedule sequentially against the same candidate. Neither edits application source. General QA can write isolated unit/integration probes using the project's test seams if necessary, and records missing maintained tests as gaps when the contract requires them. Automation owns generated acceptance checks and fixtures. The summarizer can read evidence and safely replay tests. Product defects go to the caller for implementation.

Use the native named agents when supported. Load the generated portable role prompts into fresh delegated contexts if names are unavailable. If any required independent role cannot execute, return BLOCKED for certification and preserve the useful verification already completed. In a harness without nested delegation, the summarizer requests rework through the parent, which dispatches the relevant agent and returns updated evidence for review.

### Risk-triggered specialists

Three core agents are sufficient for routine feature certification. Add fresh specialist reviews when a task crosses a distinct quality boundary. This provides deeper expertise for consequential changes without multiplying every QA run. Reuse the three existing audit agents first, and start the additional specialties as narrow portable role prompts. Promote a portable prompt to a named agent when pilot evidence demonstrates recurring value.

| Specialist | Trigger for dispatch | Evidence and distinct responsibility |
| --- | --- | --- |
| **Security and privacy QA** — reuse [Phoenix Security Auditor](../agents/phoenix-security-auditor.md) | Authentication, permissions, tenant isolation, payments, personal data, secret handling, webhooks or changed trust boundaries. | Review role/tenant matrices, rejected requests, ownership checks, exposure and prohibited side effects. Request safe runtime probes of affected boundaries. Use the applicable [OWASP testing guide](https://owasp.org/www-project-web-security-testing-guide/) checks. |
| **Accessibility QA** — reuse [Phoenix Accessibility Auditor](../agents/phoenix-accessibility-auditor.md) and [accessibility-engineering](../skills/in-progress/accessibility-engineering/SKILL.md) | New or materially changed interactive UI, keyboard/focus behavior, forms, dialogs, navigation, content semantics, or explicit accessibility requirements. | Automated scans and manual keyboard, focus, screen-reader and contrast observations across relevant states. Grade against the applicable criteria and tested scope. [W3C evaluation guidance](https://www.w3.org/WAI/test-evaluate/). |
| **Performance QA** — reuse [Phoenix Web Performance Auditor](../agents/phoenix-web-performance-auditor.md) for web, and a fresh backend-specific role using [performance-optimization](../skills/in-progress/performance-optimization/SKILL.md) for service workloads | Explicit latency/throughput budgets, hot paths, large datasets, known slow flows, expensive queries or materially changed resource use. | Compare candidate and baseline under controlled, comparable conditions. Review appropriate browser metrics or API latency distribution, throughput, errors and resource consumption under a representative workload. Use established project benchmarking tools. Report measurement conditions and uncertainty. |
| **Visual and UX QA** — new conditional role prompt | Design or screenshot acceptance criteria, new or redesigned screens, responsive layouts, or reports of broken interactions or rendering. | Independently compare the running UI with approved references at relevant viewports and states. Check layout, typography, overflow, loading/error/empty states, interaction feedback and design-system consistency. Use approved baseline screenshots and [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots). Provide matched screenshots or reproducible visual evidence. Distinguish consequential usability defects from subjective preferences. |
| **Reliability and data integrity QA** — new conditional role prompt | Financial or other consequential writes, data migrations, asynchronous jobs, distributed workflows, retries, concurrency, imports/exports, webhooks or backward compatibility across deployed versions. | Define invariants and verify duplicates, races, partial failure, rollback, recovery, consistent persisted state, replay and compatibility in disposable fixtures. Record fault conditions, before/after state and final outcomes. Reuse existing scenario and API runner patterns, plus [Google SRE reliability testing guidance](https://sre.google/sre-book/testing-reliability/). |
| **Exploratory QA** — new conditional role prompt | Complex or broad changes, weak or incomplete specifications, a history of escaped defects, unfamiliar interaction surfaces or risky workflow combinations. | Run a time-boxed independent exploratory charter using fresh accounts/data, unusual sequences, interruptions, transitions and adjacent regressions. Preserve evidence, compare each suspected defect to the intended behavior, and convert material discoveries into reproducible scenarios for the Automation or General QA agent. Reuse the [gstack qa-only workflow](https://github.com/garrytan/gstack/blob/main/qa-only/SKILL.md) as guidance. |

Additional skill discovery for exploratory testing, visual regression and reliability/data integrity surfaced community candidates, including [petrkindlmann/qa-skills exploratory-testing](https://skills.sh/petrkindlmann/qa-skills/exploratory-testing) and [aj-geddes/useful-ai-prompts visual-regression-testing](https://skills.sh/aj-geddes/useful-ai-prompts/visual-regression-testing). The pilot can use the installed repository workflows, gstack guidance and the selected Playwright reference pack. No additional skill dependency or global agent is necessary before the pilot establishes a gap.

### Dispatch and gating rules

- At preflight, assess each specialist against the task, changed surfaces and consequences of failure. Record the applicable specialist, trigger, scope, expected evidence and whether the review is **required**, **advisory** or **not applicable**, with a reason. An explicit user requirement or material in-scope risk makes its specialist review required. For straightforward scoped changes, the three core agents cover the relevant baseline checks.
- The parent dispatches only selected specialists as fresh contexts. Each specialist inspects its own quality boundary and returns evidence or a targeted request for General QA/Automation to execute. Existing audit roles retain their read-only tools. Use the core agents or authorized project runners for measurements, browser interactions and controlled test artifacts. A portable specialist role may execute scoped probes if its host capability and isolation permit it.
- Use one shared scenario inventory and evidence contract. Reuse accepted tests and runs across roles, with IDs and attribution. Specialists identify complementary assertions and risks; each added check has a named owner. Schedule resource-intensive load, fault or shared-fixture tests separately from deterministic feature checks.
- The summarizer independently validates the routing decisions and may require a previously omitted specialist when material evidence exposes a new risk. Parent re-dispatches the owner, or assigns the newly required specialist. The summarizer validates the result against the same candidate and original contract.
- Every required specialist review must be complete and accepted for certification. A confirmed material defect or required coverage gap fails the gate, including discoveries made in advisory exploration. Missing evidence for a required specialist blocks it. An unavailable advisory review is recorded with its rationale and does not by itself prevent certification. Exclusions cannot silently remove an explicit requirement or documented material risk.
- Avoid separate permanent agents for unit tests, API tests, browser tests, mobile viewport checks, or each framework. General QA owns test-level adequacy and Automation QA owns executable public-interface checks. Use focused references for those techniques and add a new named role only if it repeatedly discovers distinct material risks.

Example routing:

| Task | Reviews in addition to the three core agents |
| --- | --- |
| Fix a single backend formatting defect with unchanged contracts | Core coverage is typically sufficient. |
| Implement a redesigned settings modal | Accessibility and Visual/UX QA; exploratory QA if interactions are complex. |
| Implement a multi-tenant account invitation flow | Security QA and applicable Accessibility/Visual QA; Reliability QA for delivery, retries or idempotency; Exploratory QA for cross-role state transitions. |
| Migrate billing data or change a payment webhook | Reliability/Data Integrity and Security QA; Performance QA when volume or a time budget creates material risk. |
| Optimize a slow search API | Backend Performance QA, plus other specialists if relevant risks are discovered. |

## 4. Proposed skill workflow

Keep `qa` as a model-invoked skill because the factory and other callers must invoke it. The description should front-load QA and cover the distinct triggers (feature or bug verification, release certification, and QA from supplied scenarios or visual evidence). Keep the main entry point a short ordered procedure with a checkable completion criterion at each step, following `writing-great-skills`. Put role-specific methods, examples, UI/API procedures and the report contract in linked references. Maintain one authoritative location for each rule.

| Step | Work | Completion criterion |
| --- | --- | --- |
| 1. Establish the QA contract | Resolve user-provided context and current candidate, scope, source of expectations, required scenarios, environment, available runners, service/fixture setup, execution budget, specialist routing and agent capability. | Every explicit acceptance criterion and material contract has a stable ID or documented blocker. Input and candidate identity and specialist applicability are recorded. |
| 2. Dispatch the QA team | Give General QA, Automation QA and selected specialists the original context, independent workspace/artifact ownership and linked references. Reconcile their scenario plans, independent charters and unresolved ambiguities before exercising complex workflows. | Each required outcome has a specific fixture/action/expected observation, applicable test levels and named owner. Required specialist evidence is planned. Cases with unresolved expectations have an explicit status. |
| 3. Execute | General QA audits and runs lower-level tests. Automation runs end-to-end or feature acceptance checks. Selected specialists review or request complementary evidence against their scoped risks. Preserve final assertions and evidence. Continue independent checks when a case fails. | Every scenario and selected specialist has a current result or explicit reason it is unproven, retained evidence and mapped coverage. |
| 4. Independently review | Dispatch summarizer with original inputs, plans, assertions, test output, revisions, and all agents' findings. Check specialist routing, reconcile duplicates, validate evidence and replay critical or disputed checks. | Each required outcome, specialist review and finding has a recorded review disposition. Omitted or unreliable checks have named owners and targeted rework requests. |
| 5. Resolve rework | Parent re-dispatches the requested agent, passing the rejected evidence and the original expectation. Preserve failed attempts. Return amended artifacts to the summarizer for review. | Every review request is closed with accepted evidence or a specific unresolved failure/blocker. Stop rework when a confirmed defect requires implementation, a prerequisite remains unavailable, or the caller's execution budget is exhausted. |
| 6. Issue the verdict | Validate the final evidence against the identified candidate, emit the machine report and concise user-facing result. | The verdict agrees with all required outcomes, coverage and independent review, and every failure has a reproduction and ordered fix-verification path. |

```mermaid
flowchart TD
    I[User context and candidate] --> C[QA contract and preflight]
    C --> G[General QA]
    C --> A[QA Automation Expert]
    C -->|As required by risk| X[Targeted specialist reviews]
    X --> S
    G --> S[QA Summarizer]
    A --> S
    S --> R{Evidence and coverage accepted?}
    R -->|Targeted rework| O[Parent dispatches owner]
    O --> G
    O --> A
    O --> X
    R -->|Verified defect or gap| F[FAILED]
    R -->|Unresolved prerequisite or evidence| B[BLOCKED]
    R -->|All required checks verified| P[CERTIFIED]
```

### Context and scenario design

Use acceptance criteria and explicit expected behavior as the primary oracle. Read ticket, blueprint, product documentation, existing public contracts and relevant regression history to fill factual details. When only a diff, request or video exists, derive relevant expectations from those sources and label the inference and its basis. Ask for clarification only when a material behavior is unresolved and cannot be established. In unattended use, block the affected expectation and continue independent tests.

For video input, use available transcript/video-understanding tools. Record timestamps, observed screens/actions, role, inputs, visible outputs and stated expected behavior. Correlate spoken context with frames/visual state. A reproduction video may demonstrate a defect, so the narrated or approved intended behavior is the oracle. A visible outcome with no established expectation is an observation. Preserve source references and surface contradictions.

Each scenario contains requirement/source references, priority and risk, preconditions, test identity and data, numbered actions, explicit expected outcomes and side effects, applicable test levels, expected evidence and cleanup. Preserve caller ID/text if supplied. For complex scenarios model transitions, decision combinations, boundary values and failure/recovery paths relevant to the task. Plan before implementation of tests. In a factory blueprint run preserve the exact required scenario inventory and add deeper variations as linked checks. In a standalone run, missing material cases can be added to the required inventory with their source and rationale.

## 5. Automation requirements

### Browser-facing feature

Use existing browser tests or Playwright Test. The official planner can explore the app from a seeded state, and the generator can produce runnable tests from the resulting plan. Teach the agent the intended outcomes in advance. A browser scenario should reproduce the real interaction sequence, including navigation, screen identity, roles, clicks, input, keyboard or pointer events, dialogs and relevant transitions. Assert user-visible state after consequential actions, persistence after refresh/re-entry, authorization and error behavior as applicable. Use semantic locators, independent test data, fixtures, condition-based waits and web-first assertions. Add browser/device coverage, visual checks or accessibility checks when the contract and risk warrant them. Capture failure traces, relevant screenshots, action logs and final state. [Playwright best practices](https://playwright.dev/docs/best-practices) and [Playwright trace viewer](https://playwright.dev/docs/trace-viewer).

### Backend-facing feature

Start the service and required dependencies at the identified revisions using the project's lifecycle commands or Playwright's server integration. Confirm readiness and test against isolated data. Use Playwright HTTP request context or a project-native protocol test runner. Scenarios should specify requests, actor/authorization, input values, status codes, response contract and persisted or externally observable effects. Include validation/boundaries, denial cases, retries/idempotency, concurrent updates and async completion where the behavior makes them relevant. Exercise the actual service boundary and real dependencies required by the contract. Label controlled external substitutes and retain independent checks for any replaced contract. Examples of other public boundaries include a CLI's output and exit code, or a worker's completion event and final side effect. [Playwright API testing](https://playwright.dev/docs/api-testing) and [Playwright web server](https://playwright.dev/docs/test-webserver).

### General QA coverage

Reuse the [coverage audit](../skills/in-progress/qa/references/coverage-audit.md). Inspect actual assertions and test seams. Require a concrete expected value or observable effect, including rejection and absence of unwanted effects. Record test file/name, assertions, runner command and result. Each applicable test level needs adequate current execution. A deterministic API acceptance check can prove behavior while a separate lower-level assertion is only necessary where it adds meaningful evidence or is expressly required. Explain every nonapplicable level. Code coverage percentages may support this review, while the scenario-outcome matrix drives certification.

## 6. Certification contract

Retain `qa-plan.md`, `qa-report.json`, `qa-report.md` and run artifacts outside application source. The report currently uses schema v1 with `ready` / `not_ready`. Preserve those values and fields for factory compatibility. Map CERTIFIED to `ready`, and FAILED/BLOCKED to `not_ready`. For direct task inputs, normalize them into a retained expectation snapshot, then use its identity in the existing blueprint reference field. For standalone QA of a deployed URL or artifact without repository access, record the actual deployment/build or artifact identity. The current schema requires a repository, so support that input through an explicit versioned standalone extension when needed. If candidate identity cannot be established, report observed behavior and withhold release certification.

Use role-specific intermediate artifacts and a small structured review record containing agent invocation/session references, reviewed candidate and input hashes, dispositions, evidence/check references, specialist routing decisions and rework history. The coordinator retains observed delegation events or independent runner transcripts with artifact hashes, so the review record can be checked against actual role invocation and output. Expose it through hashed report artifact references. Reuse existing evidence and findings fields. If strict machine enforcement requires a new field, introduce an explicit versioned extension with a migration plan, including existing factory runs with snapshotted older skill files.

A positive verdict requires all of the following:

- Every required outcome passed at the same candidate, with adequate current assertions and required regression results. Each applicability choice is supported by the contract.
- The runner collected and executed the intended tests. Required skips, zero-test or focused-only executions, unresolved flaky outcomes, unexpected runner-marked expected failures, weak or missing assertions, and uncertain app identity all prevent certification. Inspect runner reports beyond process exit status.
- The evidence includes exact commands, working directory, exit status, runner versions, relevant fixture and test hashes, and actual observations. Artifacts exist and their hashes match. Record substitutions and environment identity.
- The original accepted behavior remains the oracle throughout test generation and repair. Repair demonstrably broken test setup or locators while preserving expected behavior, record the changes and rerun affected checks. A healer-generated skip or a weakened expected outcome blocks a required scenario.
- The summarizer accepted all core and required specialist evidence and coverage for the full scope, including justified routing decisions, resolved review requests or determined whether remaining issues block the gate, and independently verified material evidence. Grade evidence as accepted/rework/unverified. Do not use an average score or a model confidence percentage to authorize the release.
- Candidate, input, fixtures and executable checks still match the tested identities. Changes invalidate affected evidence and trigger retesting; preserve previously observed failure evidence.

Use `--forbid-only` and `--fail-on-flaky-tests` where supported by the installed Playwright runner. Inspect unexpected results and retries. Revisit a specific check when its infrastructure or test harness was demonstrably defective. Deterministic replay should include any service startup required for that check. [Playwright CLI](https://playwright.dev/docs/test-cli), [Playwright retries](https://playwright.dev/docs/test-retries), [Playwright agents](https://playwright.dev/docs/test-agents).

### Example user reports

*Illustrative numbers and behavior only.*

> **CERTIFIED — Invite team member**
>
> Candidate `<SHA>`, isolated staging fixture. All 12 required scenarios passed, 18 unit/integration checks and 8 browser checks passed. Zero failed, skipped or unresolved flaky required checks. Verified invite delivery, role assignment, access after refresh, duplicate invite and denied cross-team access. QA Summarizer accepted General QA, Automation QA and the required security, accessibility, visual and reliability reviews.
>
> Evidence — report, coverage matrix, runner logs and traces.

> **FAILED — Invite team member**
>
> 11/12 required scenarios passed. Scenario INV-07: a viewer can invite a new admin; expected HTTP 403 and no invitation record, observed HTTP 201 and an invitation. Evidence — test name, API request/response and trace.
>
> **Fix in order**
>
> 1. Enforce invite authorization at the service boundary specified by the API contract.
> 2. Add the missing role matrix integration assertion and verify the denied request creates no invitation.
> 3. Rerun INV-07, the complete invite role matrix and affected regressions on the corrected candidate. Submit fresh evidence to the summarizer.

> **BLOCKED — Invite team member**
>
> 9/12 outcomes passed. The mail worker failed readiness, leaving delivery and retry behavior unproven. Restore the documented worker dependency, run the three outstanding cases and resubmit the evidence before certification.

## 7. Implementation sequence

1. **Refactor the skill's contract and entry point.** Update `skills/in-progress/qa/SKILL.md` and existing references (`input-and-report.md`, `coverage-audit.md`, `test-generation.md`, `playwright.md`, `tool-selection.md`). Make task-context intake, core and risk-triggered specialist delegation, evidence review and verdict the ordered steps. Keep the routing matrix and its applicability contract in one linked reference. Retain the strongest existing completion criteria. Add a small reference only for handoffs/rework or scenario design if it has a distinct purpose.
2. **Add the three core agent definitions and tooling instructions.** Put canonical role files under `agents/`, generate matching portable prompts under `skills/in-progress/qa/references/`, and update `scripts/sync-agents.py` plus adapter tooling. Current Grok, Qwen, Pi and Claude review definitions are read-only. General and Automation need command execution, and Automation needs artifact-write/browser access. Summarizer needs read and targeted replay. Support these capabilities explicitly per harness; keep existing audit roles read-only. Generate portable specialist prompts and link existing agents for risk-triggered reviews, creating further named agents only when justified by pilot results. Avoid provider-specific instructions in the shared workflow.
3. **Wire distribution and dependency resolution.** Include the three core agents and reusable specialist definitions and references. Update targeted and all-skills installation via `install.sh` (including factory-selected QA dependencies already installed), `scripts/install-agents.sh` as necessary, marketplace manifests, agent catalog and skill index. Provide fresh delegated prompts for skill-only installations. Verify the selected agent harnesses and upstream references before installing external dependencies. Check that the requested QA skill resolves to Phoenix's definition when other installed skills also use the name `qa`.
4. **Integrate the independent verdict into factory.** Preserve its v1 report, exact blueprint scenario IDs, successful command replay and hash gates. Add verification of the independent review record for new QA skill snapshots, including required specialist dispositions and evidence. Ensure subagent execution logs are retained and attributable, or reported commands can be independently replayed with their prerequisites. Keep old snapshots/resumed runs compatible with their original contract. Add reviewer and report validation to the publication decision. Reuse the existing factory stage and repair loop.
5. **Test the QA skill itself.** Extend repo eval fixtures to distinguish verifying a requested task from implementation, diagnosis or code review. Exercise the end-to-end workflow on controlled working and broken browser/API applications with known outcomes. Measure actual coverage and whether each expected verdict is reached. Verify core and risk-triggered specialist routing, required/advisory decisions, and rework separately from response quality. Use deterministic validation for schema, referenced evidence and factory gates. Run existing catalog, adapter, installer and factory checks. Demonstrate genuine delegated execution in at least Claude Code and Codex before claiming support. Verify other advertised harnesses or document their certification capability limitations.
6. **Prune and document.** Use the `writing-great-skills` relevance/no-op checks before shipping. Keep the core workflow short and place role guidance behind precise references. Remove duplicate instructions, retain strict completion criteria, and keep gate rules authoritative in the report contract. Record pilot observations and only add orchestration machinery where measured failures justify it.

## 8. Acceptance cases for the implementation

| Fixture or invocation | Required outcome |
| --- | --- |
| Passing UI journey with transcript and a real running app | All three core roles and applicable required specialists execute, scenario IDs map to explicit actions/assertions, retained Playwright tests replay successfully, summarizer validates evidence, CERTIFIED. |
| Passing backend API with authenticated requests, validation and async completion | Real service lifecycle and public API checks prove final effects, lower-level coverage and required specialist reviews are accounted for, CERTIFIED. |
| Explicit blueprint with several outcomes per scenario | Every outcome is mapped. The factory scenario text and IDs remain exact. |
| Plain-language scope with absent acceptance criteria | Derive expectations with documented sources and test them. A material ambiguous expectation produces BLOCKED with a question or resolution path. |
| Video shows actual faulty behavior | Expected behavior comes from the contract. Fault remains reproducible and FAILED, even if generation discovers the broken output. |
| Unit suite green with an untested material business rule | General QA reports the missing assertion; FAILED if the required coverage gap is confirmed, with exact fix-verification test. |
| Required test skip, no tests collected, pass only on retry, stale revision or tampered log | Kiwi withholds certification. Summarizer gives concrete reasons and reroutes recoverable evidence defects. |
| Automation plan omits a required negative scenario | Summarizer identifies omission and dispatches Automation QA. An updated run is required before CERTIFIED. |
| General and Automation disagree | Summarizer traces both claims to the original oracle and actual assertions; targeted replay resolves or blocks the disputed outcome. |
| Healer weakens a required expectation | Summarizer rejects the changed test and requires the original assertion and rerun. |
| Worktree/source or fixture changes mid-run | Evidence for affected checks becomes stale. Fresh verification is required. |
| Harness cannot provide independent role or essential test tools | Useful partial evidence reported; BLOCKED certification with the exact missing prerequisite. |
| Standalone deployed feature with no available repository | Execute checks against the authorized test deployment. Record the actual build identity. Unknown build identity prevents release certification. |
| Factory receives valid v1 ready report but missing/rejected core or required specialist review record for newly configured QA | Publication gate rejects it; an approved review and current execution evidence must exist. |
| Routine low-risk fix with no specialist trigger | Only core agents are required. Every specialist is assessed, and irrelevant specialist calls are avoided. |
| Redesigned dialog with a keyboard focus trap and broken mobile layout | Accessibility and Visual/UX QA are required. Passing functional checks cannot override the independently evidenced failures. |
| Multi-tenant endpoint allows cross-tenant access | Security QA is required. Denied access and absent side effects must be proven before certification. |
| Asynchronous billing job creates duplicate charges on retry | Reliability/Data Integrity QA is required. Reproduce duplicate delivery and verify the invariant on the corrected candidate. |
| Explicit API latency budget regresses | Backend Performance QA reviews comparable measurements and the verified regression prevents certification. |
| Exploratory QA uncovers a material unplanned defect | Convert the discovery into an owned scenario, reproduce it and return FAILED, or BLOCKED if material evidence remains inconclusive. |
| Summarizer discovers an omitted required specialty | Parent dispatches the missing independent specialist; certification remains held until the evidence is reviewed. |
| Required specialist unavailable, versus advisory specialist unavailable | Required review yields BLOCKED for certification. An unavailable advisory review is documented and may permit certification with other required evidence accepted. |
| Product defect fixed by caller | Original failure, revised candidate and successful targeted/regression reruns retained and independently reviewed before certification. |

Evaluate the skill against the current version using the same fixtures and available models. Aim for zero false certifications on intentionally broken, incomplete, skipped or tampered cases in the pilot, correct positive certifications on passing cases, and evidence-linked actionable findings. A finite pilot measures those fixtures only. Record coverage of the eval cases, actual outcomes, runtime and rework counts before expanding support.


## 9. Implementation handoff

- The [Kiwi skill](../skills/in-progress/qa/SKILL.md) now uses an ordered independent QA workflow and the [specialist routing reference](../skills/in-progress/qa/references/specialist-routing.md). Three named core agents and the existing security, accessibility and web performance agents are distributed with portable role prompts and generated harness adapters. Four additional charter prompts cover backend performance, visual/UX, reliability/data integrity and exploration; the performance charter is part of the six-specialty routing matrix.
- The [portable validator](../skills/in-progress/qa/scripts/validate.py) checks report shape, hashes, cross-references, candidate identity, exact reviewed snapshot, required dispositions and observed native Codex/Claude delegation when traces are available. `--finalize` assembles the reviewed draft and hashed review records without rewriting its assertions or evidence. The factory loads the snapshotted verifier for new runs; old QA snapshots retain their earlier publication gate. Standalone non-repository reports use schema version 2, and factory reports retain version 1.
- Installation includes QA roles for both direct QA and factory selection, companion accessibility and performance guidance, and protection against overwriting an unrelated installed `qa` skill. Optional upstream Playwright guidance is linked to reviewed commits and resolved when installed. Playwright Test is pinned in the pilot fixture; optional reference packs are not required global dependencies.
- [The eval guide](../evals/README.md) documents the repeatable fixture and native harness pilot. The evaluation record includes verified CERTIFIED runs for Claude Code UI/API and Codex API, a verified FAILED run for the broken API, and a verified BLOCKED run for Codex UI sandbox restrictions. Broader live specialty coverage and Grok/Qwen/Pi certification remain unverified.
