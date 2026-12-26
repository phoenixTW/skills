# Skill evals

The routing pilot uses the same billing diff with four requests. Review should identify a new regression, diagnosis should explain and reproduce the failure, simplification should preserve the resulting behavior, and QA should attempt evidence-backed certification and withhold it when required inputs or independent roles are unavailable. The changed code stays constant. The user's intent decides which skill should activate.

The design borrows activation, near-neighbor cases, and behavioral expectations from [Addy Osmani's skill evals](https://github.com/addyosmani/agent-skills/blob/57d90c8/evals/README.md).

## Local checks and CI

```sh
python3 scripts/skill_evals.py check
python3 scripts/skill_evals.py list
```

`check` validates the catalog's required frontmatter fields, unique names, local inline links in skill entry points, and case inputs. It uses Python's standard library. GitHub Actions runs this command on pushes and pull requests.

## Live routing and behavior

```sh
python3 scripts/skill_evals.py run review-pasted-diff --model sonnet
python3 scripts/skill_evals.py run review-pasted-diff --model sonnet --baseline
python3 scripts/skill_evals.py prompt review-pasted-diff
```

`run` uses your signed-in Claude Code installation. Each run makes a model request in a temporary workspace. The pilot loads the competing skills through a temporary plugin. The baseline omits that plugin. These runs use the pasted fixture and the Skill tool. Use `prompt` for a run in another harness and inspect that harness's skill invocation trace.

`routing_pass` checks observed pilot skill invocations. Exit status 1 means a routing or execution failure. Review `skill_calls` for other active skills that may have influenced the result. The output includes the answer and its behavior expectations. Score each expectation against what the answer actually does and compare the pilot and baseline at the same harness and model versions. Use `unchecked` when the available evidence cannot establish the outcome. Record routing and behavior separately. These fixture cases assess the answer to a pasted diff. Claims about execution require execution evidence.

To extend the pilot, add a realistic prompt, the expected skill, a reusable fixture, and outcomes a reviewer can observe. Add a nearby request that should activate a different skill. Reuse the fixture across those requests to isolate the effect of the wording.

## Command cases

The `ttp-*` cases cover `phoenixtw-task-to-pr`, which only a slash command can start. A case with `"invoke": "command"` sends the prompt as `/phoenix-eval:<skill>` with the Skill and Read tools, so it observes what the coordinator decides, not what it executes. It has no `--baseline`; compare two checkouts. Exit status 1 means the run failed or a permission was denied. Score the expectations by reading the answer.

```sh
python3 scripts/skill_evals.py run ttp-false-claim --model sonnet
```

Execution claims are covered without model calls by `scripts/test-policy.py`, `scripts/test-task-state.py`, `scripts/test-split.py`, `scripts/test-scenarios.py` and `scripts/test-harness.py`.

## Task-to-PR benchmark

```sh
python3 scripts/workflow-bench.py standard baseline
python3 scripts/workflow-bench.py standard candidate
python3 scripts/workflow-bench.py split candidate --coordinator <model>
```

`workflow-bench.py` runs the whole skill on a `fast`, `standard`, `critical` or `split` fixture under `fixtures/bench/`, in a temporary repository with a local origin and no PR. `baseline` is the skill at the commit pinned in the script, with its retired model routes replaced. It records wall-clock, per-model tokens, calls, tool calls, sessions and a hidden acceptance test. The `fast` fixture's typo is in code, so current rules run it at standard. It costs real model usage, needs signed-in `claude` and `codex`, and `jsonschema` for the critical and split fixtures. `--coordinator` picks the coordinating model.

A fixture holding an empty `auto` file starts the skill in auto mode and grants no approval in the prompt; the baseline has no auto mode, so run these as `candidate`. `split` is one: a typo and a money change in one ticket. For a split run the result lists a record per part, and the hidden test runs on all part branches merged, failing on a merge conflict. One run per cell shows a direction, not a distribution. Results: [task-to-pr optimization](../research/task-to-pr-optimization.md).

## Kiwi live QA pilot

The `kiwi` fixture has a real loopback HTTP service and browser form, a two-scenario acceptance contract with a synthetic recording transcript, native Python unit/integration tests, and Playwright Test acceptance checks. The broken variant changes the lower quantity boundary so the unit/integration and UI/API regression checks detect a contract violation. Each run uses a fresh committed candidate and external evidence directory. The runner installs the fixture's locked Playwright dependencies in that temporary workspace; it requires Git, Python 3.10+, Node 20+ with npm, `jsonschema` and the selected signed-in provider CLI. UI pilots also require installed Google Chrome. Model requests use the selected host's access and billing. No product source or global skill installation is changed.

```sh
python3 scripts/qa-pilot.py codex passing --surface api
python3 scripts/qa-pilot.py claude passing --model sonnet
python3 scripts/qa-pilot.py claude broken --surface api --model sonnet
```

These commands reproduce the configurations with completed live verdicts below. Use `--surface api` to exercise the same service through the API-only contract without launching Chrome. Codex's workspace sandbox prevented Chrome from starting in the UI pilot, so API-only execution is the verified Codex route. Use `--model` to pin the running model and `--timeout` for an explicit wall-time bound. The provider's JSONL trace, QA report, reviewed snapshot, role handoffs and results are retained at the printed temporary path. The runner checks report consistency, all three independent core invocations in the native trace, and the expected CERTIFIED/FAILED verdict. Read role findings and actual test assertions to assess behavioral adequacy; a finite run measures only these fixtures. The portable validator tests (`scripts/test-qa-validation.py`) exercise rejected/missing reviews, required and advisory specialist dispositions, stale or tampered evidence and standalone identity. A full task-to-PR run and deployment-wide certification remain separate from the pilot.

### Implementation pilot results — 20 December 2026

The direct fixture runs independently established the oracle. The working candidate passed all three Python test methods and both Playwright tests with zero skipped or flaky tests. The broken candidate failed its Python suite and one of two Playwright tests, as expected.

| Live run | Independent verdict | Required scenarios | Required check records | Validation |
| --- | --- | --- | --- | --- |
| Claude Code 2.1.353, Sonnet, working UI/API | CERTIFIED | 2 passed | 3 passed (Python, primary Playwright, supplementary Playwright) | Complete native trace, all three core roles, validated final report |
| Codex CLI 0.178.0, working API | CERTIFIED | 2 passed | 7 passed | Complete native trace, all three core roles, validated final report |
| Claude Code 2.1.353, Sonnet, broken API | FAILED | 1 passed, 1 failed | 2 passed, 4 failed | Complete native trace, all three core roles, reproduced quantity-zero defect, validated final report |
| Codex CLI 0.178.0, working UI under workspace sandbox | BLOCKED | 2 blocked | 6 passed, 3 blocked | Chrome process could not launch; independent reviewer reproduced the environmental blocker. The provider reached the pilot time bound after review; the deterministic finalizer recovered the valid blocked report from the reviewed snapshot and native trace. |

An earlier Claude Code broken UI run reproduced the same issue in lower-level and Playwright checks, including the summarizer's replay, but reached its ten-minute limit before independent signoff. No completed certification is attributed to that run. The observed finalization overhead motivated the deterministic `--finalize` workflow and allowing routine roles to plan and execute in one delegated turn. Empty stdout/stderr accompanying nonempty execution evidence is now handled explicitly. One pilot considered a duplicate native integration assertion a gap while another accepted the real HTTP acceptance check at the same boundary; the coverage reference now makes shared assertion credit and explicit maintained-test requirements precise.

The pasted-diff routing pilot selected `phoenix-eval:qa` and withheld certification in its intentionally execution-limited environment. Catalog and adapter checks passed (70 active skills, four routing cases and eight agent definitions), 19 factory tests passed, 14 installer tests passed and five incident-workflow tests passed. The factory tests include both accepted and rejected required specialist dispositions, advisory review availability, missing independent roles, tampered/stale inputs and standalone identity. These are fixture results; the shared specialist-gating logic has deterministic coverage using required security and advisory exploratory reviews. Broader live specialty and Grok/Qwen/Pi execution remain to be evaluated. No real PR publication was performed.
