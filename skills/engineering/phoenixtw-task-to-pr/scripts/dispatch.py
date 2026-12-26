"""Send one stage to its model route and record only what actually happened."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import brief
import gates
import harness
import planning
import policy
from store import (add_finding, find_finding, load_rules, locked_run, make_brief, next_number, read_run, reopen,
                   require_approval, require_unblocked, require_worktree, run_dir)


SCHEMA = brief.SKILL_DIR / "references/review.schema.json"
COUNTED_FIXES = ("checks", "qa")
PLAN_REFUSAL = "critical auto runs need a passing plan review; run review-plan"
ACCESS = {"implement": "write", "mechanical": "write", "review": "read", "qa": "execute"}


def block(run, reason):
    if reason not in run["blockers"]:
        run["blockers"].append(reason)


def most_reopened(run):
    return max(run["findings"], key=lambda finding: finding["reopened"], default=None)


def counted_gate(run, args):
    """Name the failing gate this repair counts against, or None."""
    if args.role not in ("implement", "mechanical"):
        return None
    if args.fixes in COUNTED_FIXES:
        return args.fixes
    if run["evidence"]["checks"].get("passed") is False:
        return "checks"
    return "qa" if run["evidence"]["qa"].get("verdict") == "FAILED" else None


def choose_role(run, rules, args):
    """Return the policy role for this dispatch, or record why the ladder is spent."""
    profile = run["profile"]["name"]
    if args.role == "mechanical" and profile == "critical":
        raise policy.PolicyError("critical work starts on the complex implementer; use --role implement")
    if args.role == "qa":
        return "qa"
    worst = most_reopened(run)
    reopens = worst["reopened"] if worst else 0
    rounds = run["failures"]["review"]
    if args.role == "review":
        if policy.implementer_role(rules, profile, "review", rounds, reopens) is None:
            detail = (f"finding {worst['id']} reopened {reopens} times" if reopens >= rules["retries"]["max_finding_reopens"]
                      else f"{rounds} non-clean rounds")
            block(run, f"review ladder spent: {detail}")
            return None
        return "review_critical" if profile == "critical" or args.challenge else "review"
    ladders = {}
    gate = counted_gate(run, args)
    if gate:
        ladders[gate] = policy.implementer_role(rules, profile, gate, run["failures"][gate] + 1)
    if args.fixes == "review":
        ladders["review"] = policy.implementer_role(rules, profile, "review", rounds, reopens)
    spent = [name for name, role in ladders.items() if role is None]
    if spent:
        block(run, f"{spent[0]} repair ladder spent")
        return None
    if args.role == "mechanical":
        return "mechanical"
    roles = list(ladders.values()) or [policy.implementer_role(rules, profile, None, 0)]
    return "implement_complex" if "implement_complex" in roles else roles[0]


def preconditions(run, args):
    require_approval(run)
    worktree = require_worktree(run)
    require_unblocked(run)
    if run["profile"].get("name") == "critical" and not run["scope"]["blueprint"]["path"]:
        raise policy.PolicyError("critical needs an accepted blueprint: ask the user to run /blueprint")
    if not gates.plan_reviewed(run):
        raise policy.PolicyError(PLAN_REFUSAL)
    if args.role in ("review", "qa"):
        if not gates.commits_ahead(worktree, run["repo"]["base_sha"]):
            raise policy.PolicyError("commit the change before review or QA")
        changed = gates.dirty(worktree, untracked=args.role == "qa")
        if changed:
            raise policy.PolicyError(f"commit or remove first: {', '.join(changed)}")
    if args.role == "qa":
        waiting = [gate for gate in ("checks", "review") if gates.evidence_state(run, gate) != "done"]
        if waiting:
            raise policy.PolicyError(f"Kiwi waits for passing {' and '.join(waiting)}; run verify and review first")
    if args.challenge and find_finding(run, args.challenge)["status"] != "rejected":
        raise policy.PolicyError("only a rejected finding can be challenged")
    return worktree


def extra_sections(directory, run, args, head):
    """Return the role-specific brief sections and the QA artifact directory."""
    if args.challenge:
        finding = find_finding(run, args.challenge)
        return [f"## Challenge\nA rejection needs a second opinion. Try to refute it for {finding['id']}: "
                f"{finding['detail']}\nRejection evidence: {finding['evidence']}\n"
                "Answer verdict clean only if the rejection holds; otherwise report the finding.\n"], ""
    if args.role != "qa":
        return [f"## Fixing\nAddress the outstanding {args.fixes} results.\n"] if args.fixes else [], ""
    artifacts = next_number(directory / "qa", "attempt")
    artifacts.unlink()
    artifacts.mkdir()
    expectation = artifacts / "expectation.md"
    shutil.copyfile(directory / "qa/expectation.md", expectation)
    skill = kiwi_dir()
    return [f"## Certification\nSkill: {skill / 'SKILL.md'}\nCandidate: {head}\n"
            f"Expectation: {expectation} sha256={gates.file_sha(expectation)}\n"
            f"Artifact directory: {artifacts}\nThe coordinator retains this session's native event trace.\n"], artifacts


def failed_checks_note(run, args):
    if args.fixes != "checks":
        return []
    failed = [item for item in run["evidence"]["checks"].get("commands", []) if item["exit_code"] != 0]
    return [f"## Failed checks\n" + "".join(f"- `{item['command']}` exit {item['exit_code']}, log {item['log']}\n"
                                           for item in failed)] if failed else []


def invoke_route(directory, rules, route_role, role, access, prompt, cwd, extra=()):
    """Run one configured route; return the call to record and its outcome."""
    log = next_number(directory / "logs", f"{role}.jsonl")
    placeholders = {"schema_json": json.dumps(json.loads(SCHEMA.read_text())), "schema_path": str(SCHEMA),
                    "inputs_dir": str(directory / "inputs"), "skills_dir": str(brief.SKILL_DIR.parent),
                    **dict(extra)}
    route = policy.resolve_route(rules, route_role, access, placeholders)
    outcome = harness.invoke(route, prompt, cwd, rules["timeouts"]["dispatch_seconds"], log)
    call = {"role": role, "harness": route.harness, "model": route.model, "effort": route.effort,
            "access": access, "log": str(log)}
    return call, outcome


def send(directory, run, rules, role, args):
    """Run the role's route on a fresh brief; return what a record needs."""
    worktree = run["repo"]["worktree"]
    head, before = gates.head(worktree), gates.fingerprint(run)
    extra, artifacts = extra_sections(directory, run, args, head)
    extra += failed_checks_note(run, args)
    prompt = make_brief(directory, run, rules, role, notes=args.note, extra=extra)
    call, outcome = invoke_route(directory, rules, role, role, ACCESS[args.role], prompt, worktree,
                                 {"qa_dir": str(artifacts)} if artifacts else {})
    return {**call, "head": head, "fingerprint": before, "artifact_dir": str(artifacts)}, outcome


