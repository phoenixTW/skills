# Dispatch contract

Dispatch fresh model contexts with the worktree path, pinned base/head, original task and acceptance criteria, applicable PhoenixTW skill instructions, owned files, permitted actions and required evidence. Wait for completion and inspect the result. Keep one writer per file. Pass context using files or structured tool arguments. Use installed model IDs, record actual model and effort, and surface unavailable routes instead of silently substituting models.

## Claude workers

Use native delegation when it accepts the exact model and effort. Otherwise run a fresh Claude CLI session from the worktree, passing the task brief on stdin:

```bash
claude -p --model claude-sonnet-5-5 --effort high < "$brief"
claude -p --model haiku --effort high < "$brief"
```

For substantive repairs reuse the implementation session if available or hand off the original contract and reviewed evidence. Haiku handles Git/GitHub operations only after the coordinator checks the diff, head and authorization. Workers report actual check results and failed prerequisites. Commit only intended source changes; keep QA artifacts and local run notes out of Git.

## Code review

Invoke gstack `/codex review` with the table's explicit model and effort flags in the PR worktree. Include the two `/code-review` briefs and task contract in its focus prompt as text because the wrapper does not load other installed skills. Confirm its detected base matches the PR base and that the local committed head matches GitHub. Use fresh sessions per round. Preserve Codex output and verdict; a missing, incomplete or failed review cannot pass.

## QA

Use `/codex consult --model gpt-6.1-terra --effort medium` in a fresh session to independently assess Kiwi's execution evidence against the original task and candidate. The gstack wrapper is read-only, so execute Kiwi first in a separate fresh Codex Terra medium session with workspace-write access for tests and evidence. Load the Phoenix `/qa` instructions and their references into that session, supply the exact task/blueprint, worktree and candidate, and require independent QA roles and actual execution. Give `/codex consult` the task, report and evidence as readable inputs, embedding content inaccessible to its sandbox. Ask for any unproven required outcome, evidence weakness or candidate mismatch and an explicit accepted/blocked assessment. Choose a new conversation if the wrapper offers session continuation.

For the executable stage, create a unique artifact directory outside tracked source (a locally ignored directory in the worktree is readable by both sessions) and retain the native trace. From the worktree with a prepared QA prompt file:

```bash
codex exec --model gpt-6.1-terra -c 'model_reasoning_effort="medium"' \
  --sandbox workspace-write --add-dir "$qa_dir" --json - < "$qa_brief" > "$qa_dir/native.jsonl"
```

Use the same model and effort for QA role delegation where configurable. Follow Kiwi's source-preservation and test isolation rules. Verify the actual CLI completion, unchanged source and head, then run Kiwi's packaged validator with `--trace` pointing to the retained native trace. Require the printed CERTIFIED verdict and a positive independent `/codex consult` assessment for that head. An evidence, prerequisite or model failure blocks certification; send product/test defects to implementation and repeat on a fresh candidate.
