---
name: phoenixtw-task-to-pr
description: Take a task or existing GitHub PR to a verified, merge-ready PR under a risk-based profile, resumable from a run record.
disable-model-invocation: true
---

# Task to PR

One run takes one task in one repository to a PR left open for the user to merge; a split auto run leaves one PR per part. Adapted from [ponytail-task-to-pr](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail-task-to-pr/SKILL.md).

You coordinate: plan, run the script, commit, publish and decide. Fresh model workers write code, review and certify.

`T` means `python3 <this skill's directory>/scripts/task_state.py <command> --task <id> --repo <repository>`. Use the ticket id, `pr-<number>` or a short slug as the id. Every claim that something passed quotes `T` output.

## Invocation

| Form | Run |
| --- | --- |
| `<task>` | the steps below, stopping for approval |
| `auto <task>` | `T init --auto`, then read [auto mode](references/auto.md): it replaces the approval, blueprint and question stops below |
| `auto critical <task>` | the same, at critical |

## 0. Resume first

Run `T init --title "<title>"` (add `--local` when the user wants no publication; for an existing PR add `--base-ref <remote>/<base>`, and `--push-remote` when its branch lives on a fork), then `T status`. A resumed run continues at `next`; passed stages stay passed. Read the [execution contract](references/execution-contract.md) when a stage shows `stale` or `failed`, the run is blocked, or a command refuses.

After a context reset, the record, the repository and the approved documents are the sources of truth: follow `context-engineering`'s restartable session boundaries.

## 1. Establish the task

Read the ticket and its comments, or the PR body, linked requirements and discussion, or the conversation. Find the repository's mandatory checks in its instructions and CI. Write a scope file outside the source tree:

```json
{"requirements": "what and why", "acceptance": ["observable outcome"], "constraints": ["..."],
 "seams": ["public interface the tests go through"], "checks": ["every mandatory command"],
 "context_refs": [{"path": "src/x.py", "why": "owns the rule"}],
 "scenarios": [{"kind": "happy", "when": "quantity is 2", "expect": "returns the total for 2", "criteria": ["AC1"]}]}
```

`scenarios` are the `happy`, `edge` and `failure` cases a user would want proven; each names the criteria it covers by position (`AC1` is the first), and together they cover every criterion. For critical they come from the blueprint: add only what it lacks. Add `"blueprint": "<path>"` for an accepted blueprint. Reference documents by path.

Run `T scope --file <file>`, then `T profile --change <path>:<expected lines>` for each expected file. Declare every risk that applies with `--flag`: `auth`, `money`, `personal-data`, `secrets`, `data-migration`, `public-api`, `cross-service`, `concurrency`, `infra`. Add `--cosmetic` when every file is a document and behaviour is unchanged. Any change to code or configuration, a typo included, runs Kiwi.

| Profile | Gates |
| --- | --- |
| fast (documents only) | mandatory checks |
| standard | checks, independent review, Kiwi certification |
| critical | blueprint (user-accepted; plan-reviewed in auto), checks, review, Kiwi certification |

The user may raise the profile with `--override <profile> --reason "<their reason>"`, or lower it while no critical signal stands. With a flag or critical path present the run stays critical; offer no lower profile.

For critical without an accepted blueprint, stop and ask the user to run `/blueprint`, then record its path in the scope file. A task spanning repositories takes one run each, flagged `cross-service`.

Present one short plan: profile with its signals, acceptance criteria, scenarios, checks, test seams, publication actions (`push`, `pr`, `review`, `reply`, `resolve`), and that implementers get a shell inside the worktree. Obtain approval once, then record it in a single `T approve`, repeating `--publish <action>` for each approved action. Merging and deploying stay with the user.

**Done when:** `T status` shows `plan: done`.

## 2. Isolate the work

Follow `create-worktree` conventions: reuse a suitable linked worktree or branch from the fetched base. For an existing PR, use its real source branch and confirm push access, forks included. Then `T workspace --path <worktree>`.

For a PR that already has commits, run `T adopt` once, and record each unanswered comment with `T finding --add "<claim and link>"`.

**Done when:** `T status` shows `isolate: done`.

## 3. Implement

Run `T dispatch --role implement`; use `--role mechanical` for document, typo and formatting edits below critical. `implement: uncommitted` means a worker's changes await your inspection and commit, not another dispatch. Routes, long runs and failures: [dispatch](references/dispatch.md). Inspect the diff against the plan, then commit it in the repository's commit style.

**Done when:** `T status` shows `implement: done`.

## 4. Verify and publish

On a clean committed head, run `T verify` and, for standard and critical, `T dispatch --role review` at the same time.

Once checks pass, push and open or reuse the PR using `pr` and the repository template, as a draft until the gate passes, with `T report --pr` output in its body. Record it with `T pr --number <n> --url <url> --head <headRefOid from gh pr view>`, then post the review following [GitHub review handling](references/github-loop.md). Local runs skip publication.

**Done when:** `checks` and `review` have results for the current head, and `publish` is `done` unless the run is local.

## 5. Repair

Assess every open finding with `critique`'s `references/assessment.md`:

- Wrong: `T finding --finding <id> --status rejected --evidence "<test, line or requirement>"`. For P0 and P1 also run `T dispatch --role review --challenge <id>`.
- Right: `T dispatch --role implement --fixes <checks|review|qa|feedback>`, commit, `T finding --finding <id> --status fixed --evidence "<commit and proof>"`, then repeat step 4.

The script picks the stronger model and then blocks the run as attempts fail. Report a blocker to the user; `T unblock --reason` records their decision to continue. Raise material ambiguities while independent work continues.

**Done when:** `checks` and `review` are `done` on the current head and no finding is open.

## 6. Certify (standard and critical)

Run `T dispatch --role qa`, then `T qa`. A `FAILED` verdict returns to step 5 with `--fixes qa`. For `BLOCKED`, supply the missing prerequisite or `T block --reason` and report it.

**Done when:** `T qa` prints `Kiwi verdict: CERTIFIED` for the current head.

## 7. Finish

For a published run, refresh PR feedback and wait for CI: run `gh pr checks <n> --watch` in the background for at most 30 minutes. When the repository has PR workflows and no check shows yet, look again for two minutes before accepting that none will run. Then, local runs included, run `T gate`. Only exit 0 completes the run; each line it prints names what is left, and `profile must rise` returns to step 1.

Whatever the exit, replace the PR body's text between the `phoenixtw-verification` markers with fresh `T report --pr` output, unedited; append it when the body has no markers. Mark a PR you created ready on exit 0. Otherwise it stays a draft showing `Ready to merge: NO`.

Open the final report with `Ready to merge: YES` or `NO` and the scenario count, both as `T report --pr` prints them. Then give the PR URL, head, profile, result label, review rounds, fixes, rejected findings and open human threads. For an incomplete run, add the gate lines and that the same task id resumes it.

Between steps, report gates, blockers and decisions.
