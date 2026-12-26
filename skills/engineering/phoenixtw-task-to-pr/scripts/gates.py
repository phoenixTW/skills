"""Git facts, evidence freshness and completion gates for a run record."""

import hashlib
import json
import subprocess
from pathlib import Path

import policy
import scenarios


BLOCKING_PRIORITIES = ("P0", "P1")
CI_TIMEOUT_SECONDS = 30
DIFF = ("diff", "--no-renames", "--ignore-submodules=dirty")


def git(path, *args, check=True):
    result = subprocess.run(["git", "-C", str(path), *args], capture_output=True, encoding="utf-8",
                            errors="replace")
    if result.returncode:
        if check:
            raise policy.PolicyError(f"git {' '.join(args)}: {result.stderr.strip()}")
        return ""
    return result.stdout.strip()


def file_sha(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def head(path):
    return git(path, "rev-parse", "HEAD")


def tree(path):
    return git(path, "rev-parse", "HEAD^{tree}")


def dirty(path, untracked=True):
    mode = "--untracked-files=all" if untracked else "--untracked-files=no"
    result = subprocess.run(["git", "-C", str(path), "status", "--porcelain", "--no-renames", "-z", mode,
                             "--ignore-submodules=dirty"], capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise policy.PolicyError(f"git status: {result.stderr.strip()}")
    return [entry[3:] for entry in result.stdout.split("\0") if entry]


def names(path, *args):
    return [name for name in git(path, *DIFF, "--name-only", "-z", *args).split("\0") if name]


def commits_ahead(path, base_sha):
    return int(git(path, "rev-list", "--count", f"{base_sha}..HEAD"))


def line_count(path):
    if path.is_symlink():
        return 1
    return len(path.read_bytes().splitlines()) if path.is_file() else 0


def live_worktree(run):
    worktree = run["repo"]["worktree"]
    return worktree if worktree and Path(worktree).is_dir() else ""


def untracked_files(path):
    return [name for name in git(path, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if name]


def changed_files(path, base_sha):
    """Changed lines per path since the task forked, including uncommitted work."""
    fork = git(path, "merge-base", base_sha, "HEAD")
    changes = {}
    for entry in git(path, *DIFF, "--numstat", "-z", fork).split("\0"):
        if entry:
            added, removed, name = entry.split("\t", 2)
            changes[name] = sum(int(count) for count in (added, removed) if count != "-")
    for name in untracked_files(path):
        changes[name] = line_count(Path(path) / name)
    return sorted(changes.items())


def runnable(file):
    """Say whether an untracked entry is a link, a nested repo or executable."""
    return file.is_symlink() or file.is_dir() or bool(file.stat().st_mode & 0o111)


def code_by_mode(path, base_sha):
    """Changed paths that are code whatever their name, by mode before or after."""
    fork = git(path, "merge-base", base_sha, "HEAD")
    fields = git(path, *DIFF, "--raw", "-z", fork).split("\0")
    found = {name for modes, name in zip(fields[::2], fields[1::2])
             if set(modes.lstrip(":").split()[:2]) & set(policy.CODE_MODES)}
    return found | {name for name in untracked_files(path) if runnable(Path(path) / name)}


def base_drift(run):
    """Report whether the base moved and which task files it also changed."""
    worktree = live_worktree(run)
    pinned = run["repo"]["base_sha"]
    tip = git(run["repo"]["path"], "rev-parse", "--verify", "-q", run["repo"]["base_ref"], check=False)
    if not tip or tip == pinned or not worktree:
        return {"moved": bool(tip and tip != pinned), "overlap": []}
    fork = git(worktree, "merge-base", pinned, "HEAD")
    overlap = set(names(worktree, pinned, tip)) & set(names(worktree, fork, "HEAD"))
    return {"moved": True, "overlap": sorted(overlap)}


def base_parts(run):
    """Split the base ref into its configured remote, if any, and its branch."""
    remote, _, branch = run["repo"]["base_ref"].partition("/")
    if branch and remote in git(run["repo"]["path"], "remote").split():
        return remote, branch
    return "", run["repo"]["base_ref"]


def fetch_base(run):
    remote, branch = base_parts(run)
    if remote:
        git(run["repo"]["path"], "fetch", "-q", remote, branch, check=False)


def scope_current(run):
    scope = run["scope"]
    if not scope.get("sha256"):
        return False
    blueprint = scope["blueprint"]
    return not blueprint["path"] or file_sha(blueprint["path"]) == blueprint["sha256"]


def approved(run):
    return scope_current(run) and run["approval"]["scope_sha256"] == run["scope"]["sha256"]


def fingerprint(run):
    return {"tree": tree(run["repo"]["worktree"]), "scope_sha256": run["scope"].get("sha256", ""),
            "base_sha": run["repo"]["base_sha"]}


def is_fresh(run, evidence):
    worktree = run["repo"]["worktree"]
    return (scope_current(run) and evidence["fingerprint"] == fingerprint(run) and not dirty(worktree)
            and not base_drift(run)["overlap"])


def unchallenged(run):
    """Serious findings rejected without a second reviewer agreeing."""
    return [finding["id"] for finding in run["findings"]
            if finding["status"] == "rejected" and finding.get("severity") in BLOCKING_PRIORITIES
            and finding.get("challenge", {}).get("agreed") is not True]


def review_passes(run, evidence):
    if unchallenged(run):
        return False
    if evidence["verdict"] == "clean":
        return True
    status = {finding["id"]: finding["status"] for finding in run["findings"]}
    return bool(evidence["finding_ids"]) and all(status[key] == "rejected" for key in evidence["finding_ids"])


def under_reviewed(run, evidence):
    """A critical run needs the critical reviewer's verdict."""
    return run["profile"].get("name") == "critical" and evidence.get("role") != "review_critical"


def qa_call(run, commit):
    """Return the latest completed Kiwi call for this scope and commit, or None."""
    calls = [call for call in run["calls"] if call["role"] == "qa" and call["status"] == "ok"
             and call["head"] == commit and call["fingerprint"]["scope_sha256"] == run["scope"].get("sha256")]
    return calls[-1] if calls else None


def unrecorded_qa(run):
    """Say whether a Kiwi run on this commit is newer than the recorded verdict."""
    worktree = live_worktree(run)
    call = qa_call(run, head(worktree)) if worktree else None
    return bool(call) and run["evidence"]["qa"].get("artifacts") != call["artifact_dir"]


def evidence_state(run, gate):
    evidence = run["evidence"][gate]
    if not evidence or not live_worktree(run):
        return "pending"
    if not is_fresh(run, evidence) or gate == "review" and under_reviewed(run, evidence):
        return "stale"
    if gate == "qa" and (evidence["head"] != head(run["repo"]["worktree"]) or unrecorded_qa(run)):
        return "stale"
    passed = {"checks": lambda: evidence["passed"],
              "review": lambda: review_passes(run, evidence),
              "qa": lambda: evidence["verdict"] == "CERTIFIED"}[gate]()
    return "done" if passed else "failed"


def remote_head(run):
    listing = git(run["repo"]["worktree"], "ls-remote", run["repo"]["push_remote"],
                  f"refs/heads/{run['repo']['branch']}", check=False)
    return listing.split("\t")[0] if listing else ""


def publication(run):
    """Return the publish state and the local, recorded and remote heads."""
    local = head(run["repo"]["worktree"])
    recorded = run["pr"]["head"]
    remote = remote_head(run) if recorded else ""
    state = "done" if local == recorded == remote else ("stale" if recorded else "pending")
    return state, (local, recorded, remote)


def ci_outcome(state, detail=""):
    return {"state": state, "detail": detail}


def passed_detail(checks):
    skipped = sum(check.get("bucket") == "skipping" for check in checks)
    return f"{len(checks) - skipped} passed" + (f", {skipped} skipped" if skipped else "")


def bucketed(checks):
    """Reduce gh's per-check buckets to one state, naming the checks that hold it back."""
    for state, buckets in (("fail", ("fail", "cancel")), ("pending", ("pending",))):
        names = [str(check.get("name")) for check in checks if check.get("bucket") in buckets]
        if names:
            return ci_outcome(state, ", ".join(names))
    return ci_outcome("pass", passed_detail(checks)) if checks else ci_outcome("none")


def ask_gh(run, query, fields):
    """Run `gh pr <query>` on the recorded PR; return its result or why it failed."""
    command = ["gh", "pr", query, run["pr"]["url"], "--json", fields]
    try:
        return subprocess.run(command, cwd=run["repo"]["path"], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=CI_TIMEOUT_SECONDS), ""
    except subprocess.TimeoutExpired:
        return None, f"gh pr {query} timed out after {CI_TIMEOUT_SECONDS}s"
    except OSError as error:
        return None, f"cannot run gh: {error.strerror}"


def gh_error(result):
    lines = result.stderr.strip().splitlines()
    return ci_outcome("unknown", lines[0] if lines else f"gh exited {result.returncode}")


def pr_checks(run):
    result, problem = ask_gh(run, "checks", "name,bucket")
    if problem:
        return ci_outcome("unknown", problem)
    try:
        checks = json.loads(result.stdout)
    except ValueError:
        return ci_outcome("none") if "no checks reported" in result.stderr else gh_error(result)
    if not isinstance(checks, list) or not all(isinstance(check, dict) for check in checks):
        return ci_outcome("unknown", "unexpected gh output")
    return bucketed(checks)


def unfit_pr(run):
    """Return why the PR cannot be shown to merge this commit, or None."""
    result, problem = ask_gh(run, "view", "headRefOid,state,baseRefName")
    if problem:
        return ci_outcome("unknown", problem)
    try:
        view = json.loads(result.stdout)
        shown, state, target = view["headRefOid"], view["state"], view["baseRefName"]
    except (ValueError, TypeError, KeyError):
        return gh_error(result) if result.returncode else ci_outcome("unknown", "unexpected gh output")
    if shown != head(run["repo"]["worktree"]):
        return ci_outcome("unknown", f"the PR shows {str(shown)[:12]}")
    if state == "CLOSED":
        return ci_outcome("unknown", "the PR is closed")
    base = base_parts(run)[1]
    return None if target == base else ci_outcome("unknown", f"the PR targets {target}, not {base}")


def ci(run):
    """Ask gh for the state of the recorded PR's checks on this commit."""
    outcome = pr_checks(run)
    return outcome if outcome["state"] == "unknown" else unfit_pr(run) or outcome


def live_publication(run):
    """Return the publication result, or None for a local or worktree-less run."""
    return None if run["repo"]["local"] or not live_worktree(run) else publication(run)


def published_ci(run, published):
    """Return the CI state when the publication result shows this commit, else None."""
    return ci(run) if published and published[0] == "done" else None


def ci_failures(outcome):
    words = {"fail": "failed", "pending": "pending", "unknown": "unknown"}
    outcome = outcome or ci_outcome("unknown", "the checks were not read")
    if outcome["state"] not in words:
        return []
    return [f"CI {words[outcome['state']]}: {outcome['detail']}"]


def plan_reviewed(run):
    """An auto critical run needs a passing plan review of the current scope."""
    if not run.get("auto") or run["profile"].get("name") != "critical":
        return True
    evidence = run["evidence"].get("plan", {})
    return bool(evidence.get("passed")) and evidence["scope_sha256"] == run["scope"].get("sha256")


def plan_done(run):
    name = run["profile"].get("name")
    has_blueprint = bool(run["scope"].get("blueprint", {}).get("path"))
    planned = approved(run) and bool(name) and (name != "critical" or has_blueprint) and plan_reviewed(run)
    return planned and not scenarios.gap(run)


def implement_recorded(run):
    evidence = run["evidence"]["implement"]
    return bool(live_worktree(run) and evidence and evidence["scope_sha256"] == run["scope"].get("sha256"))


def implemented(run):
    return implement_recorded(run) and bool(commits_ahead(run["repo"]["worktree"], run["repo"]["base_sha"]))


def implement_state(run):
    if implement_recorded(run) and dirty(run["repo"]["worktree"]):
        return "uncommitted"
    return "done" if implemented(run) else "pending"


def stages(run):
    """Derive every required stage's state from recorded evidence."""
    required = policy.GATES[run["profile"].get("name") or "standard"]
    worktree = live_worktree(run)
    states = {
        "plan": "done" if plan_done(run) else "pending",
        "isolate": "done" if worktree else "pending",
        "implement": implement_state(run),
    }
    for gate in ("checks", "review", "qa"):
        if gate in required:
            states[gate] = evidence_state(run, gate)
    if not run["repo"]["local"]:
        states["publish"] = publication(run)[0] if worktree else "pending"
    return states


def next_stage(states):
    return next((stage for stage, state in states.items() if state != "done"), "finish")


def profile_failures(run, rules):
    profile = run["profile"]
    worktree, base = run["repo"]["worktree"], run["repo"]["base_sha"]
    changes, by_mode = changed_files(worktree, base), code_by_mode(worktree, base)
    recommended, signals = policy.recommend_profile(rules, changes, profile["flags"], profile.get("cosmetic", True),
                                                    by_mode)
    order = policy.PROFILES.index
    lowered = profile["overridden"] and order(profile["name"]) < order(profile["recommended"])
    code = policy.first_code(changes, by_mode)
    if profile["name"] == "fast" and code and recommended != "critical":
        return [f"profile must rise to standard: code {code}"]
    if order(recommended) <= order(profile["name"]) or (lowered and recommended != "critical"):
        return []
    detail = ", ".join(signal.replace(":", " ", 1) for signal in signals) or "diff size"
    return [f"profile must rise to {recommended}: {detail}"]


def part_failures(run):
    """Name every changed file that another part of the split owns."""
    part, worktree = run.get("part"), live_worktree(run)
    if not part or not worktree:
        return []
    owners = part["siblings"]
    return [f"{path} belongs to {owners[path]}"
            for path, _ in changed_files(worktree, run["repo"]["base_sha"]) if path in owners]


def publish_failures(run, published, read_ci):
    state, (local, recorded, remote) = published
    if state != "done":
        return [f"PR head mismatch: local {local}, recorded {recorded or 'none'}, remote {remote or 'none'}"]
    return ci_failures(read_ci(run))


def gate_failures(run, rules, read_ci=ci, published=None):
    """List every reason this run cannot be reported as complete."""
    failures = [f"blocked: {blocker}" for blocker in run["blockers"]]
    if not scope_current(run):
        return failures + ["missing: current scope"]
    if not approved(run):
        failures.append("missing: approval of the current scope")
    if not run["profile"].get("name"):
        return failures + ["missing: profile"]
    if not plan_reviewed(run):
        failures.append("missing: plan review")
    if scenarios.gap(run):
        failures.append(scenarios.gap(run))
    worktree = live_worktree(run)
    if not worktree:
        return failures + ["missing: isolated worktree"]
    failures += profile_failures(run, rules) + part_failures(run)
    if not implemented(run):
        failures.append("missing: implement")
    if dirty(worktree):
        failures.append(f"uncommitted changes: {', '.join(dirty(worktree))}")
    overlap = base_drift(run)["overlap"]
    if overlap:
        failures.append(f"base moved on task files: {', '.join(overlap)}; merge it and refresh the base")
    for gate in policy.GATES[run["profile"]["name"]]:
        if gate == "blueprint":
            if not run["scope"]["blueprint"]["path"]:
                failures.append("missing: blueprint")
            continue
        state = evidence_state(run, gate)
        if state != "done":
            failures.append(f"{'missing' if state == 'pending' else state}: {gate}")
    failures += [f"open finding: {finding['id']}" for finding in run["findings"] if finding["status"] == "open"]
    failures += [f"{key} needs a challenge review" for key in unchallenged(run)]
    if not run["repo"]["local"]:
        failures += publish_failures(run, published or publication(run), read_ci)
    return failures
