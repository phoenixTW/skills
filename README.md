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

When you change a skill that originated upstream, treat upstream as the reference and keep attribution intact.

## Installation

### Unified CLI

Install all active skills, the three audit commands and their specialist agents for any combination of supported harnesses.

#### GitHub Packages (authenticated)

On each machine, configure the `@phoenixtw` scope and log in using your GitHub username and a classic personal access token with `read:packages` as the password. GitHub Packages requires authentication even for public npm packages.

```bash
npm config set @phoenixtw:registry https://npm.pkg.github.com
npm login --scope=@phoenixtw --auth-type=legacy --registry=https://npm.pkg.github.com
```

Verify the registry and package access:

```bash
npm config get @phoenixtw:registry
npm view @phoenixtw/skills version
```

The first command should print `https://npm.pkg.github.com`. An `E404` referencing `registry.npmjs.org/@phoenixtw%2fskills` means the scope is using the default npm registry. Repeat the configuration above or use the direct GitHub installation below.

Run the interactive installer:

```bash
npx --yes @phoenixtw/skills
```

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

Enter `1,2` to install for Claude Code and Codex, or `a` for every harness. Installation starts immediately for your selections. The default installs all active skills, commands and specialist agents. Use `--skill ship` to select a specific skill before choosing harnesses.

Install for all five harnesses without a prompt:

```bash
npx --yes @phoenixtw/skills --all --agent claude-code --agent codex \
  --agent grok-build --agent qwen-code --agent pi
```

#### Direct GitHub installation (no package-registry login)

Run the same interactive installer directly from the public repository:

```bash
npx --yes --package github:phoenixTW/skills -- phoenixtw-skills
```

For unattended installation:

```bash
npx --yes --package github:phoenixTW/skills -- \
  phoenixtw-skills --all --agent claude-code --agent codex \
  --agent grok-build --agent qwen-code --agent pi
```

From an existing checkout:

```bash
bash install.sh --all --agent claude-code --agent codex
bash install.sh --skill ship --skill a11y --agent grok-build --agent qwen-code
```

Run `bash install.sh` without arguments for the same harness selection prompt. Use `bash install.sh --interactive` (or `npx --yes @phoenixtw/skills --interactive`) for the custom-path and skill selection menu. Selecting an audit command includes its workflow dependencies and specialist agents. Selecting Pi with an audit command also installs the [pi-subagents extension](https://github.com/nicobailon/pi-subagents) through Pi's package manager if it is missing. Pi must already be installed and on your PATH.

| Harness | Skills directory | Specialist agents | Example invocation |
| --- | --- | --- | --- |
| Claude Code | `~/.claude/skills/` | `~/.claude/agents/` | `/ship` |
| Codex | `~/.agents/skills/` | `~/.codex/agents/` | `$ship` |
| Grok Build | `~/.grok/skills/` | `~/.grok/agents/` | `/skills ship` |
| Qwen Code | `~/.qwen/skills/` | `~/.qwen/agents/` | `/ship` |
| Pi | `~/.pi/agent/skills/` | `~/.pi/agent/agents/` | `/skill:ship` |

Restart the harness after installation. Rerun the same command to update. The installer preserves conflicting custom audit commands and agent definitions and reports conflicts.

### Native Claude Code plugin

Inside Claude Code:

```text
/plugin marketplace add phoenixTW/skills
/plugin install phoenix-skills@phoenix-skills
```

This installs the active skill catalog, all three audit commands and five named specialists as a single plugin. Invoke commands using `/phoenix-skills:ship`, `/phoenix-skills:a11y` or `/phoenix-skills:webperf`. Claude Code prefixes plugin agents with `phoenix-skills:`.

From the terminal, use:

```bash
claude plugin marketplace add phoenixTW/skills
claude plugin install phoenix-skills@phoenix-skills
```

### Native Codex plugin

```bash
codex plugin marketplace add phoenixTW/skills
codex plugin add phoenix-skills@phoenix-skills
```

The plugin provides the same catalog and commands, including self-contained specialist role prompts. Select `phoenix-skills:ship`, `phoenix-skills:a11y`, or `phoenix-skills:webperf` in the skill picker. Codex plugins currently load skills, but custom named TOML agents are discovered from user/project agent directories. Plugin-only installs can still delegate reviews using the role prompts supplied in each command. For named native agents, use the unified CLI installer.

### Portable skills CLI

```bash
npx skills add phoenixTW/skills -g
```

This distributes Agent Skills, including the command skills and their portable specialist prompts. Use `--list` to browse the available skills and select the active catalog. The repository also contains archived and miscellaneous skills. When installing only audit commands, include their corresponding workflows in the [agent catalog](agents/README.md). Use the unified CLI to install named specialist agents and their dependencies automatically.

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

7. Review and clean up
   /code-review
   /drop-worktree
```

## License

MIT.

- Phoenix-authored material: Copyright (c) 2026 Kaustav Chakraborty (see [`LICENSE`](LICENSE)).
- Skills copied from [mattpocock/skills](https://github.com/mattpocock/skills): Copyright (c) 2026 Matt Pocock, MIT, with attribution above.
- `context-engineering` is copied from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills): Copyright (c) 2025 Addy Osmani, MIT.
- `i-have-adhd` is Copyright (c) 2026 Ayoub Ghriss, [MIT](skills/productivity/i-have-adhd/LICENSE).
