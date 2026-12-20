---
name: phoenixtw-task-to-pr
description: Take a task or existing GitHub PR through implementation, iterative review, QA and a merge-ready PR.
disable-model-invocation: true
---

# Task to PR

Accept a ticket, requirement, spec, conversation or open PR. Leave the reviewed PR open for the user to merge. Adapted from [ponytail-task-to-pr](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail-task-to-pr/SKILL.md).

## Model routing

Run from Claude Code with authenticated `claude`, `codex`, `gh` and gstack's `/codex` skill. Resolve PhoenixTW companion skills by qualified name or installed path; read user-invoked companions directly and apply the named steps. Use the [dispatch contract](references/dispatch.md) for every stage.

| Work | Model | Effort |
| --- | --- | --- |
| Plan, implementation, substantive fixes | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | high |
| Code review and QA | Codex Terra (`gpt-6.1-terra`) via `/codex` | medium |
| Mechanical tasks, commit, push, PR writing/publication | Latest Claude Haiku (`haiku`) | high |

## 1. Establish the task

Resolve ticket contents and comments using the configured tracker. For an existing PR, read its body, linked requirements and discussions and resume its branch. With no argument, use the conversation. Dispatch Sonnet to record the acceptance criteria, constraints and checks. Use `/blueprint` for a change that needs a file-level plan and explicit scenarios. Restate the task and proposed checks in a short plan, including authorization to push, open the PR, post reviews, reply and resolve threads. Obtain approval once, unless already granted for this workflow.

**Done when:** the task and publication scope are agreed, requirements are accessible, and the requested model routes are available.

## 2. Isolate the work

Use `/create-worktree` conventions. Reuse an appropriate linked worktree or create a feature branch from the fetched target base. For an existing PR, reuse or check out its actual source branch in an isolated worktree; verify the source repository and push access, including forks. Preserve unrelated local changes and account for any earlier intended task edits. Record the repository, base SHA, worktree, branch and starting head. Keep run notes, task contract and QA artifacts outside committed source.

**Done when:** the correct branch is checked out, the base is pinned, and the task has an isolated clean starting state.

## 3. Implement and open the PR

Dispatch implementation with `/coding-standards`, `/tdd` and `/code-simplification` as applicable. Use `/implement` for its implementation procedure, with commit and independent review deferred to their assigned stages. Use Haiku for bounded mechanical edits (for example documentation typos or formatting); send behavior, architecture and regression fixes to Sonnet. Run the repository's required tests, lint, typechecks and build.

Dispatch Haiku to commit the verified changes, use `/pr` and the repository template for the PR body, push normally and open a PR. Reuse the existing PR on continuation or retry. Initial PR publication may precede review and QA; mark those checks pending and create new PRs as drafts until certified.

**Done when:** mandatory checks pass, the intended diff is committed, and GitHub confirms the PR and its current head SHA.

## 4. Review and repair loop (max 10 rounds)

Resume existing PRs by collecting outstanding feedback and prior decisions first. Continue round numbering from the PR's recorded reviews.

1. Run fresh `/codex review --model gpt-6.1-terra --effort medium` against the full PR diff. Supply the Phoenix `/code-review` Standards and Spec briefs, pinned contract and prior rejected findings with evidence. Require concrete location, trigger, consequence, proposed fix and severity for each finding, or an explicit clean verdict.
2. Publish the review and collect all outstanding feedback using [GitHub review handling](references/github-loop.md).
3. Apply `/critique`'s evidence-based assessment to every claim. Fix every confirmed in-scope issue regardless of severity; reject false positives and intended behavior with concrete evidence. Resolve material ambiguities with the user while continuing independent work. Retain decisions with their source links.
4. Dispatch the assigned implementation model for fixes. Rerun required checks, then have Haiku commit and push, reply to every addressed item and resolve eligible threads. Follow the GitHub handling reference for ordering and concurrency checks.
5. When code review is clean and actionable feedback is accounted for, execute Kiwi `/qa` on the exact head using the [QA dispatch](references/dispatch.md#qa). Correct confirmed QA defects, then repeat review and QA on the new head. Refresh GitHub feedback and head before completing.

**Done when:** the latest fresh review is clean, Kiwi is CERTIFIED on the same head, required checks pass, and all actionable feedback is resolved or answered with evidence. Human threads with rejected claims may remain open for their authors. Stop after round 10 or a genuine blocker and report outstanding work.

## 5. Finish

Have Haiku update the PR with actual verification evidence and mark a newly created draft ready for review only when all gates pass. Leave existing PR readiness as found. Report the PR URL, head SHA, rounds, fixes, rejected findings and reasons, open human threads, QA verdict and evidence path. For an incomplete run, report the failed gate and how to resume the same PR.
