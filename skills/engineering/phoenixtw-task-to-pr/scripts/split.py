"""Split one auto run into independently gated parts and cover them from the parent."""

import contextlib
import json
from collections import Counter
from pathlib import Path

import gates
import planning
import policy
import scenarios
from store import TASK_ID, load_rules, locked_run, read_run, run_dir, write_run


def check_part(part):
    if not isinstance(part, dict):
        raise policy.PolicyError("each part must be a JSON object")
    name = part.get("id")
    if not isinstance(name, str) or not TASK_ID.fullmatch(name):
        raise policy.PolicyError(f"part id may use letters, digits, dot, dash and underscore: {name!r}")
    for key in ("title", "requirements"):
        if not planning.is_text(part.get(key)):
            raise policy.PolicyError(f"part {name} needs non-empty {key} text")
    for key in ("acceptance", "files"):
        if not part.get(key) or not planning.is_texts(part[key]):
            raise policy.PolicyError(f"part {name} needs a non-empty list of strings for {key}")
    if not planning.is_texts(part.get("flags", [])):
        raise policy.PolicyError(f"part {name} flags must be a list of non-empty strings")
    if not isinstance(part.get("cosmetic", False), bool):
        raise policy.PolicyError(f"part {name} cosmetic must be true or false")


def read_parts(path):
    """Read the split file, refusing malformed parts and normalising their paths."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise policy.PolicyError(f"cannot read split file {path}: {error}") from error
    parts = data.get("parts") if isinstance(data, dict) else None
    if not isinstance(parts, list) or len(parts) < 2:
        raise policy.PolicyError("split file needs a list of at least two parts")
    for part in parts:
        check_part(part)
    repeated = [part["id"] for index, part in enumerate(parts)
                if part["id"].casefold() in {other["id"].casefold() for other in parts[:index]}]
    if repeated:
        raise policy.PolicyError(f"part ids must be unique: {', '.join(repeated)}")
    return [{**part, "files": [planning.repo_path(path) for path in part["files"]]} for part in parts]


def check_parent(parent):
    """Refuse a run that is past planning or was not profiled by the script."""
    task, profile = parent["task"]["id"], parent["profile"]
    if not parent.get("auto"):
        raise policy.PolicyError("only an auto run can be split")
    if parent.get("part"):
        raise policy.PolicyError(f"{task} is a part of {parent['part']['of']}; it cannot be split again")
    if parent.get("split"):
        raise policy.PolicyError(f"{task} is already split into {', '.join(parent['split']['parts'])}")
    if parent["blockers"]:
        raise policy.PolicyError(f"{task} is blocked: {'; '.join(parent['blockers'])}; unblock it before splitting")
    if parent["repo"]["worktree"] or parent["evidence"]["implement"]:
        raise policy.PolicyError(f"{task} already has a worktree or implementation; split before workspace")
    if parent["approval"]["scope_sha256"]:
        raise policy.PolicyError(f"{task} is already approved; split before approve")
    if not gates.scope_current(parent):
        raise policy.PolicyError("record the current scope first")
    if not profile:
        raise policy.PolicyError("record the profile before splitting")
    if profile.get("chosen"):
        raise policy.PolicyError(f"the user chose {profile['name']} for the whole task")
    if any(item["source"] == "blueprint" for item in parent["scope"].get("scenarios", [])):
        raise policy.PolicyError("the blueprint covers the whole task; split before writing it")


def check_assigned(kind, declared, assigned, shared=False):
    """Refuse unless every declared item, and nothing else, is assigned once."""
    counts = Counter(assigned)
    problems = (("the parent never declared", [item for item in counts if item not in declared]),
                ("no part has", [item for item in declared if item not in counts]),
                ("more than one part has", [] if shared else [item for item in counts if counts[item] > 1]))
    for message, items in problems:
        if items:
            raise policy.PolicyError(f"{message} {kind} {', '.join(items)}")


def check_partition(parent, parts):
    profile = parent["profile"]
    check_assigned("criterion", [item["id"] for item in parent["scope"]["acceptance"]],
                   [key for part in parts for key in part["acceptance"]])
    check_assigned("file", list(dict.fromkeys(path for path, _ in profile["estimate"])),
                   [path for part in parts for path in part["files"]])
    check_assigned("flag", profile["flags"], [flag for part in parts for flag in part.get("flags", [])], shared=True)


def check_profiles(parent, built):
    """Refuse a split that separates no profile or lowers the parent's."""
    profiles = [run["profile"]["name"] for _, run, _ in built]
    highest = max(profiles, key=policy.PROFILES.index)
    if len(set(profiles)) == 1:
        raise policy.PolicyError(f"every part is {highest}; run them as one task")
    if policy.PROFILES.index(highest) < policy.PROFILES.index(parent["profile"]["name"]):
        raise policy.PolicyError(f"the split lowers the task from {parent['profile']['name']} to {highest}")


