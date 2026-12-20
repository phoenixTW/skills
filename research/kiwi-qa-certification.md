# Research for Kiwi's QA certification workflow

Researched 20 December 2026 against first-party testing guidance, runner documentation and agent-host documentation. This report builds on an earlier local blueprint-driven QA tool comparison and [software factory research](software-factory-workflow.md). It recommends a release-verification workflow. The initial research phase involved no tooling installation or live application evaluation. Subsequent implementation and live-pilot results are recorded in the [eval guide](../evals/README.md#kiwi-live-qa-pilot).

## Recommendation

Extend the existing `skills/in-progress/qa` skill into the coordinator of three specialists. General QA verifies requirement coverage and the quality of repository tests. The Automation Expert plans and executes scenarios through the application's ordinary interfaces. The QA Summarizer independently reviews the reports and underlying evidence, requests specific follow-up checks, and determines whether the candidate satisfies the release gate.

Use the project's existing test frameworks and fixtures whenever suitable. For browser and HTTP feature testing, prefer Playwright Test with Microsoft's own test-agent workflow. Retain the current QA skill's scenario IDs, artifact contract, coverage audit, execution evidence, and source-change detection.

## 1. Research findings on professional QA

### Traceability and risk

The ISTQB Foundation Level syllabus establishes test planning, analysis, design, implementation, execution, and completion as separate activities. Requirements, test cases, risks, results, and defects should be traceable. Independent perspectives help expose overlooked defects and challenge assumptions. Risk analysis informs test depth, selection, and prioritization. [ISTQB CTFL syllabus v4.0.1, §§1.4, 1.5.3, 5.2](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf)

The Advanced Test Analyst syllabus describes explicit pass/fail criteria, requirement-linked regression selection, and suitable black-box techniques. Functional correctness needs a reliable source of expected outcomes for valid and invalid inputs. [ISTQB CTAL-TA syllabus v4.0, §§1.2.2, 2.2, 4.1](https://istqb.org/wp-content/uploads/sdm-uploads/ISTQB-CTAL-TA-Syllabus-v4.0-EN-4.pdf#page=26)

Google's testing guidance favors focused unit and integration coverage alongside a smaller set of end-to-end checks. Its code coverage guidance also treats coverage percentages as an indirect measure to combine with other evidence. [Google Testing Blog on end-to-end tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html), [code coverage best practices](https://testing.googleblog.com/2020/08/code-coverage-best-practices.html)

**Implications for General QA**

- Map every user requirement to a scenario, test level, precise test location, assertion, execution outcome and supporting artifact.
- Prioritize based on likely impact, including data integrity, permissions, state transitions, concurrency, failure recovery, and backward compatibility where relevant.
- Inspect assertions and test doubles for whether they genuinely exercise the requirement and shared boundaries. Check applicable regressions.
- Use equivalence classes, boundary cases, decision tables and state-transition cases as appropriate. Record justified exclusions.
- If acceptance criteria are missing, derive candidate criteria from trusted specifications, contracts and the provided task. Mark inferred expectations and surface material conflicts before certification.
- Use coverage reports as supplementary gap-finding evidence. Verify meaningful behavior for each requirement. For unusually high-risk logic, consider existing mutation-testing tooling to challenge weak tests. Mutation testing deliberately changes source in controlled runs to see whether assertions detect the change. [Stryker documentation](https://stryker-mutator.io/docs/)

## 2. Adopt the existing Playwright test agents

Microsoft provides three Playwright Test agents. The planner explores an application with its seed test and optionally a PRD, producing a structured Markdown test plan. The generator translates the plan into Playwright tests. The healer reproduces failure and tries repairs, then may skip a test if the feature appears broken. These agents can operate separately or in a chain. [Playwright Test agents](https://playwright.dev/docs/test-agents)

The official `npx playwright init-agents` command documents loop options for Claude Code, Codex, VS Code and OpenCode. Microsoft advises regenerating agent definitions after updating Playwright. Verify the candidate repository's installed version and supported options before using them. [Playwright Test agents](https://playwright.dev/docs/test-agents)

**Implications for the Automation Expert**

- Start from an accepted user scenario or video-derived scenario, the repository's existing seed/fixture configuration and a known running candidate.
- Explore actual screens and API behavior to confirm navigation, setup and interaction mechanics. Treat video timestamps as references to the supplied context. Carry forward uncertain or implied outcomes explicitly.
- Have the agent generate a Markdown test plan and executable tests using the existing runner. Use the official planner and generator when available, adapting their outputs to the current QA artifact contract.
- Use healer guidance to investigate test-harness defects such as stale locators, fixture setup and timing. Preserve the original failed run. Allow instrument or test repairs only when the intended assertion remains intact. A feature defect remains a release-blocking finding even if a healer marks the test skipped.
- Rerun saved assertions through the deterministic runner for certificate evidence. Explore and generate using whichever supported host the project already uses.

The official Playwright agents cover authoring and repair. Kiwi should retain ownership of business expectations, required scenarios, release criteria and independent certification.

## 3. Test design and execution

### User interface testing

Playwright recommends exercising user-observable outcomes, isolated test cases and stable locators. Browser interactions should use accessible roles, associated labels, and explicit test IDs as available. Its waiting assertions handle asynchronous UI updates. [Playwright best practices](https://playwright.dev/docs/best-practices)

Recommended scenario format for Kiwi:

| Field | Required content |
| --- | --- |
| Requirement and provenance | Scenario ID, acceptance criteria or video timestamp, inferred status |
| Preconditions | User role, authentication, route, fixture state, browser and viewport |
| Steps | Screen or route, action, target element, input data, expected transition |
| Assertions | Visible content, controls, error messages, destinations, persistence and resulting business state |
| Variants | Relevant alternate roles, boundary inputs, invalid inputs, interruptions, repeated actions and recovery |
| Verification | Test file and title, runner result, evidence and cleanup |

Where a workflow edits server state, isolate accounts, data and sessions to prevent interference across parallel workers. Keep authentication state files private. [Playwright authentication](https://playwright.dev/docs/auth)

### Backend and distributed system testing

Playwright supports direct HTTP requests via its request context and can prepare preconditions or inspect postconditions of a browser flow through the API. Its web server configuration can launch one or more services and wait for availability. Async assertion helpers can poll the completion observable until a bounded deadline. [API testing](https://playwright.dev/docs/api-testing), [web server](https://playwright.dev/docs/test-webserver), [assertions](https://playwright.dev/docs/test-assertions)

Recommended backend execution:

1. Boot the exact candidate with its documented setup, database migrations, services and deterministic fixtures in a disposable or authorized test environment. Verify readiness and candidate identity.
2. Exercise public contracts using real requests or the appropriate project-supported client. Use browser-free Playwright HTTP tests where suitable. For non-HTTP contracts, use the project's native CLI, event, RPC or integration tools.
3. Assert response status, meaningful body fields, headers as applicable, business state, side effects and prohibited side effects. For async paths, wait for the contractual completion signal and inspect the final result.
4. Run applicable negative and boundary scenarios for invalid inputs, authorization, missing resources, conflict, duplicate requests or retry, dependency failures and recovery. Avoid unsupported expectations about implementation details.
5. Verify isolation and cleanup. Record any external dependencies deliberately simulated and the resulting limits on coverage.

The earlier local QA tools comparison supports Hurl and Bruno as optional HTTP alternatives when the existing project favors them. Keep the toolchain small.

## 4. Evidence quality and false-positive controls

Playwright can record machine-readable test results and a human-readable report. Its trace viewer can expose actions, pre/post-action UI state, console, network and error evidence. [Playwright reporters](https://playwright.dev/docs/test-reporters), [trace viewer](https://playwright.dev/docs/trace-viewer-intro)

Playwright distinguishes first-attempt passes, failures that recover on retry, and persistent failures. Its CLI offers `--fail-on-flaky-tests` and `--forbid-only` in current documentation. It also supports flags that can suppress missing-test or snapshot failures. Annotations such as `test.fail()`, `test.skip()` and `test.fixme()` affect runner semantics, so a successful exit code can hide unsatisfied product expectations. [Retries](https://playwright.dev/docs/test-retries), [command line](https://playwright.dev/docs/test-cli), [annotations](https://playwright.dev/docs/test-annotations)

Proposed controls for Kiwi:

- Retain exact commands, working directories, exit codes, discovered test counts, actual result counts, and raw reports. Capture trace, screenshot, logs or request/response extracts when they substantiate a finding. Sanitize credentials and personal data.
- Record candidate commit and dirty-state identity where relevant, input revision, runner and configuration, environment/build identity, and versions or fingerprints of the tests and fixtures. Recheck these before certification.
- Compare planned scenario IDs with executed assertion IDs. A test file being present, listed, or generated does not establish that it executed successfully.
- For required checks, resolve absent, skipped, expected-failure, suppressed, filtered and flaky results explicitly. Reject claims based on empty suites, a subset missing required cases, updated snapshots without approved expected behavior, or assertions weakened to match the candidate.
- Preserve earlier failures and test repair diffs. Re-run applicable scenarios against the final test and candidate versions. Verify the relevant regression suite after a product fix.
- Retain machine-readable artifacts sufficiently long for inspection. GitHub Actions, for example, provides workflow artifact upload/download and configurable retention. [GitHub Actions artifacts](https://docs.github.com/en/actions/tutorials/store-and-share-data)

## 5. Independent summarizer and certification

ISTQB describes test entry and exit criteria, completion reporting, and defect management. A defect report should include a reproducible description, expected behavior, observed behavior, severity, priority and pertinent evidence. [ISTQB CTFL syllabus v4.0.1, §§5.1.3, 5.3.2, 5.5](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf#page=49)

As a proposed workflow for Kiwi, the Summarizer reviews the original task, scenario ledger, raw reports, test assertions and agent conclusions. It reconciles all required outcomes and independently verifies disputed or especially consequential results. It may ask General QA to revisit coverage or the Automation Expert to reproduce a failure or expand test coverage.

The parent skill should coordinate these return tasks and resubmit new evidence to the Summarizer. Restrict the loop to measurable follow-up items with a clear completion rule. If the missing evidence cannot be produced within available time or tools, retain the blocker and identify the next step. A confirmed application defect returns to implementation. Certification applies to the candidate that passed verification.

Recommended verdict rules:

| Verdict | Decision rule | Release action |
| --- | --- | --- |
| PASS / CERTIFIED | Every required criterion has current passing evidence at appropriate test levels, required regressions pass, independent review accepts completeness and no release blocker remains. | Proceed for the verified candidate and scope |
| FAIL | A required observable behavior fails, a confirmed blocking defect exists, or the agreed coverage policy is violated by a verified gap. | Hold and fix, then retest |
| BLOCKED / INCOMPLETE | Missing environment, uncertain material expectation, absent or invalid evidence, unresolved verification disagreement or unexecuted required scenario prevents a decision. | Hold, resolve the blocker and finish verification |

Record failures and blockers simultaneously when both exist. Prioritize confirmed defects and preserve blockers in the report. Grade using objective measures such as required criteria verified over total required, required scenarios passed over total planned, and numbers of failed, blocked, flaky or unexecuted scenarios. Require a documented reason and owner for exclusions. No composite score should override a failed release criterion.

The final report should front-load the verdict, tested revision, coverage counts and supporting proof. For each failure, give the affected requirement, reproducible steps and expected versus actual behavior with evidence. Order fixes by release impact and dependencies, specifying the corresponding test or command that verifies each fix. For blockers, identify the missing requirement, tool, input or environment and the action that enables verification. Retain the detailed agent reports and artifacts for audit.

GitHub's required-status-check system ties checks to the latest commit and permits certain skipped or neutral conclusions to satisfy branch protection. Its strict mode can require the branch to be current with its base. A future Kiwi CI integration should make the gate fail when certification evidence is insufficient, even if individual runner jobs report success. [Required status checks troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks), [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)

The certificate is a decision about the tested scope and candidate. Uncovered future behavior remains outside that evidence.

## 6. Reuse the repository's specialist-agent distribution

The repository already has a specialist-agent pattern and synchronized host adapters documented in [agents/README.md](../agents/README.md). General QA should extend or reuse the test-engineer expertise in that pattern. Introduce Automation Expert and Summarizer as additional narrow roles, sharing the current QA references and common report contract.

Claude Code supports Markdown subagents distributed in project, user and plugin agent directories, and the `skills` frontmatter field can preload eligible skills into an agent. Codex uses standalone custom TOML agents with a name, description and developer instructions. Codex agents inherit parent session permissions. [Claude Code custom subagents](https://code.claude.com/docs/en/sub-agents), [Codex subagents](https://developers.openai.com/codex/subagents)

General QA and Automation Expert can work concurrently once the shared scope and input provenance are established, provided their fixtures, process ports, accounts and output files remain isolated. The independent reviewer consumes both results. Keep the coordinator responsible for dispatching follow-ups on hosts with differing delegation support.

If a host cannot run role-specific agents, use the existing portable role prompts with the host's supported isolated delegation mechanism. Where independent execution is required and unavailable, report incomplete specialist verification. End-to-end automation needs permission to run the repository's test tools and create scoped test artifacts.

## 7. Pilot validation

Before treating Kiwi as a merge gate, exercise the workflow itself on representative, controlled tasks. Proposed acceptance cases:

| Case | Expected Kiwi decision |
| --- | --- |
| UI flow: user opens a form, submits valid input, sees confirmation and verifies persisted data | Certified with real click/type assertions, postcondition and traceable test output |
| Backend: valid operation succeeds, invalid payload is rejected and unauthorized callers cannot cause side effects | Certified when all required public-contract checks genuinely execute |
| Existing unit tests pass but a boundary requirement lacks a meaningful assertion | Fail coverage policy or incomplete verification until coverage is demonstrated |
| Healer skips a broken required scenario or a retry hides an intermittent failure | Certification withheld |
| Service unavailable, empty filtered suite, or report omits a required test | Blocked with an actionable execution step |
| Agents disagree about a passing requirement | Targeted reassignment and review of the corrected evidence before a final certificate |
| Candidate or test oracle changes after execution | Stale evidence invalidated, required checks rerun |

Use a real product regression and its corrected version to demonstrate that the automation can catch the defect and verify its fix. This pilot validates the process and its false-positive controls before relying on it for release decisions.
