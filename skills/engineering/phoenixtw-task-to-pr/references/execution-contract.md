# Execution contract

The run record lives in `$PHOENIXTW_RUNS_DIR`, else `~/.phoenixtw/runs/<repository>-<hash>/<task-id>/`, shared by all worktrees of a repository. `run.json` holds task identity, approved scope and acceptance criteria, profile, repository, base SHA, branch and worktree, evidence, findings, blockers, calls and PR. Beside it: `inputs/` (what workers may read), `briefs/`, `logs/`, `qa/`.

Change it through `T` only. An unreadable or unknown-version record is refused and left as is.

## Stages

`plan`, `isolate`, `implement`, `checks`, `review`, `qa`, `publish`; `finish` when all are done. The profile selects which gates appear. `T status --json` gives each as `pending`, `done`, `stale` or `failed`; `implement` is also `uncommitted` while a worker's changes wait for a commit. A removed worktree shows as `isolate: pending`: recreate it from the branch and run `T workspace` again.

A run's base and local setting are fixed at `init`; different ones need a new task id. `init --push-remote` corrects the push remote.

## Evidence and invalidation

Checks, review and Kiwi evidence bind to the committed tree, the scope hash and the base SHA, and count only on a clean worktree.

| Change | Effect |
| --- | --- |
| Requirements, acceptance, constraints, checks or blueprint | approval void, all evidence stale: `T scope`, then approve again |
| Committed source | checks, review and Kiwi stale |
| Commit message only | checks and review hold; Kiwi stale, as it binds the commit |
| Profile rises to critical | a routine reviewer's verdict is stale: review again |
| Base moved on files the task changed | evidence stale: merge the base, `T workspace --refresh-base`, rerun |
| Base moved elsewhere | reported only |

The gate also recomputes the profile from the real diff, and requires the local head, the recorded PR head and the remote branch head to match. A local run is exempt and reports "local, unpublished".

## Retry limits

Shipped limits are `retries` in [routing.json](routing.json). Every implementer dispatch while checks or Kiwi stand failed counts: two attempts on the routine implementer, two on the complex one, then blocked. Critical starts on complex and refuses the mechanical route. Review allows one round of fixes: a second non-clean round in a row blocks the run, as does a finding reopened 4 times. With `max_review_rounds` raised to 4 or more, fixes after the second non-clean round use the complex implementer. Only a passing gate or `T unblock` resets a counter.

A rejected P0 or P1 blocks the gate until a challenge review agrees, whatever later reviews say.

## Limits

- `approval` records what the coordinator reports; the script cannot verify a person.
- A worker with shell access could edit the record. It guards against mistakes and false claims, not a hostile worker.
- Risk flags are declared by the coordinator; path and size signals are the backstop.
- A repeated finding is recognised by its axis and location, and its severity only rises. Reopen a moved one by hand with `T finding --finding <id> --status open`.
- One run covers one repository and says nothing about another.
