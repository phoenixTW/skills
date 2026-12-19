---
name: factory
description: Run the unattended software factory from a requirement or ticket through blueprint, TDD, independent review, fixes, QA and a GitHub pull request.
disable-model-invocation: true
---

# Software factory

Run the bundled Python runner from the target repository. It owns stage order, model selection, sessions, Git isolation, evidence gates and publication. The caller supplies the requirement and authorizes the pipeline, including opening a PR when all gates pass. There is no intermediate human approval.

Read [operator guide](README.md) for prerequisites, configuration and recovery. Use the absolute path to this skill's `scripts/factory.py` (in Claude Code, `${CLAUDE_SKILL_DIR}/scripts/factory.py`). Pass the user's requirement verbatim as a single argument or a file; use a temporary file for multiline or complex input. Do not interpolate arbitrary requirement text into shell code.

```bash
uv run --script /absolute/path/to/factory/scripts/factory.py start --task-file /path/to/request.md
uv run --script /absolute/path/to/factory/scripts/factory.py status /path/to/run
uv run --script /absolute/path/to/factory/scripts/factory.py resume /path/to/run
```

For a local-only run use `start --local --task-file …`. For a ticket reference, pass the reference as the requirement; the planner resolves it using available repository context and configured read-only tools. Do not start a second run to recover a failed stage. Use the printed run directory and `resume`. If QA reports application defects, use `resume --repair-qa` to return to Sonnet and rerun fresh QA.

Allow the runner to finish (it can take a long time). If a Bash tool timeout is unavoidable, run it in the background and follow its output until completion. Report the PR URL, or the failed stage, reason, candidate revision, and artifact path. Never mark a failed run as shipped.
