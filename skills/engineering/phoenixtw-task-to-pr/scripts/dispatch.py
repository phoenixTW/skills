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
import policy
from store import (add_finding, find_finding, load_rules, locked_run, make_brief, next_number, read_run, reopen,
                   require_approval, require_worktree, run_dir)


SCHEMA = brief.SKILL_DIR / "references/review.schema.json"
COUNTED_FIXES = ("checks", "qa")
ACCESS = {"implement": "write", "mechanical": "write", "review": "read", "qa": "execute"}


def block(run, reason):
    if reason not in run["blockers"]:
        run["blockers"].append(reason)


def most_reopened(run):
    return max(run["findings"], key=lambda finding: finding["reopened"], default=None)


def choose_role(run, rules, args):
    """Return the policy role for this dispatch, or record why the ladder is spent."""
    profile = run["profile"]["name"]
    if args.role == "mechanical":
        return "mechanical"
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
    if args.fixes in COUNTED_FIXES:
        attempt = run["failures"][args.fixes] + 1
        role = policy.implementer_role(rules, profile, args.fixes, attempt)
    elif args.fixes == "review":
        role = policy.implementer_role(rules, profile, "review", rounds, reopens)
    else:
        role = policy.implementer_role(rules, profile, None, 0)
    if role is None:
        block(run, f"{args.fixes} repair ladder spent")
    return role


def preconditions(run, args):
    require_approval(run)
    worktree = require_worktree(run)
    if run["blockers"]:
        raise policy.PolicyError(f"run is blocked: {'; '.join(run['blockers'])}; unblock on the user's say")
    if run["profile"].get("name") == "critical" and not run["scope"]["blueprint"]["path"]:
        raise policy.PolicyError("critical needs an accepted blueprint: ask the user to run /blueprint")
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


def command_dispatch(args):
    directory = run_dir(args)
    if args.challenge and args.role != "review" or args.fixes and args.role != "implement":
        raise policy.PolicyError("--challenge goes with --role review and --fixes with --role implement")
    with locked_run(directory) as run:
        worktree = preconditions(run, args)
        rules = load_rules(run)
        role = choose_role(run, rules, args)
    if role is None:
        raise policy.PolicyError(f"run is now blocked: {'; '.join(run['blockers'])}")
    head, before = gates.head(worktree), gates.fingerprint(run)
    extra, artifacts = extra_sections(directory, run, args, head)
    extra += failed_checks_note(run, args)
    prompt, _, _ = make_brief(directory, run, rules, role, notes=args.note, extra=extra)
    log = next_number(directory / "logs", f"{role}.jsonl")
    access = ACCESS[args.role]
    placeholders = {"schema_json": json.dumps(json.loads(SCHEMA.read_text())), "schema_path": str(SCHEMA),
                    "inputs_dir": str(directory / "inputs"), "skills_dir": str(brief.SKILL_DIR.parent),
                    **({"qa_dir": str(artifacts)} if artifacts else {})}
    route = policy.resolve_route(rules, role, access, placeholders)
    outcome = harness.invoke(route, prompt, worktree, rules["timeouts"]["dispatch_seconds"], log)
    with locked_run(directory) as run:
        findings = None
        if outcome["status"] == "ok" and args.role == "review":
            try:
                findings = harness.check_review(outcome.get("structured"), head)
                if gates.head(worktree) != head or gates.dirty(worktree, untracked=False):
                    raise ValueError("the worktree changed during review")
            except ValueError as error:
                findings = None
                outcome.update(status="failed", error=str(error))
        call = {key: value for key, value in outcome.items() if key not in ("message", "structured")}
        call.update(role=role, harness=route.harness, model=route.model, effort=route.effort, access=access,
                    log=str(log), head=head, fingerprint=before, artifact_dir=str(artifacts))
        run["calls"].append(call)
        record(run, args, outcome, findings, role=role, model=route.model, before=before, head=head)
    summary = f"{role} via {route.harness} {route.model} ({route.effort}): {outcome['status']} in {outcome['seconds']}s"
    if outcome["status"] != "ok":
        raise policy.PolicyError(f"{summary}; {outcome.get('error', 'see the log')}; log {log}")
    print(summary)
    if findings is None:
        print(outcome.get("message", ""))
    else:
        for finding in run["findings"]:
            if finding["status"] == "open":
                print(f"{finding['id']} [{finding['severity'] or finding['gate']}] {finding['detail']}")
        print(f"verdict: {'findings' if findings else 'clean'}")


