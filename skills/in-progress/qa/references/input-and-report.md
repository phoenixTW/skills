# QA input and report contract

## Input

Accept a task, ticket, blueprint, acceptance criteria, recording/transcript, approved visual reference or combination. Establish the test contract from explicit expected behavior, product documentation, existing public contracts and regression history. Label inferred expectations and their source; a material unresolved expectation is a blocker. For recordings, extract timestamped actions, actors, inputs, screens, observed outputs and stated intended behavior with available transcript/video-understanding tools. A reproduction can show a defect; use the approved intended behavior as the oracle. Preserve supplied IDs and exact caller-pinned scenario text.

Resolve repository paths/revisions, service startup/readiness/cleanup context, isolated fixtures, commands, artifact destination and execution/exploration bounds. Use a unique external artifact directory if none is supplied. Discover factual omissions from repository docs/scripts. For standalone context, retain a normalized expectation snapshot and use its path/hash as `blueprint`. For a deployed URL or artifact without repository access, use schema version 2 with `standalone` identity (actual build/deployment ID or artifact digest, location and observed identity before/after). Unknown identity stays null and prevents certification. Keep candidate and observed identities equal for a positive verdict. Preserve the actual target and label external dependencies/substitutions.

Record an input snapshot/content hash. Include all participating repository revisions, including unchanged services needed by cross-service checks. Record observed HEAD and source state before and after QA; HEAD alone cannot identify uncommitted or untracked application changes. Exclude only explicitly designated external artifacts and known runtime outputs from the application comparison. Unknown or mismatched revisions make affected evidence unproven.

Keep generated QA files outside application source. Record fixture identity, dependency substitutions, actual service/application revision and generated test hashes. Later changes to source, expectations, executable tests or fixture definitions invalidate affected results until repeated verification.

## Outputs

Write `qa-plan.md`, retained tests/logs/evidence, `qa-report.json` and `qa-report.md` in the artifact destination, with the independent review and team artifacts from [team.md](team.md). Repository-backed reports use schema version 1, including factory runs. Standalone non-repository reports use version 2. The [JSON schema](../assets/qa-report.schema.json) defines the versioned report fields and status values. Load it when producing the machine report. Markdown summarizes the same data with scenario results, coverage matrix, issues and limitations; it must not disagree with the JSON. Store steps as unnumbered strings in JSON and render them as numbered lists in Markdown.

Result meanings:

- `passed`: execution and evidence establish every required expected outcome.
- `failed`: observed behavior contradicts the expectation or demonstrates a defect.
- `blocked`: an unavailable prerequisite prevented execution or the required observation.
- `skipped`: explicit instruction excluded the check; record the reason/source of exclusion.
- `unproven`: execution or observation cannot establish pass/fail, including missing evidence or incomplete async observation.

Coverage levels and their applicability are defined in [coverage-audit.md](coverage-audit.md). Report coverage per scenario; use separate checks when one scenario has several expected outcomes. A `covered` level requires exact test references, adequate assertions and current execution. Keep coverage adequacy separate from execution status: an adequate check can detect a defect and fail. An applicable gap or inconclusive level prevents readiness for a required scenario.

For commands record exact invocation with secret placeholders identified, working directory, start/end time, exit status and stdout/stderr evidence. Link artifacts by path relative to the artifact destination, with content hashes. An empty stdout/stderr capture may accompany an actual nonempty run report; every required passed check needs nonempty execution evidence. Record runner version, test/fixture/config hashes, collection and per-test results. Make replay commands self-contained with startup/readiness, required fixture creation and cleanup, or retain exact replay prerequisites. Capture actual results; a generator's successful exit is not a successful scenario test. Inspect test reports beyond exit status. Zero collected tests, required skips, focused-only runs that omit required checks, unresolved flaky retries, unexpected expected failures and weakened assertions leave required verification incomplete.

## Exact issue reports

Every defect, required coverage gap, unavailable prerequisite or broken test artifact needs a finding containing:

