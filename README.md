# PhoenixTW Skills

Personal skills hub for day-to-day agent work. It combines Phoenix-custom skills with local copies of [Matt Pocock's skills](https://github.com/mattpocock/skills), organized into installable buckets.

This repo is **not** an official release of Matt's skills, and it is **not** a drop-in replacement for installing from [`mattpocock/skills`](https://github.com/mattpocock/skills) or the Claude Code plugin `mattpocock-skills`. Prefer upstream if you want his managed updates. Prefer this hub if you want a single local set that includes Phoenix customs and curated copies.

## Attribution

A large part of this hub is copied from Matt Pocock's [skills](https://github.com/mattpocock/skills) collection (MIT). Those skills remain his work. This hub maintains local copies that can evolve independently.

- Upstream: [github.com/mattpocock/skills](https://github.com/mattpocock/skills)
- Site / newsletter: [aihero.dev](https://www.aihero.dev/s/skills-newsletter)
- Install upstream (optional): `npx skills@latest add mattpocock/skills` or `claude plugins install mattpocock-skills`

`context-engineering` is copied from Addy Osmani's [agent-skills](https://github.com/addyosmani/agent-skills) (MIT, Copyright (c) 2025 Addy Osmani).

`accessibility-engineering` and the skill eval approach are adapted from the same collection.

The `/ship`, `/a11y`, and `/webperf` command patterns and specialist [agents](agents/README.md) are adapted from Addy Osmani's collection as well.

Ayoub Ghriss authored [i-have-adhd](https://github.com/ayghri/i-have-adhd). See the [local copy's upstream reference](skills/productivity/i-have-adhd/UPSTREAM.md) for the source revision and license.

Phoenix-authored skills in this hub include (among others) `delegate`, `caveman`, `coding-standards`, `blueprint`, `create-worktree`, `drop-worktree`, `zoom-out`, and `setup-phoenixtw-skills`.

The verification, arena, decision-log and prose-evaluation skills, and the incident response workflow, are adapted from Lauren Tan's [PStack](https://github.com/cursor/plugins/tree/67f6abcbeaa4b549c30f7fd7074424b3f747dcab/pstack) (MIT). Each adapted skill retains its upstream attribution and license.

When you change a skill that originated upstream, treat upstream as the reference and keep attribution intact.

## Installation

### Unified CLI

Install all active skills, including Kiwi QA and the three audit commands, with their specialist agents for Claude Code, Codex, Grok Build, Qwen Code or Pi. You can select multiple harnesses in the same installation.

The CLI requires Node.js with npm and `npx`, and Bash. Direct GitHub installs also require Git. Install your chosen harnesses before using their skills. Pi must be on your `PATH` to install its [pi-subagents extension](https://github.com/nicobailon/pi-subagents).

#### Option 1 — Direct from GitHub (recommended for a new machine)

No GitHub Packages account or npm registry setup is required for this public repository.

```bash
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills
```

This opens the agent selection menu and installs the current version from the repository's default branch.

#### Option 2 — GitHub npm registry (published releases)

The package `@phoenixtw/skills` is published to [GitHub Packages](https://github.com/users/phoenixTW/packages/npm/package/skills). GitHub requires authentication even for public npm packages.

1. Configure npm on each machine to resolve the PhoenixTW scope through GitHub Packages.

   ```bash
   npm config set @phoenixtw:registry https://npm.pkg.github.com
   ```

2. Create a [classic GitHub personal access token](https://github.com/settings/tokens) with the `read:packages` scope. Log in using your GitHub username and the token as the password.

   ```bash
   npm login --scope=@phoenixtw --auth-type=legacy --registry=https://npm.pkg.github.com
   ```

3. Verify the registry mapping and package access before installing.

   ```bash
   npm config get @phoenixtw:registry
   npm view @phoenixtw/skills version
   ```

   The first command should print `https://npm.pkg.github.com` and the second should print the published version.

4. Start the interactive installer.

   ```bash
   npx --yes @phoenixtw/skills@latest
   ```

For details about authentication, see [GitHub's npm registry guide](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-npm-registry).

#### Select your agents

Both installation options display the same prompt when `--agent` is omitted.

```text
Select your agent(s)
  1) Claude Code
  2) Codex
  3) Grok Build
  4) Qwen Code
  5) Pi
  a) All agents
  q) Cancel

Enter one or more choices (e.g. 1,2):
```

Enter `1,2` to install for Claude Code and Codex, or `a` for every harness. Installation starts immediately for the selected harnesses. By default, the installer includes all active skills, commands and specialist agents.

#### Install specific skills or harnesses

Use `--skill` to select specific skills and `--agent` to select harnesses without the interactive agent prompt. Both flags can be repeated. Selecting an audit command, Kiwi QA or `phoenixtw-task-to-pr` includes its workflow dependencies and specialist agents.

For direct GitHub installation:

```bash
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills --skill ship
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills --all --agent claude-code --agent codex
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills --all \
  --agent claude-code --agent codex --agent grok-build --agent qwen-code --agent pi
```

For GitHub Packages, after completing Option 2's setup:

```bash
npx --yes @phoenixtw/skills@latest --skill ship
npx --yes @phoenixtw/skills@latest --all --agent claude-code --agent codex
npx --yes @phoenixtw/skills@latest --all \
  --agent claude-code --agent codex --agent grok-build --agent qwen-code --agent pi
```

The final command in each group installs all five harnesses without a prompt. Use `--interactive` for the custom-path and skill selection menu.

#### Install from an existing checkout

From the repository root, run one of these commands depending on how much you want to install.

```bash
bash install.sh
bash install.sh --all --agent claude-code --agent codex
bash install.sh --skill ship --skill a11y --agent grok-build --agent qwen-code
bash install.sh --interactive
```

#### Troubleshooting npm installation

| Error | Resolution |
| --- | --- |
| `E404` from `registry.npmjs.org/@phoenixtw%2fskills` | Configure the scope using `npm config set @phoenixtw:registry https://npm.pkg.github.com`, then complete the GitHub Packages login steps. |
| Authentication or permission error from `npm.pkg.github.com` | Renew the classic personal access token with `read:packages` and repeat the scoped login. |
| You do not have a GitHub Packages token | Use the direct GitHub command in Option 1. |

#### Installation locations

Selecting Pi with an audit command, QA or `phoenixtw-task-to-pr` also installs `pi-subagents` through Pi's package manager if it is missing.

| Harness | Skills directory | Specialist agents | Example invocation |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills/` | `~/.claude/agents/` | `/ship` |
| Codex | `~/.agents/skills/` | `~/.codex/agents/` | `$ship` |
| Grok Build | `~/.grok/skills/` | `~/.grok/agents/` | `/skills ship` |
| Qwen Code | `~/.qwen/skills/` | `~/.qwen/agents/` | `/ship` |
| Pi | `~/.pi/agent/skills/` | `~/.pi/agent/agents/` | `/skill:ship` |

Restart the harness after installation. Rerun the same command to update. The installer preserves conflicting custom audit commands, unrelated QA skills and agent definitions, and reports conflicts.

### Native Claude Code plugin

Inside Claude Code:

```text
/plugin marketplace add phoenixTW/skills
/plugin install phoenix-skills@phoenix-skills
```

This installs the active skill catalog, all three audit commands and eight named specialists as a single plugin. Invoke commands using `/phoenix-skills:ship`, `/phoenix-skills:a11y`, `/phoenix-skills:webperf` or `/phoenix-skills:qa`. Claude Code prefixes plugin agents with `phoenix-skills:`.

From the terminal, use:

```bash
claude plugin marketplace add phoenixTW/skills
claude plugin install phoenix-skills@phoenix-skills
```

### Vercel skills CLI

Install standalone skills directly from the public GitHub repository:

```bash
npx skills add phoenixTW/skills --list
npx skills add phoenixTW/skills --skill blueprint -a claude-code -g -y
```

Use the native plugin or unified installer for specialist agent definitions and automatic companion skill selection.

### Kiwi QA certification

Use `/phoenix-skills:qa` or your harness's QA skill picker to certify a task, feature, bug fix or release candidate from requirements, scenarios or video. Install Kiwi and its dependencies with the unified CLI:

```bash
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills --skill qa --agent claude-code --agent codex
```

For example, invoke `/phoenix-skills:qa Verify invoice CSV export against the acceptance criteria in requirements.md. Include empty results and failed downloads.` Three independent core agents and risk-triggered specialist reviews provide a CERTIFIED, FAILED or BLOCKED verdict with retained evidence and ordered remediation. Skill-only installs include portable role prompts and require a harness capable of independent delegation. See the [QA skill](skills/in-progress/qa/SKILL.md), [agent catalog](agents/README.md), [pilot results](evals/README.md#kiwi-live-qa-pilot) and [implementation plan and research](research/kiwi-qa-plan.md).

### Task to PR

Use `/phoenix-skills:phoenixtw-task-to-pr <task or PR URL>` in Claude Code. The workflow picks a profile from the change's size and risk, works in an isolated branch and leaves the verified PR open for you to merge:

| Profile | Gates |
| --- | --- |
| Fast (documents only; behaviour unchanged) | the repository's mandatory checks |
| Standard | checks, an independent review and Kiwi QA certification |
| Critical | your accepted blueprint (in auto, a written and reviewed one), checks, review and Kiwi QA certification |

The PR body lists the planned happy, edge and failure scenarios, what Kiwi saw for each at the current commit, and whether the PR is ready to merge. The script writes that section from recorded evidence.

`/phoenix-skills:phoenixtw-task-to-pr auto <task>` runs without approval stops and leaves merge and deploy to you; the workflow writes any critical blueprint itself and has it reviewed. A task with independent parts in different profiles is split into one PR per part. It stops to ask only for missing access, an unsettled meaning in critical work, unrequested data destruction, spent retries or a run the script cannot move forward ([auto mode](skills/engineering/phoenixtw-task-to-pr/references/auto.md)).

Progress is kept in a run record outside the repository, so a run resumes by task id without repeating stages whose evidence still holds. Install the companion skills and QA agents for both providers:

```bash
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills --skill phoenixtw-task-to-pr --agent claude-code --agent codex
```

With the unified installer, invoke `/phoenixtw-task-to-pr`. The workflow requires Python 3.10+ and authenticated Claude Code, Codex and GitHub CLIs. See the [skill](skills/engineering/phoenixtw-task-to-pr/SKILL.md), [model routes](skills/engineering/phoenixtw-task-to-pr/references/dispatch.md), [execution contract](skills/engineering/phoenixtw-task-to-pr/references/execution-contract.md) and [measured comparison](research/task-to-pr-optimization.md). A [TOML command](commands/phoenixtw-task-to-pr.toml) is also supplied for hosts that support that format.

### Native Codex plugin

```bash
codex plugin marketplace add phoenixTW/skills
codex plugin add phoenix-skills@phoenix-skills
```

The plugin provides the same catalog and commands, including self-contained specialist role prompts. Select `phoenix-skills:ship`, `phoenix-skills:a11y`, `phoenix-skills:webperf` or `phoenix-skills:qa` in the skill picker. Codex plugins currently load skills, but custom named TOML agents are discovered from user/project agent directories. Plugin-only installs can still delegate reviews using the role prompts supplied in each command. For named native agents, use the unified CLI installer.

### Portable skills CLI

```bash
npx skills add phoenixTW/skills -g
```

This distributes Agent Skills, including the command skills and their portable specialist prompts. Use `--list` to browse the available skills and select the active catalog. The repository also contains archived and miscellaneous skills. When installing only audit commands or QA, include their corresponding workflows in the [agent catalog](agents/README.md). Use the unified CLI to install named specialist agents and their dependencies automatically.

### Configure a project

Run the `setup-phoenixtw-skills` skill once per target repo. It configures the issue tracker, triage label vocabulary and documentation location. Use this hub's setup skill with this collection.

Maintainers linking promoted skills into local harness dirs:

```bash
bash scripts/link-skills.sh
```

Run `python3 scripts/skill_evals.py check` to validate the skill catalog and eval inputs. See the [eval guide](evals/README.md) for behavior checks and the [agent catalog](agents/README.md) for specialist roles and maintenance instructions.

### Publishing updates

The scoped npm package is published to GitHub Packages by the [publish workflow](.github/workflows/publish-package.yml). Bump the package version for a new release and update the plugin manifest versions when shipping the same release through both marketplaces. Run the workflow from GitHub Actions or with `gh workflow run publish-package.yml --ref main`. The workflow uses the repository's `GITHUB_TOKEN` and validates the package before publishing.

## Buckets

| Bucket                                                  | Role                     | Installed?                 |
| ------------------------------------------------------- | ------------------------ | -------------------------- |
| [`skills/engineering/`](skills/engineering/README.md)   | Daily code work          | yes                        |
| [`skills/productivity/`](skills/productivity/README.md) | Daily non-code workflow  | yes                        |
| [`skills/in-progress/`](skills/in-progress/README.md)   | Beta / feedback          | yes                        |
| [`skills/misc/`](skills/misc/README.md)                 | Rarely used              | **no**                     |
| [`skills/deprecated/`](skills/deprecated/README.md)     | Retired reference copies | **no**                     |

The unified installer, native marketplace plugins, and `scripts/link-skills.sh` skip `deprecated/` and `misc/`.

## Reference

### Engineering

See [Engineering Skills](skills/engineering/README.md) for the full list. Highlights:

- **[grill-with-docs](skills/engineering/grill-with-docs/SKILL.md)** - Grill a plan while updating domain docs.
- **[tdd](skills/engineering/tdd/SKILL.md)** - Test-driven development, red-green-refactor.
- **[diagnosing-bugs](skills/engineering/diagnosing-bugs/SKILL.md)** - Disciplined diagnosis loop.
- **[code-review](skills/engineering/code-review/SKILL.md)** - Standards + Spec review since a fixed point.
- **[to-spec](skills/engineering/to-spec/SKILL.md)** / **[to-tickets](skills/engineering/to-tickets/SKILL.md)** - Spec then tracer-bullet tickets.
- **[blueprint](skills/engineering/blueprint/SKILL.md)** - Plan-only implementation blueprint for a fresh `/implement` session.
- **[delegate](skills/engineering/delegate/SKILL.md)** - Sub-agent driven development (Phoenix).
- **[create-worktree](skills/engineering/create-worktree/SKILL.md)** / **[drop-worktree](skills/engineering/drop-worktree/SKILL.md)** - Parallel branch worktrees (Phoenix).
- **[setup-phoenixtw-skills](skills/engineering/setup-phoenixtw-skills/SKILL.md)** - One-time per-repo hub setup.

### Productivity

See [Productivity Skills](skills/productivity/README.md). Highlights:

- **[grill-me](skills/productivity/grill-me/SKILL.md)** / **[grilling](skills/productivity/grilling/SKILL.md)** - Relentless design interview.
- **[handoff](skills/productivity/handoff/SKILL.md)** - Compact a conversation for another agent.

### In progress / misc / deprecated

- [In progress](skills/in-progress/README.md) - beta skills, linked locally.
- [Misc](skills/misc/README.md) - rarely used; not installed.
- [Deprecated](skills/deprecated/README.md) - retired Phoenix forks kept for reference only.

## Incident automation

The experimental [`incident-response`](skills/in-progress/incident-response/SKILL.md) command accepts a normalized incident and trusted project-local routing configuration. It uses the existing diagnosis, testing, review and blast-radius skills to prepare a verified product fix, plus a postmortem in a separately configured wiki repository. A monitoring integration or agent runner can supply the inputs using the [integration contract](skills/in-progress/incident-response/references/integration.md).

Install just this command and its workflow dependencies with `--skill incident-response` in the unified installer. The integration contract includes fictional sample input and configuration. Actual repository routes, credentials, provider adapters and publication authorization belong in the runner deployment.

## Typical flow

```
1. Align on the plan
   /grill-me  or  /grill-with-docs

2. Document requirements
   /to-spec

3. Break into implementable pieces
   /to-tickets

4. Detail the next piece (plan only)
   /blueprint

5. Pick a piece and work on it
   /create-worktree
   /tdd
   /implement

   OR delegate the whole plan
   /delegate

6. Debug when things break
   /diagnosing-bugs

7. Review and verify
   /code-review
   /qa

8. Clean up
   /drop-worktree
```

## License

MIT.

- Phoenix-authored material: Copyright (c) 2026 Kaustav Chakraborty (see [`LICENSE`](LICENSE)).
- Skills copied from [mattpocock/skills](https://github.com/mattpocock/skills): Copyright (c) 2026 Matt Pocock, MIT, with attribution above.
- `context-engineering` is copied from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills): Copyright (c) 2025 Addy Osmani, MIT.
- `i-have-adhd` is Copyright (c) 2026 Ayoub Ghriss, [MIT](skills/productivity/i-have-adhd/LICENSE).
