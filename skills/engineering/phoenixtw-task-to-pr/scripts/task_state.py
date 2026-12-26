"""Record one task-to-PR run: resume it, gate it and report it from evidence."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import brief
import dispatch
import gates
import harness
import policy
from store import (SCHEMA_VERSION, add_finding, common_dir, find_finding, load_rules, locked_run, make_brief, next_number,
                   read_run, reopen, require_approval, require_worktree, run_dir, write_run)


PUBLICATION = ("push", "pr", "review", "reply", "resolve")
SEVERITIES = ("P0", "P1", "P2", "P3")
TAIL_LINES = 40


def resume(directory, args):
    """Keep a run's fixed options; only the push remote may be corrected."""
    with locked_run(directory) as run:
        recorded = run["repo"]
        if args.local and not recorded["local"] or args.base_ref and args.base_ref != recorded["base_ref"]:
            raise policy.PolicyError(f"this run has base {recorded['base_ref']}, local={recorded['local']}; "
                                     "different options need a new task id")
        if args.push_remote:
            recorded["push_remote"] = args.push_remote
    print(f"resumed {directory}")


def command_init(args):
    directory = run_dir(args)
    if (directory / "run.json").exists():
        resume(directory, args)
        return command_status(args)
    repo = gates.git(args.repo, "rev-parse", "--show-toplevel")
    base_ref = args.base_ref or gates.git(repo, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD",
                                          check=False) or "origin/main"
    remote, _, branch = base_ref.partition("/")
    if branch and remote in gates.git(repo, "remote").split():
        gates.git(repo, "fetch", "-q", remote, branch, check=not args.local)
    base_sha = gates.git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    policy.load_policy(repo, base_sha)
    directory.mkdir(parents=True, exist_ok=True)
    run = {
        "schema_version": SCHEMA_VERSION,
        "task": {"id": args.task, "source": args.source, "title": args.title},
        "scope": {},
        "approval": {"scope_sha256": "", "publication": []},
        "profile": {},
        "repo": {"path": repo, "worktree": "", "branch": "", "push_remote": args.push_remote or "origin",
                 "base_ref": base_ref, "base_sha": base_sha, "local": args.local},
        "evidence": {"implement": {}, "checks": {}, "review": {}, "qa": {}},
        "failures": {"checks": 0, "review": 0, "qa": 0},
        "findings": [], "blockers": [], "unblocks": [], "calls": [],
        "pr": {"number": None, "url": "", "head": ""},
        "progress": {"current": "plan", "completed": []},
    }
    write_run(directory, run)
    print(f"created {directory}\nbase {base_ref} {base_sha}")


def text_list(data, key):
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise policy.PolicyError(f"scope {key} must be a list of non-empty strings")
    return value


def parse_scope(data, repo):
    if not isinstance(data, dict):
        raise policy.PolicyError("scope must be a JSON object")
    requirements = data.get("requirements")
    if not isinstance(requirements, str) or not requirements.strip():
        raise policy.PolicyError("scope needs requirements text")
    acceptance = [{"id": f"AC{number}", "text": text}
                  for number, text in enumerate(text_list(data, "acceptance"), 1)]
    if not acceptance:
        raise policy.PolicyError("scope needs at least one acceptance criterion")
    checks = text_list(data, "checks")
    if not checks:
        raise policy.PolicyError("scope needs at least one mandatory check command")
    references = data.get("context_refs", [])
    if not isinstance(references, list) or not all(
            isinstance(ref, dict) and ref.get("path") and ref.get("why") for ref in references):
        raise policy.PolicyError("each context_refs entry needs path and why")
    blueprint = {"path": "", "sha256": ""}
    if data.get("blueprint"):
        if not isinstance(data["blueprint"], str):
            raise policy.PolicyError("scope blueprint must be a path")
        path = (Path(repo) / data["blueprint"]).resolve()
        if not path.is_file():
            raise policy.PolicyError(f"blueprint not found: {path}")
        blueprint = {"path": str(path), "sha256": gates.file_sha(path)}
    scope = {"requirements": requirements, "acceptance": acceptance, "constraints": text_list(data, "constraints"),
             "seams": text_list(data, "seams"), "checks": checks, "blueprint": blueprint,
             "context_refs": references, "dependencies": text_list(data, "dependencies")}
    hashed = [requirements, acceptance, scope["constraints"], checks, blueprint["sha256"]]
    scope["sha256"] = hashlib.sha256(json.dumps(hashed, sort_keys=True).encode()).hexdigest()
    return scope


