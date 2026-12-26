# Engineering

Skills for daily code work. Run `/setup-phoenixtw-skills` once per repo before first use.

## User-invoked

Reachable only when you type them.

- **[critique](./critique/SKILL.md)**: Assess incoming GitHub feedback, reply to invalid findings, delegate fixes, re-review and push.
- **[ask-matt](./ask-matt/SKILL.md)**: Ask which skill or flow fits your situation. A router over the user-invoked skills in this repo.
- **[correct](./correct/SKILL.md)**: Prevent recurring coding mistakes by changing the repository and verifying the fix against past examples.
- **[create-worktree](./create-worktree/SKILL.md)**: Create a git worktree for a ticket, feature, fix, or branch.
- **[delegate](./delegate/SKILL.md)**: Break work into tasks, dispatch sub-agents, enforce a review loop until quality is met.
- **[drop-worktree](./drop-worktree/SKILL.md)**: Safely remove a git worktree and its branch (checks for open PRs first).
- **[grill-with-docs](./grill-with-docs/SKILL.md)**: Grilling session that also builds your project's domain model, sharpening terminology and updating `CONTEXT.md` and ADRs inline.
- **[improve-codebase-architecture](./improve-codebase-architecture/SKILL.md)**: Scan a codebase for deepening opportunities, present them as a visual HTML report, then grill through whichever one you pick.
- **[refactoring](./refactoring/SKILL.md)**: Suggest the few refactorings that make a planned change easier, then apply the ones you pick in small, test-backed steps. `/blueprint` also loads it.
- **[setup-phoenixtw-skills](./setup-phoenixtw-skills/SKILL.md)**: Configure this repo for the hub skills (issue tracker, triage labels, domain doc layout). Run once per repo.
- **[setup-matt-pocock-skills](./setup-matt-pocock-skills/SKILL.md)**: Matt Pocock's original setup skill (kept as a faithful copy). Prefer `/setup-phoenixtw-skills` for this hub.
- **[to-spec](./to-spec/SKILL.md)**: Turn the current conversation into a spec and publish it to the issue tracker.
- **[to-tickets](./to-tickets/SKILL.md)**: Break any plan, spec, or conversation into tracer-bullet tickets with blocking edges.
- **[phoenixtw-task-to-pr](./phoenixtw-task-to-pr/SKILL.md)**: Turn a task or existing PR into a reviewed, QA-certified PR with Sonnet, Haiku and Codex Terra; `auto` runs it unattended up to merge.
- **[blueprint](./blueprint/SKILL.md)**: Turn a ticket or requirement into a detailed, plan-only implementation blueprint (never commit) for a fresh `/implement` session.
- **[implement](./implement/SKILL.md)**: Build the work described by a spec or set of tickets, driving `/tdd` at pre-agreed seams and closing with `/code-review`.
- **[ship](./ship/SKILL.md)**: Assess release readiness through independent specialist reviews and a rollback plan.
- **[a11y](./a11y/SKILL.md)**: Audit web accessibility with evidence and report remediation.
- **[webperf](./webperf/SKILL.md)**: Audit web performance and distinguish measured bottlenecks from potential issues.
- **[implement-spec](./implement-spec/SKILL.md)**: Implement a whole spec on one integration branch using the ticket dependency graph.
- **[retro](./retro/SKILL.md)**: Design notes for reviewing how to improve an agent's working environment after a session.
- **[triage](./triage/SKILL.md)**: Move issues through a state machine of triage roles.
- **[wayfinder](./wayfinder/SKILL.md)**: Plan a huge chunk of work as a shared map of decision tickets, resolved one at a time.
- **[zoom-out](./zoom-out/SKILL.md)**: Zoom out for a higher-level map of modules and callers in an unfamiliar area.

## Model-invoked

Model- or user-reachable (rich trigger phrasing so the model can reach for them).

- **[caveman](./caveman/SKILL.md)**: Ultra-compressed communication mode. Cuts filler while keeping technical meaning.
- **[go-development](./go-development/SKILL.md)**: Go 1.27 development — context, errors, modernity, testing; drives `/implement` for build work.
- **[coding-standards](./coding-standards/SKILL.md)**: Universal coding standards and patterns for Go, TypeScript, React, and Node.js.
- **[prototype](./prototype/SKILL.md)**: Build a throwaway prototype to answer a design question.
- **[diagnosing-bugs](./diagnosing-bugs/SKILL.md)**: Disciplined diagnosis loop for hard bugs and performance regressions.
- **[research](./research/SKILL.md)**: Investigate a question against high-trust primary sources and capture cited findings as Markdown.
- **[tdd](./tdd/SKILL.md)**: Test-driven development with a red-green-refactor loop.
- **[domain-modeling](./domain-modeling/SKILL.md)**: Build and sharpen a project's domain model via `CONTEXT.md` and ADRs.
- **[context-engineering](./context-engineering/SKILL.md)**: Curate what the agent sees: rules files, specs, source, error output, and context budget. Adapted from Addy Osmani's agent-skills.
- **[codebase-design](./codebase-design/SKILL.md)**: Shared discipline and vocabulary for designing deep modules.
- **[code-review](./code-review/SKILL.md)**: Two-axis review of the diff since a fixed point: Standards and Spec.
- **[pr](./pr/SKILL.md)**: Write PR bodies with a summary from the primary source and before-and-after evidence.
- **[github-review](./github-review/SKILL.md)**: Review a GitHub PR on your behalf and post only critical findings as inline comments (draft first, post on approval).
- **[rebase](./rebase/SKILL.md)**: Rebase the current branch onto `origin/<base>` (usually `main`), then force-with-lease push.
- **[resolving-merge-conflicts](./resolving-merge-conflicts/SKILL.md)**: Resolve an in-progress git merge or rebase conflict hunk by hunk.
- **[wizard](./wizard/SKILL.md)**: Generate an interactive bash wizard for steps only a human can perform.
