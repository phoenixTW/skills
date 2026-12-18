# Specialist agents

PhoenixTW adapts the specialist review pattern from [Addy Osmani's agent-skills](https://github.com/addyosmani/agent-skills/tree/57d90c8/agents) (MIT). The Markdown files in this directory are the Claude Code definitions and the source for the Codex TOML adapters in `codex/`.

| Agent | Role | Entry point |
| --- | --- | --- |
| `phoenix-code-reviewer` | Release correctness and spec fit | `/ship` |
| `phoenix-security-auditor` | Trust boundaries and release risk | `/ship` or focused review |
| `phoenix-test-engineer` | Test evidence and coverage gaps | `/ship` or focused review |
| `phoenix-accessibility-auditor` | Accessibility evidence and user impact | `/a11y` |
| `phoenix-web-performance-auditor` | Measured or potential web bottlenecks | `/webperf` |

The command owns the workflow, collects runtime evidence with available tools and merges independent findings. Agents inspect source and artifacts and return read-only reports. Claude Code uses restricted source-reading tools and Codex uses read-only sandbox mode. The command can perform the review inline in other harnesses.

Run `python3 scripts/sync-agents.py` after editing an agent's Markdown definition. CI checks that the Codex adapters match the source.
