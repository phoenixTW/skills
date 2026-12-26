# Auto mode

The run goes from the task to verified PRs with no human input until merge. These rules replace the approval, blueprint and question stops in the skill's steps.

## Authority

The user's word `auto` approves the plan, commits, push, PR and posting the review on the task's own PR. Record it with one `T approve`, adding `--publish` for `push`, `pr`, `review`, `reply` and `resolve` (none for a local run); the script records the approval as `auto`. `reply` and `resolve` cover the threads this run's review posted. Merge, deploy, and replying to or resolving other people's threads stay with the user unless the request included them. Use `--override <profile>` only when the user named that profile, with their words as `--reason`.

This mode leaves Claude Code's permission prompts as they are. Its `auto` [permission mode](https://code.claude.com/docs/en/permission-modes) is a separate setting; without it or allow rules, Claude Code may still ask before commands.

## Triage

Read the ticket, its comments and the code. List the expected files with line counts, the risks as flags, the acceptance criteria and the scenarios. When a file or risk sits between two profiles, choose the safer one. Record each best guess in the scope file's `assumptions` (a list of strings), and make a guess that changes behaviour an acceptance criterion too.

`auto critical <task>`: run the whole task as one run with `T profile ... --override critical --reason "user asked for auto critical"`.

## Split

Split after `T profile` and before `T approve`, only when each part has its own acceptance criteria, shares no file with another, works without the others merged, and the parts land in different profiles. Tests belong to the part they test. Anything a critical part depends on stays in it.

`T split --file <json>`, where every parent criterion and file goes to exactly one part, and every flag to each part it applies to:

```json
{"parts": [
  {"id": "docs", "title": "Fix the quote guide", "requirements": "what and why for this part",
   "acceptance": ["AC1"], "files": ["docs/quote.md"], "cosmetic": true},
  {"id": "limit", "title": "Reject quantity 0", "requirements": "...",
   "acceptance": ["AC2"], "files": ["app/quote.py", "tests/test_quote.py"], "flags": ["money"]}]}
```

Each part receives the scenarios of its criteria and keeps them. The split refuses a parent that already has a blueprint's scenarios, so write blueprints after it, one per critical part.

A refused split means run the task as one run. Otherwise each part is its own run `<parent>-<part>`, with its own id, worktree, branch from the base and PR, and a `scope.json` in its run directory. Run parts in the printed order, lightest first, finishing one before starting the next, each from `T approve` or, when critical, from its blueprint.

Right after each part's implementation, before opening its PR, check the diff for another part's files. When a part turns out to need one, run `T split --undo --reason "<why>"` on the parent and continue it as one task. A part's PR rules the undo out; then stop the part that needs the file, and ask the user to merge that PR and start the remaining work as a new task.

When every part has passed, run `T gate` and `T report` on the parent.

## Critical

1. Read the `blueprint` skill (`<this skill's directory>/../blueprint/SKILL.md`, or wherever that sibling skill is installed) and write the blueprint yourself with its template and scenario rules, adding the scenarios the scope file lacks. Decide open points and record them as assumptions.
2. Save it in the run directory, outside the source tree, and name it as `"blueprint"` in the scope file.
3. `T scope`, then `T review-plan`, then `T approve`.

Fix P0 and P1 findings in the blueprint and repeat from `T scope`. Pass minor findings to the implementer with `--note`.

## Profile must rise

Rerun `T profile`, satisfy the new profile's gates and continue without asking.

## Stops

Exactly four things stop a part:

1. Access, a secret or a tool is missing.
2. A critical part has two materially different valid meanings, and neither the ticket nor the repository settles which.
3. The work would destroy or irreversibly change data, and the ticket does not ask for that.
4. The script blocks the run because retries are spent, or refuses every way forward.

Settle everything else yourself and record the assumption. For a stop, run `T block --reason "<question>"` on that part, continue the other parts, and ask all questions together in the final message. An answer resumes the part through `T unblock --reason`.

## Context

The run records and scope files are the only shared state. After each part it is safe to compact, or to start a new session with the same parent id: `T init` shows each part's next stage.

## Final message

Report each part as the skill's step 7 does, its `Ready to merge` line first. Then the assumptions made. Then the questions, if any.
