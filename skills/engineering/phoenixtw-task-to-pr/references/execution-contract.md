# Execution contract

The run record lives in `$PHOENIXTW_RUNS_DIR`, else `~/.phoenixtw/runs/<repository>-<hash>/<task-id>/`, shared by all worktrees of a repository. `run.json` holds task identity, approved scope and acceptance criteria, profile, repository, base SHA, branch and worktree, evidence, findings, blockers, calls and PR. An auto run adds `auto`, scope `assumptions` and the plan review. Beside it: `inputs/` (what workers may read), `briefs/`, `logs/`, `qa/`.

Change it through `T` only. An unreadable or unknown-version record is refused and left as is.

## Stages

`plan`, `isolate`, `implement`, `checks`, `review`, `qa`, `publish`; `finish` when all are done. The profile selects which gates appear. `T status --json` gives each as `pending`, `done`, `stale` or `failed`; `implement` is also `uncommitted` while a worker's changes wait for a commit. `plan` also needs the scenarios below and, in an auto critical run, a passing plan review. A removed worktree shows as `isolate: pending`: recreate it from the branch and run `T workspace` again.

A run's base and local setting are fixed at `init`; different ones need a new task id. `init --push-remote` corrects the push remote.

## Scenarios and Kiwi

Every code change is certified by Kiwi, so standard and critical both gate on checks, review and Kiwi. Fast is for documents only (`is_document` in `scripts/policy.py` is the list); an executable, a symlink or a submodule is code whatever its name. Everything else, configuration included, is code. `--override fast` is refused while the change holds code, and a fast run whose diff touches code must rise to standard.

A standard or critical run needs at least one scenario. Without blueprint scenarios, every acceptance criterion needs one that covers it. Until then `T approve` refuses, `plan` stays pending and the gate names the gap. A kind with no scenario is allowed, and the PR names it. Fast runs, and run records written before scenarios existed (no `scenarios` key in `scope`), are exempt from the scenario requirement; they still follow the gates above.

Blueprint scenarios are the numbered items under its `Happy path`, `Edge cases` and `Failure scenarios` level-2 headings; a section without any says `None`. `T scope` refuses a line there that it cannot read as one, numbered items under another scenario or case heading, and two scenarios with the same kind, name and expected result. It prints each id (`H1`, `E1`, `F1`). `T qa` rejects a `CERTIFIED` report unless every listed scenario is in it as required and passed. The review names changed behaviour that no scenario covers. The PR also names each scenario dropped after approval, with Kiwi's last result for it, and each non-blocking finding from Kiwi.

## Evidence and invalidation

Checks, review and Kiwi evidence bind to the committed tree, the scope hash and the base SHA, and count only on a clean worktree. Plan review evidence (`T review-plan`) binds to the scope hash alone; a plan review with no P0 or P1 passes. `assumptions` sit outside the hash, so adding one keeps approval and evidence.

A profile chosen with `--override` holds as a floor when `T profile` is rerun: a higher recommendation or a new `--override` replaces it.

| Change | Effect |
| --- | --- |
| Requirements, acceptance, constraints, checks, scenarios or blueprint | approval void, all evidence stale: `T scope`, then approve again |
| Committed source | checks, review and Kiwi stale |
| A newer completed Kiwi run | Kiwi stale until `T qa` records it |
| Commit message only | checks and review hold; Kiwi stale, as it binds the commit |
| Profile rises to critical | a routine reviewer's verdict is stale: review again; an auto run also needs a passing plan review |
| Base moved on files the task changed | evidence stale: merge the base, `T workspace --refresh-base`, rerun |
| Base moved elsewhere | reported only |

The gate also recomputes the profile from the real diff, and requires the local head, the recorded PR head and the remote branch head to match. A local run is exempt and reports "local, unpublished".

For a published run, `T gate` and `T report` also read the PR's CI with `gh pr checks`. `status` does not.

| CI | Gate |
| --- | --- |
| passed (skipped checks count) | holds |
| failed or cancelled, pending | fails and names the checks |
| unknown: `gh` missing, timed out or errored, the PR shows another commit, is closed without merging, or targets another base branch | fails with the reason |
| no checks reported | holds; the PR section says so |

## Split runs

`T split` turns an auto run into a parent and one run per part, id `<parent>-<part>`, each with its own scope, profile, evidence, worktree, branch and PR. A part's constraints name the files other parts own, and its gate refuses a change to one: `<path> belongs to <part>`.

The parent records the parts, lightest first. On it only `init`, `status`, `gate`, `report` and `split` work; its gate and report cover every part. `T split --undo --reason` returns the parent to one task at its own profile and blocks each part as superseded, until any part has a PR recorded.

`T scope` on a part keeps its assigned criteria, scenarios and check commands, and accepts additions. `report --pr` is refused on a parent: each part has its own PR.

## Retry limits

Shipped limits are `retries` in [routing.json](routing.json). Every implementer dispatch while checks or Kiwi stand failed counts: two attempts on the routine implementer, two on the complex one, then blocked. Critical starts on complex and refuses the mechanical route. Review allows one round of fixes: a second non-clean round in a row blocks the run, as does a finding reopened 4 times. With `max_review_rounds` raised to 4 or more, fixes after the second non-clean round use the complex implementer. Plan reviews allow the same number of rounds: two failures in a row block the run at the shipped limit, and an unusable or timed-out reviewer counts as no round. Only a passing result or `T unblock` resets a counter.

A rejected P0 or P1 blocks the gate until a challenge review agrees, whatever later reviews say.

## Limits

- `approval` records what the coordinator reports; the script cannot verify a person. `approval.by` is `auto` for a run started with `--auto`, else `user`.
- The script checks that a fast change holds only documents. That their meaning is unchanged (`cosmetic`) is the coordinator's word, and no reviewer checks it.
- The PR table proves only the listed scenarios. `Not covered` is the reviewer's word.
- A worker with shell access could edit the record. It guards against mistakes and false claims, not a hostile worker.
- Risk flags are declared by the coordinator; path and size signals are the backstop.
- A repeated finding is recognised by its axis and location, and its severity only rises. Reopen a moved one by hand with `T finding --finding <id> --status open`.
- One run covers one repository and says nothing about another.