def check_unused(directory, built):
    for task, _, _ in built:
        if (directory.parent / task / "run.json").exists():
            raise policy.PolicyError(f"{task} already has a run; use a new part id")


def part_scenarios(scope, part):
    """Return the scenarios covering this part's criteria, renumbered to its own ids."""
    renumbered = {key: f"AC{number}" for number, key in enumerate(part["acceptance"], 1)}
    owned = [(item, [renumbered[key] for key in item["criteria"] if key in renumbered])
             for item in scope.get("scenarios", [])]
    return [{"kind": item["kind"], "when": item["when"], "expect": item["expect"], "criteria": criteria}
            for item, criteria in owned if criteria]


def part_scope(parent, part, paths):
    """Return the scope input of one part: its own criteria and files, the parent's rest."""
    scope = parent["scope"]
    texts = {item["id"]: item["text"] for item in scope["acceptance"]}
    owned = f"Another part owns {', '.join(sorted(paths))}; leave them unchanged"
    kept = ("seams", "checks", "context_refs", "dependencies", "assumptions")
    return {"requirements": part["requirements"], "acceptance": [texts[key] for key in part["acceptance"]],
            "constraints": [*scope["constraints"], owned], "blueprint": scope["blueprint"]["path"],
            "scenarios": part_scenarios(scope, part), **{key: scope[key] for key in kept}}


def build_part(parent, rules, part, parts):
    """Return one part's task id, run record and scope input."""
    task = f"{parent['task']['id']}-{part['id']}"
    siblings = {path: f"{parent['task']['id']}-{other['id']}"
                for other in parts if other is not part for path in other["files"]}
    run = planning.new_run({"id": task, "source": parent["task"]["source"], "title": part["title"]},
                           {**parent["repo"], "worktree": "", "branch": ""}, auto=True)
    data = part_scope(parent, part, siblings)
    run["scope"] = planning.parse_scope(data, run["repo"]["path"])
    estimate = [item for item in parent["profile"]["estimate"] if item[0] in part["files"]]
    run["profile"] = planning.build_profile(rules, estimate, sorted(set(part.get("flags", []))),
                                            part.get("cosmetic", False))
    run["part"] = {"of": parent["task"]["id"], "files": part["files"], "siblings": siblings,
                   "acceptance": data["acceptance"], "checks": data["checks"],
                   "scenarios": [{key: item[key] for key in scenarios.IDENTITY} for item in data["scenarios"]]}
    run["planned"] = [dict(item) for item in planning.removed_scenarios(parent)]
    return task, run, data


def profile_rank(built):
    return policy.PROFILES.index(built[1]["profile"]["name"])


def write_part(directory, run, data):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "scope.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    planning.write_scope_files(directory, run["scope"])
    write_run(directory, run)


