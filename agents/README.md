# Specialist agents

PhoenixTW adapts the specialist review pattern from [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills/tree/57d90c8/agents) (MIT). The Markdown files in this directory are the Claude Code definitions and the source for the Codex, Grok Build, Qwen Code and Pi adapters in the matching subdirectories.

| Agent | Role | Entry point |
| --- | --- | --- |
| `phoenix-code-reviewer` | Release correctness and spec fit | `/ship` |
| `phoenix-security-auditor` | Trust boundaries and release risk | `/ship` or focused review |
| `phoenix-test-engineer` | Test evidence and coverage gaps | `/ship` or focused review |
| `phoenix-accessibility-auditor` | Accessibility evidence and user impact | `/a11y` |
| `phoenix-web-performance-auditor` | Measured or potential web bottlenecks | `/webperf` |
| `phoenix-qa-general` | Acceptance coverage, unit/integration and regression execution | `/qa` |
| `phoenix-qa-automation` | Executable UI/API and public-interface acceptance testing | `/qa` |
| `phoenix-qa-summarizer` | Independent review, rework and certification | `/qa` |

## Installation and invocation

Use the [installation guide](../README.md#installation) for all five harnesses, including the Claude Code and Codex marketplaces.

| Command skill | Required workflow | Specialist agents |
| --- | --- | --- |
| `ship` | `shipping-and-launch` | Code reviewer, security auditor, test engineer |
| `a11y` | `accessibility-engineering` | Accessibility auditor |
| `webperf` | `performance-optimization` | Web performance auditor |
| `qa` / `phoenixtw-task-to-pr` | QA certification, accessibility and performance workflows | General QA, Automation QA, Summarizer; security, accessibility and performance auditors when triggered |

Invoke an installed command using your harness's skill syntax. To request an individual specialist, ask for its full name, for example, `Use phoenix-security-auditor to review the authentication flow`. Claude Code marketplace installs namespace these names as `phoenix-skills:phoenix-security-auditor`.

The command owns the workflow and merges independent findings. The five release/audit agents inspect source and artifacts with read-only instructions and tool restrictions where supported. QA core agents have shell and artifact-writing capabilities within the host's normal permissions. They preserve product source and use isolated fixtures and external evidence directories. Codex agents inherit parent permissions. When named agents or their required tools are unavailable, use the portable prompts in fresh delegated contexts. QA certification requires actual independent roles and evidence; audit commands retain their existing fallback behavior.

The adapters are generated for all five harnesses. Runtime certification requires independent delegation, commands, external artifact access and the relevant interface tools. Check availability at preflight; a missing essential capability blocks certification. A [live QA pilot](../evals/README.md) is separate from the adapter and installer tests. Grok Build, Qwen Code and Pi have adapter/installation coverage; live certification on those harnesses remains unverified.

Run `python3 scripts/sync-agents.py` after editing an agent's Markdown definition. CI checks that every adapter and portable role prompt matches the source. Pi uses the pi-subagents extension.
