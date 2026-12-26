# Task-to-PR optimization

Measured on 26 December 2026, one run per cell, on three small synthetic fixtures. The numbers show a direction, not a distribution.

## Summary

| Profile | Wall-clock, before → after | What changed in verification | Verdict |
| --- | --- | --- | --- |
| fast | 310 s → 43 s | Review, Kiwi and second assessment removed | Faster and cheaper |
| standard | 408 s → 90 s | Kiwi and second assessment removed; one review kept | Faster; less Codex use |
| critical | 373 s → 989 s | Stronger models for build, review and Kiwi; second assessment removed | **Slower and much more expensive** |

All six runs passed their hidden acceptance test with no human stop. `fast` and `standard` are quicker because they run fewer gates, as designed. The `critical` profile did not improve time or Claude cost.

## Before

The skill at `ee1ae4b` had one path for every task:

- Sonnet planned and built, Codex reviewed and ran Kiwi, a second Codex session assessed the Kiwi evidence, and Haiku committed and wrote the PR.
- Up to 10 review rounds.
- No saved run state: an interrupted run had to be reconstructed from the PR.
- No script checked that a gate had run; completion rested on the coordinator's account.
- It named model IDs that are now retired and a `/codex` skill that no longer exists.

## After

- **Profiles.** `fast` runs the repository's mandatory checks. `standard` adds one independent review. `critical` adds an accepted blueprint and Kiwi certification. A risk flag or critical path keeps the run on `critical`.
- **Model routes.** One JSON file maps each role to a harness, model and effort. An unavailable route fails; it is not replaced silently. Claude Code and Codex are configured, and another harness needs a new entry plus a supported event format.
- **Run record.** State lives outside the repository. `init` with the same task ID resumes at the next unfinished stage.
- **Evidence gate.** Check, review and QA results are bound to the source tree, scope and base commit. A change to any of them makes the result stale. `gate` exits 0 only when every gate the profile needs has current evidence.
- **Bounded retries.** Failed fixes move to a stronger model and then block the run.
- **Companion changes.** `critique` keeps its assessment rules in a reference file, and the installer, README and evals cover the new skill.

## Measured

These runs reviewed with Codex `gpt-6.2-sol` (`standard`) and `gpt-6.3-astra` (`critical`) under a cap of 10 review rounds. Afterwards both review routes moved to `gpt-6.1-terra` and the cap to 2. No benchmark has run on the new settings.

| | fast before | fast after | standard before | standard after | critical before | critical after |
| --- | --- | --- | --- | --- | --- | --- |
| Wall-clock | 310 s | 43 s | 408 s | 90 s | 373 s | 989 s |
| Review rounds | 1 | 0 | 1 | 1 | 1 | 1 |
| Claude cost at list price | ≥ $0.23 | $0.14 | ≥ $0.34 | $0.37 | $0.69 | $5.20 |
| Codex tokens, uncached input + output | 197,164 | 0 | ≥ 122,077 | 68,325 | 189,120 | 91,437 |
| Tool calls | ≥ 54 | 12 | ≥ 15 | 21 | ≥ 67 | 158 |
| Hidden test | pass | pass | pass | pass | pass | pass |