def add_call(run, call, outcome):
    call.update({key: value for key, value in outcome.items() if key not in ("message", "structured")})
    run["calls"].append(call)


def call_summary(call, outcome):
    return f"{call['role']} via {call['harness']} {call['model']} ({call['effort']}): {outcome['status']} " \
           f"in {outcome['seconds']}s"


def require_ok(call, outcome):
    if outcome["status"] != "ok":
        raise policy.PolicyError(f"{call_summary(call, outcome)}; {outcome.get('error', 'see the log')}; "
                                 f"log {call['log']}")


def check_unchanged(run, args, call):
    """A review or QA worker must leave the code and requirements as it found them."""
    worktree = run["repo"]["worktree"]
    moved = gates.head(worktree) != call["head"] or gates.fingerprint(run) != call["fingerprint"]
    if moved or gates.dirty(worktree, untracked=args.role == "qa"):
        raise ValueError(f"the worktree changed during {args.role}")


def settle(run, args, call, outcome):
    """Return review findings, failing the outcome when it cannot be trusted."""
    if outcome["status"] != "ok" or args.role not in ("review", "qa"):
        return None
    try:
        findings = harness.check_review(outcome.get("structured"), call["head"]) if args.role == "review" else None
        check_unchanged(run, args, call)
    except ValueError as error:
        outcome.update(status="failed", error=str(error))
        return None
    return findings