1. A stable issue ID, kind, concise summary, impact/blocking classification and affected scenario IDs.
2. The exact expected outcome and observed difference, including response/exit/value details when available, and affected user/business behavior.
3. Repository revision, environment and fixture prerequisites needed to reproduce it. Refer to existing report context where sufficient.
4. Numbered reproduction steps with concrete inputs, commands, working directories or UI actions. Identify redacted configuration references instead of leaking credentials.
5. Evidence links and reproduction status: reproduced, blocked or not reproduced. For incomplete attempts state what prevented reproduction; never invent a result.
6. A way to test the correction: exact existing/generated test or proposed missing assertion, its command and working directory or concrete manual actions, and the expected successful outcome. Distinguish a proposed future test from one already executed.

For a coverage gap, reproduce the gap by inspecting the named tests and executing the relevant suite; identify the missing assertion and the public test seam for adding it. Do not claim missing coverage proves an application bug. Return application fixes and repository unit/integration additions to the caller, then verify them at the new revision.

## Report consistency and readiness

Before reporting, check:

- Required scenario inventory matches the input; IDs are unique; every outcome maps to its executed checks and observations.
- Retain `qa-plan.md` as a hashed `qa_plan` artifact. All referenced check, finding and artifact IDs exist; evidence files exist and match their hashes; executed checks record the final test/fixture revisions.
- Every applicable `covered` level references inspected adequate assertions and actually executed checks, even when they detected a defect. Nonapplicable levels have behavior-specific reasons and do not omit a relevant existing assertion. Checks needed by required scenarios are marked required; readiness also requires them to pass.
- Every issue contains reproduction and fix-verification steps, with actual reproduction status.
- Repository/source identities match the execution context; changed or uncertain inputs invalidate affected results.

Run the packaged [report validator](../scripts/validate.py) against the artifact directory (`python3 .../scripts/validate.py /path/to/artifacts` with `jsonschema` installed, or `uv run --script .../scripts/validate.py /path/to/artifacts`). Add `--trace /path/to/native.jsonl` when actual Codex or Claude native events are retained. The validator checks schema, hashes, links, snapshot bindings and acceptance of required role evidence. It complements the summarizer's semantic and execution review. Exit status zero means report consistency was validated; readiness requires the printed verdict CERTIFIED. Resolve consistency errors before reporting. If the validator runtime is unavailable, apply the same checks independently and record how they were verified.

## Verdict

- **CERTIFIED** (`ready`): every required outcome and applicable coverage level is proven by current adequate passing checks, all required core/specialist reviews are independently accepted, all evidence and candidate identities match, and no blocking finding or essential unverified prerequisite remains. Verify the reviewed snapshot, roles, dispositions and artifact hashes against [team.md](team.md). Required skipped/incomplete or flaky evidence cannot certify. A justified unavailable advisory review alone does not prevent certification; note it in the specialist record and Markdown, rather than a blocking limitation.
- **FAILED** (`not_ready`): accepted evidence confirms an in-scope material defect or an applicable required coverage gap. If incomplete verification also exists, report its blockers along with the confirmed failure.
- **BLOCKED** (`not_ready`): an essential expectation, independent role, identity, capability, setup or observation remains unavailable or inconclusive, without a confirmed blocking failure.

Lead with the verdict and tested scope/candidate/environment. Provide actual passed/failed/blocked scenario counts and check counts, required review outcomes and links to retained proof. For FAILED, order fixes by dependency and impact, with specific repro, expected/observed difference, evidence and exact retests. For BLOCKED, name the prerequisite and outstanding checks. Keep approved scope and exploratory discoveries traceable; material exploratory defects still prevent certification. JSON schema validates shape; check cross-references, files, actual executions and evidence quality as well. Use version 1 `recommendation` for factory compatibility; the independent review artifact records the three-way verdict.

The report remains generic. Do not require tracker IDs, factory run/candidate IDs, scheduling state or publication metadata. The caller can normalize evidence into its own workflow.
