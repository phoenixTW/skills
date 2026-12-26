"""Locate, lock and atomically update run records."""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import brief
import gates
import policy


SCHEMA_VERSION = 1
RECORD_KEYS = {"task", "scope", "approval", "profile", "repo", "evidence", "failures", "findings", "blockers",
               "unblocks", "calls", "pr", "progress"}
TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def common_dir(repo):
    return gates.git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")


def run_dir(args):
    if not TASK_ID.fullmatch(args.task):
        raise policy.PolicyError(f"task id may use letters, digits, dot, dash and underscore: {args.task}")
    shared = Path(common_dir(args.repo))
    name = shared.parent.name if shared.name == ".git" else shared.name
    digest = hashlib.sha256(str(shared).encode()).hexdigest()[:8]
    root = os.environ.get("PHOENIXTW_RUNS_DIR") or Path.home() / ".phoenixtw/runs"
    return Path(root) / f"{name}-{digest}" / args.task


def read_run(directory):
    path = directory / "run.json"
    if not path.is_file():
        raise policy.PolicyError(f"no run record at {path}; run init first")
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise policy.PolicyError(f"unreadable run record {path}: {error}") from error
    if not isinstance(run, dict) or run.get("schema_version") != SCHEMA_VERSION:
        raise policy.PolicyError(f"unsupported run record {path}: schema_version must be {SCHEMA_VERSION}")
    missing = sorted(RECORD_KEYS - set(run))
    if missing:
        raise policy.PolicyError(f"incomplete run record {path}: missing {', '.join(missing)}")
    return run


def progress(run):
    try:
        states = gates.stages(run)
    except policy.PolicyError:
        return {"current": "unknown", "completed": []}
    return {"current": gates.next_stage(states),
            "completed": [stage for stage, state in states.items() if state == "done"]}


def write_run(directory, run):
    run["progress"] = progress(run)
    temporary = directory / "run.json.tmp"
    temporary.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, directory / "run.json")


@contextlib.contextmanager
def locked_run(directory):
    """Hold the run lock across a read, change and atomic replace."""
    read_run(directory)
    with open(directory / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run = read_run(directory)
        yield run
        write_run(directory, run)


def next_number(directory, suffix):
    directory.mkdir(parents=True, exist_ok=True)
    for number in range(1, 10_000):
        path = directory / f"{number:03d}-{suffix}"
        with contextlib.suppress(FileExistsError):
            path.touch(exist_ok=False)
            return path
    raise policy.PolicyError(f"too many artifacts in {directory}")


def require_worktree(run):
    worktree = run["repo"]["worktree"]
    if not worktree or not Path(worktree).is_dir():
        raise policy.PolicyError("no isolated worktree recorded; run workspace")
    return worktree


def require_approval(run):
    if not gates.approved(run):
        raise policy.PolicyError("no approval for the current scope; present the plan and run approve")


def require_unblocked(run):
    if run["blockers"]:
        raise policy.PolicyError(f"run is blocked: {'; '.join(run['blockers'])}; unblock on the user's say")


def load_rules(run):
    return policy.load_policy(run["repo"]["path"], run["repo"]["base_sha"])


def find_finding(run, key):
    for finding in run["findings"]:
        if finding["id"] == key:
            return finding
    raise policy.PolicyError(f"unknown finding: {key}")


def add_finding(run, gate, detail, severity="", location="", axis=""):
    finding = {"id": f"F{len(run['findings']) + 1}", "gate": gate, "status": "open", "detail": detail,
               "evidence": "", "severity": severity, "location": location, "axis": axis, "reopened": 0}
    run["findings"].append(finding)
    return finding


def reopen(finding):
    if finding["status"] != "open":
        finding.update(status="open", reopened=finding["reopened"] + 1)
        finding.pop("challenge", None)


def make_brief(directory, run, rules, role, notes=(), extra=()):
    """Write a brief and, for reviewers, the diff; return the brief."""
    worktree = run["repo"]["worktree"]
    current = gates.head(worktree) if worktree else run["repo"]["base_sha"]
    inputs = directory / "inputs"
    extra = list(extra)
    if role.startswith("review") and worktree:
        patch = next_number(inputs, "diff.patch")
        changes = gates.git(worktree, *gates.DIFF, run["repo"]["base_sha"] + "...HEAD")
        patch.write_text(changes + "\n", encoding="utf-8")
        extra.append(f"## Diff\n- {patch}\n")
    budget = rules["budgets"]["brief_chars"]
    text, over = brief.build_brief(run, role, budget, head=current, inputs=inputs, notes=notes, extra=extra)
    if over:
        print(f"brief over budget: {len(text)} > {budget} characters; required content kept", file=sys.stderr)
    next_number(directory / "briefs", f"{role}.md").write_text(text, encoding="utf-8")
    return text
