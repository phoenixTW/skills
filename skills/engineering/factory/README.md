# Software factory

An unattended, multi-provider software development workflow distributed with the PhoenixTW skills plugin. The runner creates a dedicated branch/worktree at a pinned base commit, produces a blueprint and advances through the following stages.

| Stage | Model | Session |
| --- | --- | --- |
| Blueprint | Claude Opus 5.5 / medium | Fresh |
| Implementation | Claude Sonnet 5.5 / high | Fresh, TDD then Code Simplification |
| Code review | GPT-6.2 Sol / medium | Fresh Codex |
| Review fixes | Claude Sonnet 5.5 / high | Explicitly compact and resume implementation session |
| QA | GPT-6.1 Terra / high | Fresh Codex coordinating independent Kiwi QA roles |
| PR | GPT-6 Luna / low | Fresh Codex drafts body, runner pushes and opens PR |

## Install and use

In Claude Code, install the existing marketplace plugin once for your user account:

```text
/plugin marketplace add phoenixTW/skills
/plugin install phoenix-skills@phoenix-skills
```

For testing a local checkout before publishing, start Claude Code from a trusted target repository with `claude --plugin-dir /absolute/path/to/skills-repository`.

Then run:

```text
/phoenix-skills:factory Add CSV export for the invoices list, including empty and failure cases.
```

The unified installer also supports `--skill factory --agent claude-code` and installs its companion skills. Alternatively, use the Vercel skills CLI to install the factory and its companion skills globally:

```bash
npx skills add phoenixTW/skills \
  --skill factory blueprint coding-standards tdd refactoring codebase-design \
  code-simplification code-review qa pr accessibility-engineering performance-optimization \
  -a claude-code -g -y
```

Omit `-g` to install in the current project. With either skill installer, invoke `/factory`. The factory itself works from any terminal or agent with the CLI prerequisites. Use a spec file for longer requirements:

```bash
uv run --script /absolute/path/to/factory/scripts/factory.py start --task-file ./requirements.md
uv run --script /absolute/path/to/factory/scripts/factory.py start --local --task 'Add a health endpoint'
```

The local option performs planning, implementation, review, fixes and QA, then prepares the PR text without pushing or opening a PR. It starts from current HEAD unless `base_branch` is set. The normal mode fetches the configured/default branch from GitHub `origin` and creates a new remote branch only after QA passes. The factory uses the initial committed base. Reconcile local configuration or uncommitted source with that base before running if the task depends on it.

## Prerequisites