def write_scope_files(directory, scope):
    inputs = directory / "inputs"
    inputs.mkdir(exist_ok=True)
    (inputs / "requirements.md").write_text(scope["requirements"].rstrip() + "\n", encoding="utf-8")
    if scope["blueprint"]["path"]:
        (inputs / "blueprint.md").write_bytes(Path(scope["blueprint"]["path"]).read_bytes())
    criteria = "".join(f"- {item['id']}: {item['text']}\n" for item in scope["acceptance"])
    constraints = "".join(f"- {item}\n" for item in scope["constraints"])
    (directory / "qa").mkdir(exist_ok=True)
    (directory / "qa/expectation.md").write_text(
        f"# Expectation\n\n{scope['requirements'].rstrip()}\n\n## Acceptance criteria\n\n{criteria}"
        + (f"\n## Constraints\n\n{constraints}" if constraints else ""), encoding="utf-8")


def command_scope(args):
    directory = run_dir(args)
    try:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise policy.PolicyError(f"cannot read scope file {args.file}: {error}") from error
    with locked_run(directory) as run:
        scope = parse_scope(data, run["repo"]["path"])
        changed = scope["sha256"] != run["scope"].get("sha256")
        run["scope"] = scope
        if changed:
            run["approval"] = {"scope_sha256": "", "publication": []}
        write_scope_files(directory, scope)
    print(f"scope {scope['sha256'][:12]}" + (": approval and evidence now void" if changed else ": unchanged"))


def parse_change(value):
    path, separator, lines = value.rpartition(":")
    if not separator or not lines.isdigit():
        raise policy.PolicyError(f"--change takes path:lines, got {value}")
    return path, int(lines)


def command_profile(args):
    estimate = [parse_change(value) for value in args.change]
    with locked_run(run_dir(args)) as run:
        rules = load_rules(run)
        previous = run["profile"]
        estimate = estimate or [tuple(item) for item in previous.get("estimate", [])]
        worktree = gates.live_worktree(run)
        actual = gates.changed_files(worktree, run["repo"]["base_sha"]) if worktree else []
        flags = sorted(set(previous.get("flags", [])) | set(args.flag))
        recommended, signals = policy.recommend_profile(rules, actual or estimate, flags)
        adopted = run["evidence"]["implement"].get("adopted", False)
        if adopted and recommended == "fast":
            recommended = "standard"
        name = policy.apply_override(recommended, signals, args.override, args.reason)
        if adopted and name == "fast":
            raise policy.PolicyError("adopted commits need at least the standard profile")
        lowered = policy.PROFILES.index(name) < policy.PROFILES.index(recommended)
        run["profile"] = {"name": name, "recommended": recommended, "signals": signals, "overridden": lowered,
                          "reason": args.reason if name != recommended else "", "flags": flags,
                          "estimate": estimate}
        has_blueprint = bool(run["scope"].get("blueprint", {}).get("path"))
    print(f"profile: {name} (recommended {recommended}; signals: {', '.join(signals) or 'none'})")
    print(f"gates: {', '.join(policy.GATES[name])}")
    if name == "critical" and not has_blueprint:
        print("critical needs an accepted blueprint: stop and ask the user to run /blueprint")


def command_approve(args):
    refused = sorted(set(args.publish) - set(PUBLICATION))
    if refused:
        raise policy.PolicyError(f"not an approvable publication action: {', '.join(refused)}; "
                                 "merge and deploy need their own authorization")
    with locked_run(run_dir(args)) as run:
        if not gates.scope_current(run) or not run["profile"]:
            raise policy.PolicyError("record scope and profile before approval")
        run["approval"] = {"scope_sha256": run["scope"]["sha256"], "publication": sorted(set(args.publish))}
    print(f"approved; publication: {', '.join(sorted(set(args.publish))) or 'none'}")


