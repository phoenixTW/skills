#!/usr/bin/env python3
"""Check the catalog and run the pasted-diff pilot."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"
PILOT_PLUGIN = "phoenix-eval"
ACTIVE_BUCKETS = ("engineering", "in-progress", "productivity")
LINK = re.compile(r"\]\((?:<([^>]+)>|([^\s)]+))\)")


def catalog():
    skills = {}
    errors = []
    for bucket in ACTIVE_BUCKETS:
        for path in sorted((ROOT / "skills" / bucket).glob("*/SKILL.md")):
            document = path.read_text(encoding="utf-8")
            frontmatter = re.match(r"\A---\n(.*?)\n---(?:\n|$)", document, re.S)
            if frontmatter is None:
                errors.append(f"{path.relative_to(ROOT)}: missing frontmatter")
                continue
            fields = frontmatter[1]
            names = re.findall(r"^name: *(\S+) *$", fields, re.M)
            descriptions = re.findall(r"^description: *([^\n]*)(\n[ \t][^\n]+)?", fields, re.M)
            if len(names) != 1 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", names[0]):
                errors.append(f"{path.relative_to(ROOT)}: expected one kebab-case name")
                continue
            has_description = len(descriptions) == 1 and any(
                part.strip(" \t\n>|\"'") for part in descriptions[0]
            )
            if not has_description:
                errors.append(f"{path.relative_to(ROOT)}: expected one non-empty description")
            name = names[0]
            if name in skills:
                errors.append(f"{path.relative_to(ROOT)}: duplicate skill name {name}")
            skills[name] = path

            body = re.sub(r"(?ms)^(`{3,}|~{3,}).*?^\1[^\n]*$", "", document[frontmatter.end():])
            body = re.sub(r"(`+)(?=[^`]).*?\1(?!`)", "", body)
            for enclosed, plain in LINK.findall(body):
                target = (enclosed or plain).split("#", 1)[0]
                if not target or re.match(r"[\w+.-]+:|/", target):
                    continue
                if not (path.parent / target).exists():
                    errors.append(f"{path.relative_to(ROOT)}: missing link target {target}")
    return skills, errors


def load_cases(skills, errors):
    cases = json.loads((EVALS / "cases.json").read_text(encoding="utf-8"))
    if not isinstance(cases, dict) or not cases:
        errors.append("evals/cases.json: expected a non-empty object of named cases")
        return {}
    for name, case in cases.items():
        if not isinstance(case, dict) or not all(
            isinstance(case.get(field), str) and case[field].strip()
            for field in ("skill", "fixture", "prompt")
        ):
            errors.append(f"{name}: expected non-empty skill, fixture, and prompt strings")
            continue
        if case["skill"] not in skills:
            errors.append(f"{name}: unknown skill {case['skill']}")
        fixtures = (EVALS / "fixtures").resolve()
        fixture = (fixtures / case["fixture"]).resolve()
        if not fixture.is_relative_to(fixtures) or not fixture.is_file():
            errors.append(f"{name}: expected a fixture file under evals/fixtures")
        if case.get("invoke") not in (None, "command"):
            errors.append(f"{name}: invoke may only be \"command\"")
        expectations = case.get("expectations")
        if not isinstance(expectations, list) or not expectations or not all(
            isinstance(item, str) and item.strip() for item in expectations
        ):
            errors.append(f"{name}: expected non-empty behavior expectations")
    return cases


def make_prompt(case):
    fixture = (EVALS / "fixtures" / case["fixture"]).read_text(encoding="utf-8").rstrip()
    fence = Path(case["fixture"]).suffix.lstrip(".") or "text"
    command = f"/{PILOT_PLUGIN}:{case['skill']} " if case.get("invoke") == "command" else ""
    return f"{command}{case['prompt']}\n\n```{fence}\n{fixture}\n```\n"


def run_claude(prompt, pilot_paths, baseline, model, timeout=120, tools="Skill"):
    with tempfile.TemporaryDirectory(prefix="phoenix-skill-eval-") as directory:
        workspace = Path(directory)
        command = [
            "claude", "--print", "--verbose", "--output-format", "stream-json",
            "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--tools", tools, "--allowedTools", tools, "--no-session-persistence",
        ]
        if model:
            command.extend(["--model", model])
        if not baseline:
            plugin = workspace / "plugin"
            manifest = plugin / ".claude-plugin" / "plugin.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"name": PILOT_PLUGIN}), encoding="utf-8")
            for path in pilot_paths:
                shutil.copytree(path.parent, plugin / "skills" / path.parent.name)
            command.extend(["--plugin-dir", str(plugin), "--add-dir", str(plugin)])
        result = subprocess.run(command, cwd=workspace, input=prompt, text=True, capture_output=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"Claude exited {result.returncode}")
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def report(events, case, baseline):
    summary = next((event for event in reversed(events) if event.get("type") == "result"), None)
    if not summary or summary.get("is_error", True) or summary.get("subtype") != "success":
        raise RuntimeError("Claude did not complete the eval successfully")
    invocations = []
    for event in events:
        if event.get("type") != "assistant":
            continue
        for item in event["message"]["content"]:
            if item.get("type") == "tool_use" and item.get("name") == "Skill":
                invocations.append(item["input"].get("skill", ""))
    pilot_calls = [name for name in invocations if name.startswith(f"{PILOT_PLUGIN}:")]
    expected = f"{PILOT_PLUGIN}:{case['skill']}"
    routed = case.get("invoke") != "command" and not baseline
    passed = bool(pilot_calls) and set(pilot_calls) == {expected} and not summary.get("permission_denials")
    session = next((event for event in events if event.get("subtype") == "init"), {})
    print(json.dumps({
        "model": session.get("model"),
        "claude_code_version": session.get("claude_code_version"),
        "expected_skill": None if baseline else expected,
        "skill_calls": invocations,
        "routing_pass": passed if routed else None,
        "usage": summary.get("modelUsage"),
        "turns": summary.get("num_turns"),
        "seconds": summary.get("duration_ms", 0) / 1000,
        "cost_usd": summary.get("total_cost_usd"),
        "answer": summary.get("result", ""),
        "behavior_expectations_for_reviewer": case["expectations"],
    }, indent=2, ensure_ascii=False))
    denied = case.get("invoke") == "command" and summary.get("permission_denials")
    return 1 if denied or routed and not passed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate active skill entry points and eval inputs")
    commands.add_parser("list", help="list eval cases and their expected skills")
    commands.add_parser("prompt", help="print the prompt for any agent").add_argument("case")
    run = commands.add_parser("run", help="observe routing using Claude Code")
    run.add_argument("case")
    run.add_argument("--baseline", action="store_true", help="omit the pilot skills")
    run.add_argument("--model", help="use the same model for the pilot and baseline")
    args = parser.parse_args()

    skills, errors = catalog()
    cases = load_cases(skills, errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    if args.command == "check":
        print(f"Checked {len(skills)} active skills and {len(cases)} eval cases.")
        return 0
    if args.command == "list":
        for name, case in cases.items():
            print(f"{name}\t{case['skill']}")
        return 0
    if args.case not in cases:
        parser.error(f"unknown case: {args.case}")
    case = cases[args.case]
    prompt = make_prompt(case)
    if args.command == "prompt":
        print(prompt, end="")
        return 0
    paths = [skills[name] for name in sorted({entry["skill"] for entry in cases.values()})]
    if case.get("invoke") == "command":
        if args.baseline:
            parser.error("a command case needs its skill; compare two checkouts instead of --baseline")
        events = run_claude(prompt, paths, False, args.model, timeout=600, tools="Skill,Read")
    else:
        events = run_claude(prompt, paths, args.baseline, args.model)
    return report(events, case, args.baseline)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Skill eval: {error}")