- macOS or Linux, Git, Python 3.10+ and `uv` (resolves the runner's declared JSON Schema dependency). Alternatively use a Python environment with `jsonschema[format-nongpl]>=4.23,<5` and execute `python3` directly.
- Authenticated Claude Code and Codex CLI, with access to the pinned models. Claude Code 2.1.353 and Codex CLI 0.178.0 were used to check the available flags. No live model entitlement probe is performed during startup; an unavailable model stops its stage.
- Authenticated `gh`, a GitHub origin and push rights for publication. Private GitHub issue references require `gh issue view` access or an installed tracker connector. For non-GitHub repositories use `--local` and provide the requirement text or file.
- Project dependencies, QA environment and tools must be reproducible in a new worktree. Project-specific environment setup, external services, and browser tooling remain the responsibility of the repository/environment. Missing access blocks the stage.

## Project configuration

Optionally create `.factory.json` in the target repository root. All fields are optional. Model overrides are stage-specific pairs of exact CLI model ID and effort. Review fixes always use the implementation model and session.

```json
{
  "base_branch": "main",
  "timeout_seconds": 3600,
  "claude_permission_mode": "auto",
  "models": {
    "blueprint": ["claude-opus-5-5", "medium"],
    "implementation": ["claude-sonnet-5-5", "high"],
    "review": ["gpt-6.2-sol", "medium"],
    "qa": ["gpt-6.1-terra", "high"],
    "pr": ["gpt-6-luna", "low"]
  },
  "checks": [["npm", "test"], ["npm", "run", "typecheck"]]
}
```

The config and companion skill files are snapshotted at startup. Stage prompts include the exact skill instructions and point to retained references, so sessions can run independently of the installed plugin location. The runner executes configured checks itself after Terra's scenario verification. Arguments are passed as argv, so use an explicit shell only if the project requires shell syntax. Claude uses the selected permission mode with unattended permission prompts disabled. Auto mode is the default; a denied mandatory operation blocks the stage. Use trusted repositories and existing tool permissions. A worktree isolates source changes but is not a security sandbox. Codex uses read-only mode for review and PR drafting, workspace-write for QA (with an external writable evidence directory). Source checks cover tracked and nonignored untracked files. Ignored runtime outputs may be created by QA. No deployments or merges are part of this workflow.

## Artifacts and recovery

The runner prints a run directory below `${XDG_STATE_HOME:-~/.local/state}/phoenix-factory/`. It includes `state.json`, the immutable `BLUEPRINT.md` and scenario inventory, stage output JSON and CLI logs, the worktree, QA plan/report/execution evidence, and PR text. Kiwi retains `qa-review-input.json`, `qa-review.json` and `qa-team.json` in the QA artifact directory. Artifacts live outside the tracked source. Logs may contain repository content and tool output, so retain them locally and review them before sharing.

```bash
uv run --script /absolute/path/to/factory/scripts/factory.py status /path/to/run
uv run --script /absolute/path/to/factory/scripts/factory.py resume /path/to/run
uv run --script /absolute/path/to/factory/scripts/factory.py resume /path/to/run --repair-qa
```

Normal resume retries the first incomplete stage, retaining completed stage outputs and session IDs. If Kiwi returns BLOCKED, address the missing prerequisite and resume; use the QA repair path for confirmed application defects. Fixes always compact/resume the original implementation session. Use `--repair-qa` after a failed QA report identifies application defects. It archives the failed evidence, resumes Sonnet to fix defects, and starts fresh QA. If an agent unexpectedly commits, changes branch, or modifies source during a read-only stage, restore the recorded candidate and inspect any modifications before resuming. Unexpected handoff changes also block progress. A completed local run retains its branch/worktree. Remove the worktree with `git worktree remove /path/to/run/worktree` when no longer needed.

## Publication gates

The runner requires a nonempty blueprint scenario inventory, a nonempty committed implementation, a complete independent review, dispositions for every finding (critical/high findings must be fixed), and a fresh QA report at the final candidate. The QA JSON must conform to the existing QA skill schema, cover every blueprint scenario with successful checks, link hashed retained artifacts and match tool executions recorded in the Codex transcript. When a shell check was run inside a wrapper, the runner replays its reported invocation through the Codex `:workspace` sandbox in the worktree or QA directory and retains its own exit-status evidence. MCP checks require matching transcript evidence. Configured commands additionally execute directly. These checks establish consistency and execution evidence. New QA snapshots additionally require Kiwi’s independent review and team artifacts, distinct native Codex child thread IDs observed in the CLI transcript, accepted core and required specialist reviews, and an exact match between the reviewed draft and final report. Older snapshotted runs retain their original gate. The independent QA reviewers judge assertion adequacy, observed behavior and risk routing; the deterministic verifier checks report and delegation consistency. The runner verifies prior handoff hashes and the candidate before publication. It checks for an existing matching PR on retry and never force-pushes.

## CLI references

- [Claude Code headless mode](https://code.claude.com/docs/en/headless), [model configuration](https://code.claude.com/docs/en/model-config), [slash commands and compaction](https://code.claude.com/docs/en/agent-sdk/slash-commands), [CLI reference](https://code.claude.com/docs/en/cli-reference)
- [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive), [OpenAI model IDs](https://developers.openai.com/api/docs/models)
- [GitHub CLI PR creation](https://cli.github.com/manual/gh_pr_create)

The real provider calls and actual PR publication are separate from the runner's automated contract tests. Use `--local` for a first end-to-end provider run on a small trusted project.
