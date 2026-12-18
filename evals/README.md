# Skill evals

The pilot uses the same billing diff with three requests. Review should identify a new regression, diagnosis should explain and reproduce the failure, and simplification should preserve the resulting behavior. The changed code stays constant. The user's intent decides which skill should activate.

The design borrows activation, near-neighbor cases, and behavioral expectations from [Addy Osmani's skill evals](https://github.com/addyosmani/agent-skills/blob/57d90c8/evals/README.md).

## Local checks and CI

```sh
python3 scripts/skill_evals.py check
python3 scripts/skill_evals.py list
```

`check` validates the catalog's required frontmatter fields, unique names, local inline links in skill entry points, and case inputs. It uses Python's standard library. GitHub Actions runs this command on pushes and pull requests.

## Live routing and behavior

```sh
python3 scripts/skill_evals.py run review-pasted-diff --model sonnet
python3 scripts/skill_evals.py run review-pasted-diff --model sonnet --baseline
python3 scripts/skill_evals.py prompt review-pasted-diff
```

`run` uses your signed-in Claude Code installation. Each run makes a model request in a temporary workspace. The pilot loads the three competing skills through a temporary plugin. The baseline omits that plugin. These runs use the pasted fixture and the Skill tool. Use `prompt` for a run in another harness and inspect that harness's skill invocation trace.

`routing_pass` checks observed pilot skill invocations. Exit status 1 means a routing or execution failure. Review `skill_calls` for other active skills that may have influenced the result. The output includes the answer and its behavior expectations. Score each expectation against what the answer actually does and compare the pilot and baseline at the same harness and model versions. Use `unchecked` when the available evidence cannot establish the outcome. Record routing and behavior separately. These fixture cases assess the answer to a pasted diff. Claims about execution require execution evidence.

To extend the pilot, add a realistic prompt, the expected skill, a reusable fixture, and outcomes a reviewer can observe. Add a nearby request that should activate a different skill. Reuse the fixture across those requests to isolate the effect of the wording.