def command_workspace(args):
    with locked_run(run_dir(args)) as run:
        require_approval(run)
        worktree = gates.git(args.path, "rev-parse", "--show-toplevel")
        if common_dir(worktree) != common_dir(run["repo"]["path"]):
            raise policy.PolicyError(f"{worktree} is not a worktree of {run['repo']['path']}")
        if gates.git(worktree, "rev-parse", "--path-format=absolute", "--git-dir") == common_dir(worktree):
            raise policy.PolicyError(f"{worktree} is the main checkout; use a linked worktree")
        branch = gates.git(worktree, "symbolic-ref", "-q", "--short", "HEAD", check=False)
        if not branch or branch == run["repo"]["base_ref"].partition("/")[2]:
            raise policy.PolicyError(f"{worktree} must be on a task branch")
        run["repo"].update(worktree=worktree, branch=branch)
        if args.refresh_base:
            gates.fetch_base(run)
            tip = gates.git(worktree, "rev-parse", "--verify", f"{run['repo']['base_ref']}^{{commit}}")
            if gates.git(worktree, "merge-base", tip, "HEAD") != tip:
                raise policy.PolicyError(f"merge {run['repo']['base_ref']} into {branch} before refreshing")
            run["repo"]["base_sha"] = tip
    print(f"workspace {worktree} on {branch}, base {run['repo']['base_sha']}")


def command_adopt(args):
    with locked_run(run_dir(args)) as run:
        require_approval(run)
        worktree = require_worktree(run)
        if run["evidence"]["implement"]:
            raise policy.PolicyError("this run already has implementation evidence")
        if not gates.commits_ahead(worktree, run["repo"]["base_sha"]):
            raise policy.PolicyError("no commits beyond the base to adopt")
        run["evidence"]["implement"] = {"scope_sha256": run["scope"]["sha256"], "head": gates.head(worktree),
                                        "adopted": True}
        if run["profile"].get("name") == "fast":
            run["profile"].update(name="standard", overridden=False, reason="")
    print("adopted existing commits; profile is at least standard")


def command_route(args):
    run = read_run(run_dir(args))
    placeholders = {name: f"<{name}>" for name in ("schema_json", "schema_path", "qa_dir", "inputs_dir", "skills_dir")}
    route = policy.resolve_route(load_rules(run), args.role, args.access, placeholders)
    print(json.dumps(vars(route), indent=2))


def command_brief(args):
    directory = run_dir(args)
    run = read_run(directory)
    if not gates.scope_current(run):
        raise policy.PolicyError("record the current scope first")
    print(make_brief(directory, run, load_rules(run), args.role, notes=args.note))


def tail(path):
    lines = []
    for name in (path, Path(f"{path}.err")):
        lines += name.read_text(encoding="utf-8", errors="replace").splitlines() if name.is_file() else []
    return "\n".join(lines[-TAIL_LINES:])


def run_checks(directory, commands, worktree, timeout):
    """Run every mandatory command, printing output only for failures."""
    results = []
    for command in commands:
        log = next_number(directory / "logs", "check.log")
        outcome = harness.run_process(["bash", "-c", command], "", worktree, timeout, log)
        passed = outcome["exit_code"] == 0 and not outcome["timed_out"]
        results.append({"command": command, "exit_code": outcome["exit_code"], "timed_out": outcome["timed_out"],
                        "seconds": outcome["seconds"], "log": str(log)})
        print(f"{'ok' if passed else 'FAILED'}: {command} "
              f"(exit {outcome['exit_code']}, {outcome['seconds']}s, log {log})")
        if not passed:
            print(tail(log))
    return results


def command_verify(args):
    directory = run_dir(args)
    run = read_run(directory)
    require_approval(run)
    worktree = require_worktree(run)
    changed = gates.dirty(worktree)
    if changed:
        raise policy.PolicyError(f"commit or remove before verifying: {', '.join(changed)}")
    before, commit = gates.fingerprint(run), gates.head(worktree)
    results = run_checks(directory, run["scope"]["checks"], worktree, load_rules(run)["timeouts"]["check_seconds"])
    passed = all(item["exit_code"] == 0 and not item["timed_out"] for item in results)
    with locked_run(directory) as run:
        mutated = gates.dirty(worktree)
        if mutated:
            print(f"checks changed the worktree: {', '.join(mutated)}")
        if gates.head(worktree) != commit or gates.fingerprint(run) != before:
            mutated.append("HEAD or scope")
            print(f"HEAD or scope moved during checks: started at {commit}, now {gates.head(worktree)}")
        passed = passed and not mutated
        run["evidence"]["checks"] = {"fingerprint": before, "head": commit, "passed": passed, "commands": results}
        if passed:
            run["failures"]["checks"] = 0
    return 0 if passed else 1


