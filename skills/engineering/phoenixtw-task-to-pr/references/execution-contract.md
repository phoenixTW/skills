# Execution contract

The run record lives in `$PHOENIXTW_RUNS_DIR`, else `~/.phoenixtw/runs/<repository>-<hash>/<task-id>/`, shared by all worktrees of a repository. `run.json` holds task identity, approved scope and acceptance criteria, profile, repository, base SHA, branch and worktree, evidence, findings, blockers, calls and PR. Beside it: `inputs/` (what workers may read), `briefs/`, `logs/`, `qa/`.

Change it through `T` only. An unreadable or unknown-version record is refused and left as is.

## Stages

`plan`, `isolate`, `implement`, `checks`, `review`, `qa`, `publish`; `finish` when all are done. The profile selects which gates appear. `T status --json` gives each as `pending`, `done`, `stale` or `failed`.

## Evidence and invalidation

Checks, review and Kiwi evidence bind to the committed tree, the scope hash and the base SHA, and count only on a clean worktree.

| Change | Effect |
| --- | --- |
| Requirements, acceptance, constraints, checks or blueprint | approval void, all evidence stale: `T scope`, then approve again |
| Committed source | checks, review and Kiwi stale |
| Commit message only | checks and review hold; Kiwi stale, as it binds the commit |
| Base moved on files the task changed | evidence stale: merge the base, `T workspace --refresh-base`, rerun |
| Base moved elsewhere | reported only |

The gate also recomputes the profile from the real diff, and requires the local head, the recorded PR head and the remote branch head to match. A local run is exempt and reports "local, unpublished".

## Retry limits

Two fix attempts on the routine implementer, two on the complex one, then blocked; critical starts on complex. For review, fixes move to the complex implementer after two non-clean rounds, and the run blocks at 10 rounds or when one finding is reopened 4 times. A passing gate resets its counter.

## Limits

- `approval` records what the coordinator reports; the script cannot verify a person.
- A worker with shell access could edit the record. It guards against mistakes and false claims, not a hostile worker.
- Risk flags are declared by the coordinator; path and size signals are the backstop.
- A repeated finding is recognised by its axis and location. Reopen a moved one by hand with `T finding --finding <id> --status open`.
- One run covers one repository and says nothing about another.
