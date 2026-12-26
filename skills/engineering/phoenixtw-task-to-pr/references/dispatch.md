# Dispatch

`T dispatch --role <implement|mechanical|review|qa>` builds a fresh brief from the run record, sends it to the role's route and records the outcome, model, usage and log. Add `--note "<context>"` for what the record lacks, such as a request to apply `code-simplification`.

A dispatch can run for many minutes. Start it in the background and wait for its exit. It exits non-zero and records no evidence when the worker fails, times out, is unavailable or returns an unusable verdict. Read the log it names, fix the cause and rerun that stage.

`T review-plan` sends the scope's blueprint to the `review_critical` route read-only and records the findings. Run and troubleshoot it like a dispatch.

A Codex-hosted coordinator needs network approval for the `claude` and `gh` calls.

## Routes

Defaults are in [routing.json](routing.json). `T route --role <role> --access <read|write|execute>` prints the exact command for one. Roles: `plan` (advised model for `/blueprint`), `implement_routine`, `implement_complex`, `review`, `review_critical`, `qa`, `mechanical`.

Override in `~/.phoenixtw/config.json`, or the file named by `$PHOENIXTW_CONFIG`:

```json
{"roles": {"implement_routine": {"harness": "pi", "model": "local-model"}},
 "harnesses": {"pi": {"write": ["pi", "--model", "{model}", "-p"]}},
 "budgets": {"brief_chars": 16000},
 "critical_paths": ["ledger/*"]}
```

A harness template is an argv per access level that reads the brief on stdin. `events` names its output format: `claude`, `codex` or `text` (default). Placeholders: `{model}`, `{effort}`, `{inputs_dir}`, `{skills_dir}`, `{qa_dir}`, `{schema_path}`, `{schema_json}`. A review harness returns JSON matching [review.schema.json](review.schema.json).

A repository may add `critical_paths` in a committed `.phoenixtw/config.json`, read from the base commit.

Shipped Claude routes start without MCP servers (`--strict-mcp-config`), which keeps a worker's start-up context small. When a worker needs one, such as a browser for Kiwi, add `"--mcp-config", "<file>"` to that harness template in user config.

## Kiwi

`T dispatch --role qa` serves standard and critical runs and requires passing checks and review on a clean head. The worker runs the installed `qa` skill against a pinned expectation file, which lists the run's [required scenarios](execution-contract.md#scenarios-and-kiwi), and writes artifacts into a fresh directory in the run record. `T qa` then runs Kiwi's validator against the retained event trace and accepts `CERTIFIED` only when the report names the current head and expectation. Kiwi's validator needs `jsonschema`; `uv` supplies it when present, or point `$PHOENIXTW_QA_PYTHON` at an interpreter that has it.

Native delegation tracing covers Claude Code and Codex workers only.

A Codex route for `qa` or `implement` needs loopback network access enabled in Codex config when the checks open local servers.