def command_finding(args):
    with locked_run(run_dir(args)) as run:
        if args.add:
            finding = add_finding(run, args.gate, args.add, severity=args.severity)
        else:
            if not args.finding or not args.status:
                raise policy.PolicyError("give --add, or --finding with --status")
            finding = find_finding(run, args.finding)
            if args.status == "open":
                reopen(finding)
            elif not args.evidence:
                raise policy.PolicyError(f"marking a finding {args.status} needs --evidence")
            else:
                finding.update(status=args.status, evidence=args.evidence)
                finding.pop("challenge", None)
        review = run["evidence"]["review"]
        if review and gates.review_passes(run, review):
            run["failures"]["review"] = 0
    print(f"{finding['id']} {finding['status']}")


def command_pr(args):
    with locked_run(run_dir(args)) as run:
        require_worktree(run)
        run["pr"] = {"number": args.number, "url": args.url, "head": args.head}
    print(f"recorded PR {args.number} at {args.head}")


def command_block(args):
    with locked_run(run_dir(args)) as run:
        run["blockers"].append(args.reason)
    print(f"blocked: {args.reason}")


def command_unblock(args):
    with locked_run(run_dir(args)) as run:
        run["unblocks"].append({"reason": args.reason, "cleared": run["blockers"]})
        run["blockers"] = []
        run["failures"] = {"checks": 0, "review": 0, "qa": 0}
        for finding in run["findings"]:
            finding["reopened"] = 0
    print("unblocked; retry counters reset")


def summarize(run):
    gates.fetch_base(run)
    states = gates.stages(run)
    return {"profile": run["profile"].get("name", ""), "stages": states, "next": gates.next_stage(states),
            "drift": gates.base_drift(run), "blockers": run["blockers"],
            "open_findings": [finding["id"] for finding in run["findings"] if finding["status"] == "open"]}


def command_status(args):
    summary = summarize(read_run(run_dir(args)))
    if getattr(args, "json", False):
        print(json.dumps(summary, indent=2))
        return
    print(f"profile: {summary['profile'] or 'not set'}")
    for stage, state in summary["stages"].items():
        print(f"{stage}: {state}")
    print(f"next: {summary['next']}")
    print(f"open findings: {', '.join(summary['open_findings']) or 'none'}")
    print(f"blockers: {'; '.join(summary['blockers']) or 'none'}")
    if summary["drift"]["moved"]:
        print(f"base moved; overlap: {', '.join(summary['drift']['overlap']) or 'none'}")


def verdict_label(run):
    label = policy.LABELS[run["profile"]["name"]]
    return f"{label} (local, unpublished)" if run["repo"]["local"] else label


def command_gate(args):
    run = read_run(run_dir(args))
    gates.fetch_base(run)
    failures = gates.gate_failures(run, load_rules(run))
    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        return 1
    print(f"gate passed: {verdict_label(run)}")
    return 0


def usage_lines(calls):
    totals = {}
    for call in calls:
        key = (call["role"], call["model"])
        total = totals.setdefault(key, {"calls": 0, "failed": 0, "in": 0, "cached": 0, "out": 0,
                                        "seconds": 0.0, "cost": 0.0})
        tokens = call.get("tokens", {})
        total["calls"] += 1
        total["failed"] += call["status"] != "ok"
        total["in"] += tokens.get("input", 0) + tokens.get("cache_write", 0)
        total["cached"] += tokens.get("cache_read", 0)
        total["out"] += tokens.get("output", 0)
        total["seconds"] += call.get("seconds", 0)
        total["cost"] += call.get("cost_usd") or 0
    return [f"- {role} {model}: {t['calls']} call(s), {t['failed']} failed, {t['in']} in, {t['cached']} cached, "
            f"{t['out']} out, {t['seconds']:.0f}s" + (f", ${t['cost']:.2f}" if t["cost"] else "")
            for (role, model), t in totals.items()]