def command_dispatch(args):
    directory = run_dir(args)
    if args.challenge and args.role != "review" or args.fixes and args.role != "implement":
        raise policy.PolicyError("--challenge goes with --role review and --fixes with --role implement")
    with locked_run(directory) as run:
        preconditions(run, args)
        rules = load_rules(run)
        gate = counted_gate(run, args)
        role = choose_role(run, rules, args)
    if role is None:
        raise policy.PolicyError(f"run is now blocked: {'; '.join(run['blockers'])}")
    call, outcome = send(directory, run, rules, role, args)
    with locked_run(directory) as run:
        findings = settle(run, args, call, outcome)
        add_call(run, call, outcome)
        record(run, args, call, outcome, findings, gate)
    require_ok(call, outcome)
    print(call_summary(call, outcome))
    report(run, outcome, findings)


def report(run, outcome, findings):
    if findings is None:
        print(outcome.get("message", ""))
        return
    for finding in run["findings"]:
        if finding["status"] == "open":
            print(f"{finding['id']} [{finding['severity'] or finding['gate']}] {finding['detail']}")
    print(f"verdict: {'findings' if findings else 'clean'}")


def finding_detail(item):
    return (f"{item['axis']} {item['location']}: {item['trigger']} -> {item['consequence']}. Fix: {item['fix']}")


def merge_finding(run, item, claimed):
    """Reuse the id of an earlier report at this axis and location, never downgrading it."""
    matches = [finding for finding in run["findings"] if finding["id"] not in claimed
               and (finding["axis"], finding["location"]) == (item["axis"], item["location"])]
    matches.sort(key=lambda finding: finding["severity"] != item["severity"])
    if not matches:
        return add_finding(run, "review", finding_detail(item), severity=item["severity"], location=item["location"],
                           axis=item["axis"])["id"]
    finding = matches[0]
    reopen(finding)
    finding.update(severity=min(finding["severity"], item["severity"]), detail=finding_detail(item))
    return finding["id"]


def record_review(run, args, call, findings, uncovered):
    if args.challenge:
        finding = find_finding(run, args.challenge)
        if findings:
            reopen(finding)
        finding["challenge"] = {"agreed": not findings, "model": call["model"], "head": call["head"]}
        review = run["evidence"]["review"]
        if review and gates.review_passes(run, review):
            run["failures"]["review"] = 0
        return
    identifiers = []
    for item in findings:
        identifiers.append(merge_finding(run, item, identifiers))
    previous = run["evidence"]["review"]
    run["evidence"]["review"] = {"fingerprint": call["fingerprint"], "head": call["head"], "model": call["model"],
                                 "role": call["role"], "finding_ids": identifiers,
                                 "verdict": "findings" if findings else "clean", "uncovered": uncovered,
                                 "round": previous.get("round", 0) + 1}
    run["failures"]["review"] = run["failures"]["review"] + 1 if findings else 0


def record(run, args, call, outcome, findings, gate):
    if gate and call["status"] != "unavailable":
        run["failures"][gate] += 1
    if args.role in ("implement", "mechanical") and call["status"] == "ok":
        adopted = run["evidence"]["implement"].get("adopted", False)
        run["evidence"]["implement"] = {"scope_sha256": call["fingerprint"]["scope_sha256"],
                                        "head": gates.head(run["repo"]["worktree"]), "adopted": adopted}
    if findings is not None:
        record_review(run, args, call, findings, outcome["structured"].get("uncovered", []))