def describe(item):
    return (f"{item['axis']} {item['location']}: {item['trigger']} -> {item['consequence']}. Fix: {item['fix']}")


def merge_finding(run, item):
    """Reuse the id of a finding reported again at the same axis and location."""
    for finding in run["findings"]:
        if (finding["axis"], finding["location"]) == (item["axis"], item["location"]):
            reopen(finding)
            finding.update(severity=item["severity"], detail=describe(item))
            return finding["id"]
    return add_finding(run, "review", describe(item), severity=item["severity"], location=item["location"],
                       axis=item["axis"])["id"]


def record(run, args, outcome, findings, *, role, model, before, head):
    attempted = outcome["status"] != "unavailable"
    if args.role in ("implement", "mechanical"):
        if args.fixes in COUNTED_FIXES and attempted:
            run["failures"][args.fixes] += 1
        if outcome["status"] == "ok":
            run["evidence"]["implement"] = {"scope_sha256": before["scope_sha256"],
                                            "head": gates.head(run["repo"]["worktree"])}
    if findings is None:
        return
    if args.challenge:
        finding = find_finding(run, args.challenge)
        if findings:
            reopen(finding)
        finding["challenge"] = {"agreed": not findings, "model": model, "head": head}
    else:
        identifiers = [merge_finding(run, item) for item in findings]
        previous = run["evidence"]["review"]
        run["evidence"]["review"] = {"fingerprint": before, "head": head, "model": model, "finding_ids": identifiers,
                                     "verdict": "findings" if findings else "clean",
                                     "round": previous.get("round", 0) + 1}
        run["failures"]["review"] = run["failures"]["review"] + 1 if findings else 0
        return
    review = run["evidence"]["review"]
    if review and gates.review_passes(run, review):
        run["failures"]["review"] = 0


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


def command_qa(args):
    """Record the Kiwi verdict of the latest QA dispatch for this scope and head."""
    directory = run_dir(args)
    run = read_run(directory)
    worktree = require_worktree(run)
    require_approval(run)
    head = gates.head(worktree)
    calls = [call for call in run["calls"] if call["role"] == "qa" and call["status"] == "ok"
             and call["head"] == head and call["fingerprint"]["scope_sha256"] == run["scope"]["sha256"]]
    if not calls:
        raise policy.PolicyError("no completed Kiwi run for this scope and head; use dispatch --role qa")
    call = calls[-1]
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
    verdict = "REJECTED" if reported == "CERTIFIED" and problems else reported
    with locked_run(directory) as run:
        run["evidence"]["qa"] = {"fingerprint": call["fingerprint"], "head": head, "verdict": verdict,
                                 "reported": reported, "problems": problems, "artifacts": str(artifacts)}
        if verdict == "CERTIFIED":
            run["failures"]["qa"] = 0
            for finding in run["findings"]:
                if finding["gate"] == "qa" and finding["status"] == "open":
                    finding.update(status="fixed", evidence=f"Kiwi CERTIFIED {head}")
        elif verdict == "FAILED":
            known = {finding["detail"] for finding in run["findings"]}
            for item in report.get("findings", []):
                if item.get("blocking") and item.get("summary") not in known:
                    add_finding(run, "qa", item.get("summary", item.get("id", "Kiwi finding")))
    print(f"Kiwi verdict: {verdict}" + "".join(f"\n- {problem}" for problem in problems))
    print(f"evidence: {artifacts}")
    return 0 if verdict == "CERTIFIED" else 1