def command_report(args):
    run = read_run(run_dir(args))
    gates.fetch_base(run)
    profile = run["profile"]
    failures = gates.gate_failures(run, load_rules(run))
    lines = [f"# {run['task']['title'] or run['task']['id']}",
             f"Result: {verdict_label(run) if not failures else 'incomplete, not verified'}",
             f"Profile: {profile.get('name', 'not set')}"]
    if profile.get("overridden"):
        lines.append(f"Override from {profile['recommended']}: {profile['reason']}")
    lines += [f"- {stage}: {state}" for stage, state in gates.stages(run).items()]
    lines += [f"- outstanding: {failure}" for failure in failures]
    review = run["evidence"]["review"]
    if review:
        lines.append(f"Review rounds: {review['round']}")
    for finding in run["findings"]:
        challenged = finding.get("challenge")
        note = "" if not challenged else f" (challenge {'agreed' if challenged['agreed'] else 'disagreed'})"
        lines.append(f"- {finding['id']} {finding['status']}{note}: {finding['detail']}"
                     + (f" | {finding['evidence']}" if finding["evidence"] else ""))
    lines += [f"- unblocked: {item['reason']} (was: {'; '.join(item['cleared'])})" for item in run["unblocks"]]
    lines += usage_lines(run["calls"])
    if run["pr"]["url"]:
        lines.append(f"PR: {run['pr']['url']} at {run['pr']['head']}")
    print("\n".join(lines))


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--task", required=True, help="stable task id")
    common.add_argument("--repo", default=".", help="repository or one of its worktrees")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, handler):
        sub = commands.add_parser(name, parents=[common])
        sub.set_defaults(handler=handler)
        return sub

    init = add("init", command_init)
    init.add_argument("--source", default="")
    init.add_argument("--title", default="")
    init.add_argument("--base-ref")
    init.add_argument("--push-remote", help="default origin")
    init.add_argument("--local", action="store_true", help="never publish; the report says so")
    add("scope", command_scope).add_argument("--file", required=True)
    profile = add("profile", command_profile)
    profile.add_argument("--change", action="append", default=[], metavar="PATH:LINES")
    profile.add_argument("--flag", action="append", default=[], choices=policy.CRITICAL_FLAGS)
    profile.add_argument("--override", choices=policy.PROFILES)
    profile.add_argument("--reason", default="")
    add("approve", command_approve).add_argument("--publish", action="append", default=[])
    workspace = add("workspace", command_workspace)
    workspace.add_argument("--path", required=True)
    workspace.add_argument("--refresh-base", action="store_true")
    add("adopt", command_adopt)
    route = add("route", command_route)
    route.add_argument("--role", required=True)
    route.add_argument("--access", required=True, choices=("read", "write", "execute"))
    brief_command = add("brief", command_brief)
    brief_command.add_argument("--role", required=True, choices=brief.COMPANIONS)
    brief_command.add_argument("--note", action="append", default=[])
    add("verify", command_verify)
    send = add("dispatch", dispatch.command_dispatch)
    send.add_argument("--role", required=True, choices=("implement", "review", "qa", "mechanical"))
    send.add_argument("--fixes", choices=("checks", "review", "qa", "feedback"))
    send.add_argument("--challenge", metavar="FINDING")
    send.add_argument("--note", action="append", default=[])
    add("qa", dispatch.command_qa)
    finding = add("finding", command_finding)
    finding.add_argument("--add")
    finding.add_argument("--gate", default="feedback")
    finding.add_argument("--severity", default="", choices=("", *SEVERITIES))
    finding.add_argument("--finding", metavar="FINDING")
    finding.add_argument("--status", choices=("open", "fixed", "rejected"))
    finding.add_argument("--evidence", default="")
    pr = add("pr", command_pr)
    pr.add_argument("--number", type=int, required=True)
    pr.add_argument("--url", required=True)
    pr.add_argument("--head", required=True)
    add("block", command_block).add_argument("--reason", required=True)
    add("unblock", command_unblock).add_argument("--reason", required=True)
    add("status", command_status).add_argument("--json", action="store_true")
    add("gate", command_gate)
    add("report", command_report)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args) or 0
    except (policy.PolicyError, OSError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
