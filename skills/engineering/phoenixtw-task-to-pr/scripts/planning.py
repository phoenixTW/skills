"""Build the run records, scopes and profiles shared by single and split runs."""

import hashlib
import json
import posixpath
from pathlib import Path

import gates
import policy
import scenarios
from store import SCHEMA_VERSION


def new_run(task, repo, auto=False):
    """Return a fresh run record for a task dict and its repository facts."""
    return {
        "schema_version": SCHEMA_VERSION,
        "task": task,
        "auto": auto,
        "scope": {},
        "approval": {"scope_sha256": "", "publication": []},
        "profile": {},
        "repo": repo,
        "evidence": {"implement": {}, "checks": {}, "review": {}, "qa": {}},
        "failures": {"checks": 0, "review": 0, "qa": 0, "plan": 0},
        "findings": [], "blockers": [], "unblocks": [], "calls": [],
        "pr": {"number": None, "url": "", "head": ""},
        "progress": {"current": "plan", "completed": []},
    }


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def is_texts(value):
    return isinstance(value, list) and all(map(is_text, value))


def repo_path(value):
    """Return a repository-relative posix path, so one file has one spelling."""
    path = posixpath.normpath(value) if value else ""
    if path in ("", ".", "..") or path.startswith(("/", "../")):
        raise policy.PolicyError(f"not a file path inside the repository: {value!r}")
    return path


def text_list(data, key):
    value = data.get(key, [])
    if not is_texts(value):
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
    listed = scenarios.parse_listed(data.get("scenarios", []), [item["id"] for item in acceptance])
    planned = []
    if blueprint["path"]:
        planned = scenarios.parse_blueprint(Path(blueprint["path"]).read_text(encoding="utf-8", errors="replace"))
    numbered = scenarios.numbered(planned + listed)
    scenarios.check_distinct(numbered)
    scope = {"requirements": requirements, "acceptance": acceptance, "constraints": text_list(data, "constraints"),
             "seams": text_list(data, "seams"), "checks": checks, "blueprint": blueprint,
             "context_refs": references, "dependencies": text_list(data, "dependencies"),
             "assumptions": text_list(data, "assumptions"), "scenarios": numbered}
    hashed = [requirements, acceptance, scope["constraints"], checks, blueprint["sha256"]]
    if listed:
        hashed.append([{key: item[key] for key in ("kind", "when", "expect", "criteria")} for item in listed])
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
        + (f"\n## Constraints\n\n{constraints}" if constraints else "")
        + scenarios.expectation_section(scope["scenarios"]), encoding="utf-8")


def record_planned(run):
    """Keep every scenario ever approved, so a later removal stays visible."""
    merged = {scenarios.identity(item): item for item in run.get("planned", [])}
    for item in run["scope"].get("scenarios", []):
        key = scenarios.identity(item)
        merged[key] = {**merged.get(key, {}), **{name: item[name] for name in ("id", *scenarios.IDENTITY)}}
    run["planned"] = list(merged.values())


def record_statuses(run, entries):
    """Store Kiwi's latest status on each planned scenario it reported."""
    reported = {entry["id"]: entry["status"] for entry in entries}
    statuses = {scenarios.identity(item): reported[item["id"]]
                for item in run["scope"].get("scenarios", []) if item["id"] in reported}
    for item in run.get("planned", []):
        if scenarios.identity(item) in statuses:
            item["status"] = statuses[scenarios.identity(item)]


def removed_scenarios(run):
    kept = {scenarios.identity(item) for item in run["scope"].get("scenarios", [])}
    return [item for item in run.get("planned", []) if scenarios.identity(item) not in kept]


def holds(previous, recommended):
    """Say whether an earlier user-chosen profile stands above the recommendation."""
    order = policy.PROFILES.index
    return bool(previous.get("chosen")) and not previous["overridden"] and order(previous["name"]) > order(recommended)


def build_profile(rules, estimate, flags, cosmetic, override=None, reason="", actual=(), adopted=False,
                  previous=None, by_mode=()):
    """Recommend from the actual diff, else the estimate; apply an override or a chosen floor."""
    recommended, signals = policy.recommend_profile(rules, actual or estimate, flags, cosmetic, by_mode)
    if adopted and recommended == "fast":
        recommended = "standard"
    code = policy.first_code(actual or estimate, by_mode)
    name = policy.apply_override(recommended, signals, override, reason, code)
    previous = previous or {}
    if not override and holds(previous, recommended):
        name, reason = previous["name"], previous["reason"]
    if adopted and name == "fast":
        raise policy.PolicyError("adopted commits need at least the standard profile")
    lowered = policy.PROFILES.index(name) < policy.PROFILES.index(recommended)
    return {"name": name, "recommended": recommended, "signals": signals, "overridden": lowered,
            "reason": reason if name != recommended else "", "flags": flags, "estimate": estimate,
            "cosmetic": cosmetic, "chosen": bool(override) or previous.get("chosen", False)}