def kiwi_dir():
    override = os.environ.get("PHOENIXTW_QA_SKILL")
    if override:
        return Path(override)
    skill = brief.companion_path("qa")
    if not skill:
        raise policy.PolicyError("the qa skill is not installed next to this skill")
    return skill.parent


def validator_command(script):
    python = os.environ.get("PHOENIXTW_QA_PYTHON")
    if python:
        return [python, str(script)]
    if not importlib.util.find_spec("jsonschema") and shutil.which("uv"):
        return ["uv", "run", "--script", str(script)]
    return [sys.executable, str(script)]


def read_report(artifacts):
    try:
        report = json.loads((artifacts / "qa-report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return report if isinstance(report, dict) else {}


def reported_scenarios(report):
    """Return the report's scenario entries, skipping anything malformed."""
    entries = report.get("scenarios")
    entries = entries if isinstance(entries, list) else []
    return [entry for entry in entries if isinstance(entry, dict) and isinstance(entry.get("id"), str)]


def scenario_problems(expected, report):
    """Name every scope scenario the report does not prove as a passed, required one."""
    required = report.get("required_scenario_ids")
    required = required if isinstance(required, list) else []
    entries = {entry["id"]: entry for entry in reported_scenarios(report)}
    problems = []
    for key in (item["id"] for item in expected):
        entry = entries.get(key)
        if not entry:
            problems.append(f"scenario {key} is missing from the report")
        elif key not in required or entry.get("required") is not True:
            problems.append(f"scenario {key} is not required")
        elif entry.get("status") != "passed":
            problems.append(f"scenario {key} is {entry.get('status')}")
    return problems


def reported_findings(report):
    """Return the report's findings, skipping anything malformed."""
    entries = report.get("findings")
    return [entry for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []


def noted_findings(report):
    """Return the summaries of findings that did not block certification."""
    return [str(item.get("summary") or item.get("id") or "Kiwi finding")
            for item in reported_findings(report) if item.get("blocking") is False]


def judge_report(directory, run, call):
    """Return the Kiwi report of one call and the evidence it supports."""
    worktree, head = run["repo"]["worktree"], call["head"]
    artifacts = Path(call["artifact_dir"])
    command = validator_command(kiwi_dir() / "scripts/validate.py")
    result = subprocess.run([*command, str(artifacts), "--trace", call["log"]], capture_output=True, text=True)
    reported = result.stdout.partition(":")[0].strip() if result.returncode == 0 else "INVALID"
    report = read_report(artifacts)
    problems = [] if result.returncode == 0 else [result.stderr.strip() or "validator failed"]
    if reported == "CERTIFIED":
        if not any(repo.get("candidate_revision") == head for repo in report.get("repositories", [])):
            problems.append(f"report does not certify candidate {head}")
        if report.get("blueprint", {}).get("sha256") != gates.file_sha(directory / "qa/expectation.md"):
            problems.append("report was not checked against the current expectation")
        if gates.dirty(worktree):
            problems.append("the worktree changed during QA")
        problems += scenario_problems(run["scope"].get("scenarios", []), report)
    verdict = "REJECTED" if reported == "CERTIFIED" and problems else reported
    entries = [{key: str(entry.get(key, "")) for key in ("id", "status", "observed")}
               for entry in reported_scenarios(report)]
    return report, {"fingerprint": call["fingerprint"], "head": head, "verdict": verdict, "reported": reported,
                    "problems": problems, "artifacts": str(artifacts), "scenarios": entries,
                    "noted": noted_findings(report)}


def record_qa(run, report, evidence):
    """Store the verdict, scenario statuses and the findings it opens or closes."""
    run["evidence"]["qa"] = evidence
    verdict = evidence["verdict"]
    if verdict not in ("INVALID", "REJECTED"):
        planning.record_statuses(run, evidence["scenarios"])
    if verdict == "CERTIFIED":
        run["failures"]["qa"] = 0
        for finding in run["findings"]:
            if finding["gate"] == "qa" and finding["status"] == "open":
                finding.update(status="fixed", evidence=f"Kiwi CERTIFIED {evidence['head']}")
    elif verdict == "FAILED":
        known = {finding["detail"] for finding in run["findings"]}
        for item in reported_findings(report):
            if item.get("blocking") and item.get("summary") not in known:
                add_finding(run, "qa", item.get("summary", item.get("id", "Kiwi finding")))


def command_qa(args):
    """Record the Kiwi verdict of the latest QA dispatch for this scope and head."""
    directory = run_dir(args)
    run = read_run(directory)
    worktree = require_worktree(run)
    require_approval(run)
    call = gates.qa_call(run, gates.head(worktree))
    if not call:
        raise policy.PolicyError("no completed Kiwi run for this scope and head; use dispatch --role qa")
    report, evidence = judge_report(directory, run, call)
    with locked_run(directory) as run:
        record_qa(run, report, evidence)
    print(f"Kiwi verdict: {evidence['verdict']}" + "".join(f"\n- {problem}" for problem in evidence["problems"]))
    print(f"evidence: {evidence['artifacts']}")
    return 0 if evidence["verdict"] == "CERTIFIED" else 1


def plan_preconditions(run):
    if not gates.scope_current(run):
        raise policy.PolicyError("record the current scope first")
    if not run["scope"]["blueprint"]["path"]:
        raise policy.PolicyError("review-plan needs a blueprint in the current scope")
    require_unblocked(run)


def send_plan(directory, run, rules):
    """Ask the critical reviewer, read-only, to judge the blueprint."""
    worktree = gates.live_worktree(run)
    cwd = worktree or run["repo"]["path"]
    head = gates.head(worktree) if worktree else run["repo"]["base_sha"]
    before = {"tree": gates.git(cwd, "rev-parse", f"{head}^{{tree}}"), "scope_sha256": run["scope"]["sha256"],
              "base_sha": run["repo"]["base_sha"]}
    view = {**run, "repo": {**run["repo"], "worktree": worktree}}
    prompt = make_brief(directory, view, rules, "plan_review")
    call, outcome = invoke_route(directory, rules, "review_critical", "plan_review", "read", prompt, cwd)
    return {**call, "head": head, "fingerprint": before, "artifact_dir": ""}, outcome


def plan_findings(call, outcome):
    if outcome["status"] != "ok":
        return None
    try:
        return harness.check_review(outcome.get("structured"), call["head"])
    except ValueError as error:
        outcome.update(status="failed", error=str(error))
        return None


def record_plan(run, rules, call, findings):
    """Record the verdict; repeated failures in a row block the run."""
    passed = not any(item["severity"] in gates.BLOCKING_PRIORITIES for item in findings)
    previous = run["evidence"].get("plan", {})
    run["evidence"]["plan"] = {"scope_sha256": call["fingerprint"]["scope_sha256"], "passed": passed,
                               "findings": findings, "model": call["model"],
                               "round": previous.get("round", 0) + 1}
    failed = 0 if passed else run["failures"].get("plan", 0) + 1
    run["failures"]["plan"] = failed
    if failed >= rules["retries"]["max_review_rounds"]:
        block(run, f"plan review failed {failed} rounds")
    return passed


def command_review_plan(args):
    directory = run_dir(args)
    run = read_run(directory)
    plan_preconditions(run)
    rules = load_rules(run)
    call, outcome = send_plan(directory, run, rules)
    findings = plan_findings(call, outcome)
    with locked_run(directory) as run:
        add_call(run, call, outcome)
        passed = findings is not None and record_plan(run, rules, call, findings)
    require_ok(call, outcome)
    for item in findings:
        print(f"[{item['severity']}] {finding_detail(item)}")
    print(f"plan review: {'passed' if passed else 'failed'}")
    return 0 if passed else 1
