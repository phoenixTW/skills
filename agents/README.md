# Specialist agents

PhoenixTW adapts the specialist review pattern from [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills/tree/57d90c8/agents) (MIT). The Markdown files in this directory are the Claude Code definitions and the source for the Codex, Grok Build, Qwen Code and Pi adapters in the matching subdirectories.

| Agent | Role | Entry point |
| --- | --- | --- |
| `phoenix-code-reviewer` | Release correctness and spec fit | `/ship` |
| `phoenix-security-auditor` | Trust boundaries and release risk | `/ship` or focused review |
| `phoenix-test-engineer` | Test evidence and coverage gaps | `/ship` or focused review |
| `phoenix-accessibility-auditor` | Accessibility evidence and user impact | `/a11y` |
| `phoenix-web-performance-auditor` | Measured or potential web bottlenecks | `/webperf` |

## Installation and invocation

Use the [installation guide](../README.md#installation) for all five harnesses, including the Claude Code and Codex marketplaces.

| Command skill | Required workflow | Specialist agents |
| --- | --- | --- |
| `ship` | `shipping-and-launch` | Code reviewer, security auditor, test engineer |
| `a11y` | `accessibility-engineering` | Accessibility auditor |
| `webperf` | `performance-optimization` | Web performance auditor |

Invoke an installed command using your harness's skill syntax. To request an individual specialist, ask for its full name, for example, `Use phoenix-security-auditor to review the authentication flow`. Claude Code marketplace installs namespace these names as `phoenix-skills:phoenix-security-auditor`.

The command owns the workflow, collects runtime evidence with available tools and merges independent findings. Agents inspect source and artifacts and return read-only reports. Claude Code, Grok Build, Qwen Code and Pi adapters restrict tools to source reading and search. Codex agents inherit the parent session permissions and their instructions require read-only review. Set the parent sandbox to read-only when enforcing that boundary. When named agents are unavailable, the commands carry generated role prompts for independent delegation or inline review.

Run `python3 scripts/sync-agents.py` after editing an agent's Markdown definition. CI checks that every adapter and portable role prompt matches the source. Pi uses the pi-subagents extension.
