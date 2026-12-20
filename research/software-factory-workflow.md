# Research: packaging a cross-project software factory workflow

Historical research for the retired factory runner. The current workflow is [phoenixtw-task-to-pr](../skills/engineering/phoenixtw-task-to-pr/SKILL.md).

## Recommendation

Use a **Claude Code plugin distributed through a marketplace** as the installable package, with a **user-invocable `/factory` skill** as the entry point and small deterministic scripts for stage bookkeeping and CLI invocation. A standalone custom command is a good prototype but is too thin as the long-term distribution unit. Keep the orchestrator in Claude Code initially because the requested flow is Claude-session-centric; call Codex CLI explicitly for independent review. Do not rely on a prompt alone to create/resume sessions or guarantee stage ordering.

If the workflow must run unattended, reliably start fresh/resumed sessions, enforce gates, and create PRs across providers, graduate the orchestration to a CLI/SDK service. Skills/plugins should then provide the human interface and instructions, not be the workflow engine.

## Why

- Claude Code describes skills as suitable for repeatable on-demand workflows, while plugins package skills, agents, hooks, and MCP servers and can be reused across repositories. This matches a distributable “software factory” better than a lone command. [Claude Code feature overview](https://code.claude.com/docs/en/features-overview)
- Claude Code sessions can be resumed by session ID/CLI flags, and each new session starts without prior conversation history. This supports the requested fresh-session boundaries, but means artifacts and IDs must be passed explicitly. [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- SessionStart hooks fire for startup, resume, compact, and fork, so hooks can load state or validate a handoff. Hooks are lifecycle helpers; they do not by themselves implement the entire branching, retrying, multi-provider workflow. [Hooks reference](https://code.claude.com/docs/en/hooks)
- OpenAI documents skills as reusable workflow folders with optional references, scripts, and assets; skills provide procedure while tools provide controlled actions. Codex skills can therefore package Codex-specific reviewer instructions, but do not replace the Claude-side orchestrator. [OpenAI skills](https://developers.openai.com/plugins/concepts/skills) [Build skills](https://developers.openai.com/plugins/build/skills)
- Codex CLI supports automation-oriented `codex exec`, but the user-provided `$codex` skill specifically says it is read-only and never modifies files. Use that skill for outside review, not implementation, review fixes, or PR creation.

## Suggested package shape

```text
software-factory/
  .claude-plugin/plugin.json
  skills/factory/SKILL.md            # /software-factory:factory <task>
  agents/                             # optional specialist definitions
  scripts/factory                     # deterministic state / CLI wrapper
  templates/                          # blueprint, review, QA handoffs
  README.md
  tests/                              # workflow contract/eval checks
```

Potential workflow artifacts, scoped per run:

```text
.factory/runs/<run-id>/
  blueprint.md
  implementation.md
  review.md
  qa.md
  state.json
```

The skill should direct the model; scripts should own deterministic tasks such as creating run directories, recording session IDs and statuses, validating required artifacts, and launching CLI commands. Model reasoning stays in the agents.

## Recommended stage contract

1. Start a fresh blueprint session; produce acceptance criteria, scope, risks, and verification plan.
2. Start a fresh implementation session; use TDD and simplification; record commit/diff and commands run.
3. Start an independent review session/provider; compare implementation to blueprint and report evidence-backed findings.
4. Resume the implementation session by recorded session ID; address findings and record disposition.
5. Start fresh QA; map every acceptance criterion to observed evidence and report gaps.
6. Create a PR only if the configured quality gates pass. Record PR URL and evidence.

State should be machine-readable and each stage should consume immutable commit/artifact references. If a required gate fails, stop PR creation and leave a resumable failed state; “no human approval” should mean unattended execution through predefined gates, not hiding failures.

## Important design choices

- **Prototype:** a Claude Code skill/command. Fast to iterate, but session orchestration and persistence are mostly instructions.
- **Reusable install:** Claude Code plugin + marketplace. Best fit for installing the same workflow in many projects.
- **Cross-agent portability:** optionally package a parallel Codex skill using the shared Agent Skills format. Keep provider-specific entry points thin and share templates/scripts.
- **Deterministic automation:** add a CLI runner when session creation/resume, retries, model selection, state tracking, and PR gates must work without relying on the model to remember procedure.
- **Project-specific adaptation:** allow a small config file in each repo for base branch, test commands, PR provider, model names, and policy gates. Avoid hardcoding hypothetical model aliases; validate actual CLI identifiers at runtime.
- **Safety boundary:** stage commands that commit, push, open PRs, access secrets, or deploy should be explicit configurable actions. PR creation is requested in the target workflow; merging/deploying are not.

## Suggested rollout

1. Build the plugin and run it manually on a small repo.
2. Add evals for stage ordering, fresh/resumed session handling, missing artifacts, failed review/QA gates, and model/provider unavailability.
3. Move deterministic orchestration into the script only after observing where the prompt-driven version fails.
4. Publish the plugin marketplace and document one install command.

## Sources

- Anthropic, [Claude Code feature overview](https://code.claude.com/docs/en/features-overview)
- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Hooks reference](https://code.claude.com/docs/en/hooks)
- OpenAI, [Skills – Plugins](https://developers.openai.com/plugins/concepts/skills)
- OpenAI, [Build skills](https://developers.openai.com/plugins/build/skills)
- OpenAI, [Iterating Development Workflows with Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex)