Claude cost is computed from transcript usage and the [published per-token prices](https://platform.claude.com/docs/en/about-claude/pricing). Codex cost is not computed, so total cost cannot be compared across the two providers.

### Claude tokens by model

Uncached input / output / cache read / cache write.

| Run | Sonnet 5.6 | Opus 5.6 | Haiku 5.5 |
| --- | --- | --- | --- |
| fast before (coordinator only) | 24 / 6,509 / 385,886 / 32,636 | | |
| fast after | 14 / 2,790 / 200,802 / 20,977 | | 10 / 2,153 / 127,698 / 33,765 |
| standard before (coordinator only) | 32 / 7,570 / 643,690 / 50,707 | | |
| standard after | 24 / 5,985 / 371,608 / 67,731 | | |
| critical before | 36 / 12,918 / 963,949 / 113,032 | | 8 / 1,345 / 276,454 / 61,207 |
| critical after | 134 / 118,898 / 2,734,742 / 424,746 | 40 / 33,713 / 1,611,917 / 203,949 | |

### Why the baseline figures are floors

The old skill started workers with session saving turned off (`claude -p --no-session-persistence`, `codex exec --ephemeral`), so no transcript records them.

- Codex totals were recovered from run logs where the logs print usage. The `standard` baseline still misses its QA child sessions.
- Claude worker usage was recovered only for `critical`, whose workers wrote JSON results. The `fast` and `standard` baselines count the coordinator alone.

## Review rounds and the loop limit

- The benchmarks needed **at most one review round**, before and after. Every review came back clean, so they say nothing about how the loop behaves when a review finds defects.
- The cap is now **2** non-clean review rounds in a row (`max_review_rounds` in `routing.json`): review, one round of fixes, review. If the second review still has findings, the run blocks and asks the user. A clean review resets the count.
- `standard` review fixes therefore stay on Sonnet. A user config that raises the cap to 4 or more brings Opus in after the second non-clean round. `critical` fixes use Opus from the start.
- Both review routes use Codex `gpt-6.1-terra`: medium effort for `standard`, high for `critical` and for challenges to rejected findings. One live call with the review command and output schema succeeded.
- `fast` runs no review.

## Where the critical run spent its time

| Step | Time |
| --- | --- |
| Implementation (Opus) | 28 s |
| Review (Codex `gpt-6.3-astra`) | 66 s |
| Kiwi certification (Opus worker with Sonnet roles) | 841 s |

Within Kiwi, the first summarizer round returned `BLOCKED` because the required security review had not been run. That review took 70 s and the second summarizer round 197 s. The old run's Kiwi stage, on Codex `gpt-6.2-sol`, took about 200 s.

## Expected, not measured

- Resuming an interrupted run should avoid repeating passed stages. Tests cover the behaviour; the saving was not measured.
- Stale-evidence detection and retry escalation are covered by tests, not by a live run that needed them.

## Limitations

- One run per cell, on fixtures of a few files.
- The `fast` candidate ran before the fixes from code review. `standard` and `critical` ran after them.
- The baseline's retired model routes were replaced with current ones so that it could run.
- No run opened a GitHub PR, so publication, review posting and thread handling are unmeasured.
- A Codex-hosted coordinator was not exercised.
- Kiwi browser checks need the user to supply `--mcp-config`, because workers run with `--strict-mcp-config`.
- Approvals and risk flags are recorded as the coordinator reports them.
- The command eval cases were last run before the final wording edits to `SKILL.md`.

## Remaining work

1. Reduce the cost of `critical` certification. Candidates, none yet tested: route `qa` to Sonnet, and name the required review roles in the QA brief so no extra round is needed.
2. Benchmark a fixture with a seeded defect on the current routes to measure review rounds.
3. Make the benchmark collect Claude workers that save no session.
4. Run the GitHub PR path end to end.

## Auto mode: one live run

Measured on 26 December 2026 at commit `1b67633`: `python3 scripts/workflow-bench.py split candidate --coordinator claude-opus-5-6`, one sample. The ticket holds a typo and a money change and names no profile for either; it does call the second a money risk.

| Measure | Result |
| --- | --- |
| Questions or stops | 0 |
| Split chosen by the run | typo: fast; quantity limit: critical |
| Wall clock | 643 s, of which Kiwi 430 s |
| Plan review, code review | Terra, 1 round each, both passed |
| Kiwi verdict on the critical part | CERTIFIED |
| Hidden test with both branches merged | passed |

There is no baseline for this fixture, and the coordinator is Opus where the earlier runs used Sonnet, so the time is not comparable with the tables above.

Commit `2008e77` then made a part keep its assigned criteria and checks, held a chosen profile on rerun and normalised paths. Deterministic tests cover those three; no live run has. Also unmeasured: an auto run that opens GitHub PRs, one that stops with a question, and a split that is undone.

## Scenario evidence and Kiwi on every code change: two live runs

Measured on 26 December 2026 with `python3 scripts/workflow-bench.py <fixture> candidate --coordinator claude-opus-5-6`, one sample each. Standard now also requires Kiwi, and `T report --pr` prints each planned scenario with what Kiwi saw.

| Measure | `standard` | `critical` |
| --- | --- | --- |
| Questions or stops | 0 | 0 |
| Wall clock | 439 s | 575 s |
| Of which Kiwi | 333 s | 421 s |
| Review rounds | 1 | 1 |
| Scenarios certified | 9 of 9 | 5 of 5, four of them from the blueprint |
| Hidden test | passed | passed |

The `standard` run preceded the fixes from code review; the `critical` run used the final code. The `critical` fixture's blueprint was first moved to the current `/blueprint` headings and gained one in-range case. Both runs were local, so neither opened a PR. The CI check was tried separately against real pull requests: it read a passing one and refused a different commit and a missing PR.
