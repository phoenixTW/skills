#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema[format-nongpl]>=4.23,<5"]
# ///
"""Validate Kiwi report consistency and, when available, native delegation traces."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, ValidationError


ASSETS = Path(__file__).resolve().parents[1] / "assets"
REVIEW_IDS = {"qa-review-input", "qa-review", "qa-team"}
CORE = {"general", "automation", "summarizer"}


class QAValidationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise QAValidationError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_shape(value, name):
    try:
        Draft202012Validator(load(ASSETS / name), format_checker=Draft202012Validator.FORMAT_CHECKER).validate(value)
    except ValidationError as error:
        raise QAValidationError(f"Invalid {name} at {error.json_path}: {error.message}") from error


def indexed(items):
    result = {item["id"]: item for item in items}
    require(len(result) == len(items), "Duplicate QA IDs")
    return result


def verify_delegation(team, events):
    """Check role session/trace references against actual native host events."""
    parent = next((event.get("thread_id") for event in events if event.get("type") == "thread.started"), None)
    if parent:
        spawned = {}
        completed_wait = False
        completions = 0
        for event in events:
            item = event.get("item", {})
            if event.get("type") != "item.completed":
                continue
            if item.get("type") == "sub_agent_activity" and item.get("kind") == "completed":
                completions += 1
            if item.get("type") != "collab_tool_call" or item.get("status") != "completed" or item.get("sender_thread_id") != parent:
                continue
            if item.get("tool") == "spawn_agent":
                for child in item.get("receiver_thread_ids", []):
                    spawned[child] = item.get("id")
                completed_wait = False
            elif item.get("tool") in {"wait", "wait_agent"}:
                completed_wait = True
        # Some CLI versions omit prompt/result bodies in collab events. Verify the
        # observed child IDs and completions; the team record maps roles to outputs.
        require(completed_wait and completions >= len(team["roles"]) and all(
            role["session_id"] in spawned and role["trace_ref"] in {role["session_id"], spawned[role["session_id"]]}
            for role in team["roles"]), "QA independent delegation is missing from the actual Codex transcript")
        return
    starts = {event.get("task_id"): event.get("tool_use_id") for event in events
              if event.get("type") == "system" and event.get("subtype") == "task_started" and event.get("task_type") == "local_agent"}
    finished = {event.get("task_id") for event in events if event.get("type") == "system"
                and event.get("subtype") == "task_notification" and event.get("status") == "completed"}
    require(all(role["session_id"] in starts and role["session_id"] in finished and
                role["trace_ref"] in {role["session_id"], starts[role["session_id"]]} for role in team["roles"]),
            "QA independent delegation is missing from the actual Claude transcript")


def verify_review(directory, report, artifacts, verdict, events=None):
    require(REVIEW_IDS <= artifacts.keys(), "QA independent review artifacts are missing")
    for key in REVIEW_IDS:
        require(artifacts[key]["path"] == key + ".json" and artifacts[key]["kind"] == "other", f"Invalid QA review artifact: {key}")
    review = load(directory / "qa-review.json")
    team = load(directory / "qa-team.json")
    validate_shape(review, "qa-review.schema.json")
    validate_shape(team, "qa-team.schema.json")
    ready = verdict == "CERTIFIED"
    require(review["verdict"] == verdict, "QA summarizer did not certify the candidate" if ready else "QA non-ready verdict disagrees with findings")
    require(review["reviewed_snapshot_sha256"] == artifacts["qa-review-input"]["sha256"], "QA reviewer snapshot hash mismatch")
    draft = load(directory / "qa-review-input.json")
    reviewed = {**report, "recommendation": draft.get("recommendation"),
                "artifacts": [item for item in report["artifacts"] if item["id"] not in REVIEW_IDS]}
    validate_shape(draft, "qa-report.schema.json")
    require(draft == reviewed, "QA report changed after independent review")

    roles = {entry["role"]: entry for entry in team["roles"]}
    required_specialists = {name for name, decision in review["specialists"].items() if decision["applicability"] == "required"}
    required_roles = CORE | required_specialists
    require(len(roles) == len(team["roles"]) and (not ready or required_roles <= roles.keys()), "QA required independent role is missing or duplicated")
    require(len({role["session_id"] for role in roles.values()}) == len(roles), "QA roles must use distinct independent sessions")
    require(len({role["output_id"] for role in roles.values()}) == len(roles), "QA roles must retain distinct outputs")
    require("summarizer" in roles and roles["summarizer"]["output_id"] == "qa-review", "QA summarizer output reference mismatch")
    require(all(role["output_id"] in artifacts and role["output_id"] not in REVIEW_IDS for name, role in roles.items() if name != "summarizer"), "QA role output is missing")
    output_paths = {(directory / artifacts[role["output_id"]]["path"]).resolve() for role in roles.values()}
    require(len(output_paths) == len(roles) and all(path.stat().st_size for path in output_paths), "QA roles share output paths or have empty outputs")
    if events is not None:
        verify_delegation(team, events)

    def evidence(disposition, label):
        require(set(disposition["evidence_ids"]) <= artifacts.keys(), f"QA review references missing evidence: {label}")

    def accepted(disposition, label, output_id=None):
        evidence(disposition, label)
        require(disposition["disposition"] == "accepted", f"QA review did not accept {label}")
        if output_id:
            require(output_id in disposition["evidence_ids"], f"QA review lacks role evidence: {label}")

    for name, disposition in review["core"].items():
        evidence(disposition, name)
        if ready:
            accepted(disposition, name, roles[name]["output_id"])
    for name, decision in review["specialists"].items():
        if ready and name in required_specialists:
            accepted(decision, name, roles[name]["output_id"])
        else:
            evidence(decision, name)
            if ready and decision["applicability"] == "not_applicable":
                accepted(decision, name)
            elif ready and decision["disposition"] == "accepted":
                require(name in roles, f"QA accepted advisory review has no independent role: {name}")
                accepted(decision, name, roles[name]["output_id"])
    for collection in ("scenarios", "checks", "findings"):
        entries = indexed(report[collection])
        dispositions = review[collection]
        require(entries.keys() == dispositions.keys(), f"QA review did not account for every {collection} entry")
        for key, entry in entries.items():
            disposition = dispositions[key]
            evidence(disposition, key)
            if ready and (collection == "findings" or entry["required"]):
                accepted(disposition, key)
                # Unreproduced nonblocking findings may lack runtime evidence.
                if entry["evidence_ids"]:
                    require(set(disposition["evidence_ids"]) & set(entry["evidence_ids"]), f"QA review lacks inspected evidence: {key}")
    for rework in team["rework"]:
        require(set(rework["prior_output_ids"]) <= artifacts.keys(), "QA rework history lacks retained outputs")
        require(not ready or rework["status"] == "resolved" or rework["role"] not in required_roles, "QA required rework is unresolved")
    if verdict == "FAILED":
        require(any(is_confirmed_failure(finding) and review["findings"][finding["id"]]["disposition"] == "accepted" and
                    set(finding["evidence_ids"]) & set(review["findings"][finding["id"]]["evidence_ids"])
                    for finding in report["findings"]), "QA reviewer did not accept a confirmed blocking finding")


def is_confirmed_failure(finding):
    return (finding["blocking"] and finding["kind"] in {"defect", "coverage_gap"} and
            finding["reproduction"]["status"] == "reproduced" and finding["evidence_ids"])


def validate_report(directory, events=None, *, proposed=None):
    """Check report shape, evidence, candidate bindings and certification records."""
    directory = directory.resolve()
    report = load(directory / "qa-report.json") if proposed is None else proposed
    validate_shape(report, "qa-report.schema.json")
    scenarios, checks, findings, artifacts = (indexed(report[key]) for key in ("scenarios", "checks", "findings", "artifacts"))
    required = {key for key, scenario in scenarios.items() if scenario["required"]}
    require(required == set(report["required_scenario_ids"]), "QA required scenario inventory differs")
    nonempty = set()
    for artifact in artifacts.values():
        path = (directory / artifact["path"]).resolve()
        require(path.is_relative_to(directory) and path.is_file() and digest(path) == artifact["sha256"], "QA evidence is missing, external or changed")
        if path.stat().st_size:
            nonempty.add(artifact["id"])
        else:
            require(artifact["kind"] == "command_log", "QA evidence artifact is empty")
    ready = report["recommendation"] == "ready"
    for name in (("qa-plan.md", "qa-report.md") if proposed is None else ("qa-plan.md",)):
        require((directory / name).is_file() and (directory / name).stat().st_size, f"Missing {name}")
    if ready:
        require(any(item["kind"] == "qa_plan" and (directory / item["path"]).resolve() == directory / "qa-plan.md" for item in artifacts.values()), "QA reviewed plan is missing from retained artifacts")
        expectation = (directory / report["blueprint"]["path"]).resolve()
        require(expectation.is_file() and digest(expectation) == report["blueprint"]["sha256"], "QA expectation snapshot changed or missing")
        if report["schema_version"] == 1:
            require(all(repo["source_unchanged"] and repo["candidate_revision"] == repo["observed_revision"] and repo["source_state_before"] == repo["source_state_after"] for repo in report["repositories"]), "QA candidate source changed or is unproven")
        else:
            standalone = report["standalone"]
            require(standalone["candidate_identity"] == standalone["observed_identity_before"] == standalone["observed_identity_after"], "QA standalone candidate identity changed")

    def references(ids, items, label):
        require(set(ids) <= items.keys(), f"QA references missing {label}")

    def check_passed(key):
        check = checks[key]
        return (check["required"] and check["executed"] and check["status"] == "passed" and
                check["exit_status"] == 0 and check["test_refs"] and check["evidence_ids"] and
                any(item in nonempty and artifacts[item]["kind"] in {"command_log", "response", "screenshot", "trace"} for item in check["evidence_ids"]))

    for check in checks.values():
        references(check["evidence_ids"], artifacts, "check evidence")
        if ready and check["required"]:
            require(check_passed(check["id"]), f"QA check {check['id']} did not execute successfully")
    for finding in findings.values():
        references(finding["evidence_ids"], artifacts, "finding evidence")
        references(finding["scenario_ids"], scenarios, "finding scenario")
        if is_confirmed_failure(finding):
            require(set(finding["evidence_ids"]) & nonempty, "QA confirmed blocking finding lacks nonempty evidence")
    for key, scenario in scenarios.items():
        references(scenario["check_ids"], checks, "scenario check")
        references(scenario["evidence_ids"], artifacts, "scenario evidence")
        for coverage in scenario["coverage"].values():
            references(coverage["check_ids"], checks, "coverage check")
            references(coverage["finding_ids"], findings, "coverage finding")
            if ready and key in required and coverage["applicable"]:
                require(coverage["check_ids"] and all(check_passed(check) for check in coverage["check_ids"]), f"QA scenario {key} lacks successful required coverage checks")
        if ready and key in required:
            acceptance = scenario["coverage"]["acceptance"]
            require(scenario["observed"] and set(scenario["evidence_ids"]) & nonempty and acceptance["applicable"] and
                    any(checks[check]["level"] == "acceptance" for check in acceptance["check_ids"]) and
                    all(check_passed(check) for check in scenario["check_ids"]), f"QA scenario {key} lacks successful acceptance verification")
    if ready:
        verify_review(directory, report, artifacts, "CERTIFIED", events)
        return "CERTIFIED"
    # Incomplete runs can retain partial records. Never infer a product failure
    # from missing prerequisites or infrastructure alone.
    verdict = "FAILED" if any(is_confirmed_failure(finding) for finding in findings.values()) else "BLOCKED"
    if REVIEW_IDS <= artifacts.keys():
        verify_review(directory, report, artifacts, verdict, events)
    elif "qa-review" in artifacts:
        review = load(directory / artifacts["qa-review"]["path"])
        validate_shape(review, "qa-review.schema.json")
        require(review["verdict"] == verdict, "QA non-ready verdict disagrees with findings")
    return verdict



def finalize_report(directory, events=None):
    """Assemble the reviewed draft without changing evidence or assertions."""
    directory = directory.resolve()
    draft = load(directory / "qa-review-input.json")
    review = load(directory / "qa-review.json")
    additions = []
    for key in sorted(REVIEW_IDS):
        path = directory / (key + ".json")
        additions.append({"id": key, "path": path.name, "kind": "other", "sha256": digest(path)})
    report = {**draft, "recommendation": "ready" if review["verdict"] == "CERTIFIED" else "not_ready",
              "artifacts": draft["artifacts"] + additions}
    verdict = validate_report(directory, events, proposed=report)
    # Only publish a machine report after its complete evidence graph validates.
    destination = directory / "qa-report.json"
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(destination)
    summary = directory / "qa-report.md"
    if not summary.exists():
        def counts(items):
            return ", ".join(f"{sum(item['status'] == status for item in items)} {status}" for status in
                             ("passed", "failed", "blocked", "skipped", "unproven"))
        lines = [f"# {verdict}", "", report["environment"], "",
                 f"Required scenarios — {counts([item for item in report['scenarios'] if item['required']])}.",
                 f"Required checks — {counts([item for item in report['checks'] if item['required']])}.", ""]
        for repo in report["repositories"]:
            lines.append(f"- Candidate `{repo['candidate_revision']}` at `{repo['path']}`")
        if "standalone" in report:
            lines.append(f"- Candidate `{report['standalone']['candidate_identity']}` at `{report['standalone']['location']}`")
        lines.extend(["", "## Scenarios", ""])
        for scenario in report["scenarios"]:
            lines.append(f"- **{scenario['id']} — {scenario['status']}**. {scenario['observed']}")
        lines.extend(["", "## Independent reviews", ""])
        for role, decision in review["core"].items():
            lines.append(f"- {role} — {decision['disposition']}. {decision['reason']}")
        for name, decision in review["specialists"].items():
            lines.append(f"- {name} — {decision['applicability']}, {decision['disposition']}. {decision['reason']}")
        if report["findings"]:
            lines.extend(["", "## Findings and fix verification", ""])
            for finding in report["findings"]:
                lines.extend([f"### {finding['id']} — {finding['summary']}", "", f"Expected — {finding['expected']}",
                              f"Observed — {finding['observed']}", "", "Reproduce", ""])
                lines.extend(f"{index}. {step}" for index, step in enumerate(finding["reproduction"]["steps"], 1))
                lines.extend(["", "Verify the correction", ""])
                lines.extend(f"{index}. {step}" for index, step in enumerate(finding["verification"]["steps"], 1))
                lines.extend(["", f"Expected result — {finding['verification']['expected']}", ""])
        if report["limitations"]:
            lines.extend(["", "## Remaining blockers", "", *(f"- {item}" for item in report["limitations"])])
        lines.extend(["", "## Evidence", "", "[Machine report](qa-report.json) · [Independent review](qa-review.json) · [QA plan](qa-plan.md) · [Team record](qa-team.json)", ""])
        summary.write_text("\n".join(lines), encoding="utf-8")
    return verdict

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--trace", type=Path, help="Retained Codex or Claude native JSONL trace")
    parser.add_argument("--finalize", action="store_true", help="Assemble the exact reviewed draft and hashed review artifacts")
    args = parser.parse_args()
    try:
        events = [json.loads(line) for line in args.trace.read_text().splitlines() if line.strip()] if args.trace else None
        verdict = finalize_report(args.directory, events) if args.finalize else validate_report(args.directory, events)
    except (OSError, ValueError, KeyError) as error:
        print(f"Invalid QA evidence: {error}", file=sys.stderr)
        return 1
    report = load(args.directory / "qa-report.json")
    reviewed = REVIEW_IDS <= {item["id"] for item in report["artifacts"]}
    print(f"{verdict}: report consistency validated" + (" with native delegation trace" if events is not None and reviewed else ""))
    if verdict == "CERTIFIED" and events is None:
        print("Coordinator must verify observed independent role invocations; no native trace was provided.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