def check_kept(run, scope):
    """Refuse a part scope that drops an assigned criterion, check or scenario."""
    part = run.get("part", {})
    present = {"criterion": [item["text"] for item in scope["acceptance"]], "check": scope["checks"]}
    for kind, key in (("criterion", "acceptance"), ("check", "checks")):
        missing = [item for item in part.get(key, []) if item not in present[kind]]
        if missing:
            raise policy.PolicyError(f"{run['task']['id']} must keep its assigned {kind}: {missing[0]}")
    present = set(map(scenarios.identity, scope["scenarios"]))
    dropped = [item["when"] for item in part.get("scenarios", []) if scenarios.identity(item) not in present]
    if dropped:
        raise policy.PolicyError(f"{run['task']['id']} must keep its assigned scenario: {dropped[0]}")


def refuse_parent(args):
    """Refuse a command that would treat a split parent as one task."""
    directory = run_dir(args)
    if not (directory / "run.json").is_file():
        return
    parts = read_run(directory).get("split", {}).get("parts")
    if parts:
        raise policy.PolicyError(f"{args.task} is split into {', '.join(parts)}; run each part")


def judge_parts(directory, parent, read_ci=gates.ci):
    """Return each part's run with its gate failures."""
    parts = [read_run(directory.parent / task) for task in parent["split"]["parts"]]
    return [(part, gates.gate_failures(part, load_rules(part), read_ci)) for part in parts]


def part_state(run, failures):
    return {"id": run["task"]["id"], "profile": run["profile"]["name"],
            "next": gates.next_stage(gates.stages(run)) if failures else "passed", "blockers": run["blockers"]}


def summarize(directory, parent):
    """Return each part's state and the part to work on next."""
    judged = judge_parts(directory, parent, read_ci=lambda _: gates.ci_outcome("none"))
    parts = [part_state(*found) for found in judged]
    waiting = [part["id"] for part in parts if part["next"] != "passed" and not part["blockers"]]
    stopped = "blocked" if any(part["blockers"] for part in parts) else "finish"
    return {"profile": "split", "auto": True, "parts": parts, "next": waiting[0] if waiting else stopped}


def status_lines(summary):
    lines = ["mode: auto", "profile: split"]
    for part in summary["parts"]:
        blocked = f", blocked: {'; '.join(part['blockers'])}" if part["blockers"] else ""
        lines.append(f"{part['id']}: {part['profile']}, next: {part['next']}{blocked}")
    return [*lines, f"next: {summary['next']}"]


def undo(directory, reason):
    """Run the parent as one task again and block each part, unless one has a PR."""
    with locked_run(directory) as parent, contextlib.ExitStack() as locks:
        task = parent["task"]["id"]
        if not parent.get("split"):
            raise policy.PolicyError(f"{task} is not split")
        if not planning.is_text(reason):
            raise policy.PolicyError("undoing a split needs --reason")
        names = parent["split"]["parts"]
        parts = [locks.enter_context(locked_run(directory.parent / name)) for name in names]
        published = [part["task"]["id"] for part in parts if part["pr"]["number"] or part["pr"]["url"]]
        if published:
            raise policy.PolicyError(f"{', '.join(published)} has a PR recorded; the split cannot be undone")
        for part in parts:
            part["blockers"].append(f"superseded by {task}: {reason}")
            part["part"]["superseded"] = True
        del parent["split"]
    print(f"split undone: {task} runs as one task; blocked {', '.join(names)}")


def command_split(args):
    directory = run_dir(args)
    if args.undo:
        return undo(directory, args.reason)
    with locked_run(directory) as parent:
        check_parent(parent)
        parts = read_parts(args.file)
        check_partition(parent, parts)
        rules = load_rules(parent)
        built = sorted((build_part(parent, rules, part, parts) for part in parts), key=profile_rank)
        check_profiles(parent, built)
        check_unused(directory, built)
        for task, run, data in built:
            write_part(directory.parent / task, run, data)
        parent["split"] = {"parts": [task for task, _, _ in built]}
    for task, run, _ in built:
        print(f"{task}: {run['profile']['name']}, scope {directory.parent / task / 'scope.json'}")
