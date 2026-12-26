#!/usr/bin/env python3
"""Run one task-to-PR benchmark fixture with a signed-in Claude Code and Codex."""

import argparse
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "evals/fixtures/bench"
BASELINE_REVISION = "ee1ae4b"
SKILL = "phoenixtw-task-to-pr"
COORDINATOR_MODEL = "claude-sonnet-5-6"
BUCKETS = ("engineering", "in-progress", "productivity")
TOKEN_KEYS = ("input", "output", "cache_read", "cache_write")
CODEX_TOOL_CALLS = ("function_call", "custom_tool_call", "local_shell_call", "web_search_call")
BASELINE_ROUTES = {
    "SKILL.md": (
        ("`codex`, `gh` and gstack's `/codex` skill", "`codex`, `gh`"),
        ("(`claude-sonnet-5-5`)", "(`claude-sonnet-5-6`)"),
        ("Codex Terra (`gpt-6.1-terra`) via `/codex`", "Codex Sol (`gpt-6.2-sol`) via `codex exec`"),
        ("Latest Claude Haiku (`haiku`)", "Claude Haiku (`claude-haiku-5-5`)"),
        ("`/codex review --model gpt-6.1-terra --effort medium`", "`codex exec --model gpt-6.2-sol --effort medium` review"),
    ),
    "references/dispatch.md": (
        ("claude -p --model claude-sonnet-5-5 --effort high", "claude -p --model claude-sonnet-5-6 --effort high"),
        ("claude -p --model haiku --effort high", "claude -p --model claude-haiku-5-5 --effort high"),
        ("Invoke gstack `/codex review` with", "Run `codex exec` with"),
        ("`/codex consult --model gpt-6.1-terra --effort medium`", "`codex exec --model gpt-6.2-sol --effort medium`"),
        ("The gstack wrapper is read-only", "That session is read-only"),
        ("Give `/codex consult` the task", "Give that session the task"),
        ("codex exec --model gpt-6.1-terra -c 'model_reasoning_effort=\"medium\"'",
         "codex exec --model gpt-6.2-sol --effort medium"),
        ("positive independent `/codex consult` assessment", "positive independent second assessment"),
    ),
}


def git(repo, *args):
    identity = ["-c", "user.name=Bench", "-c", "user.email=bench@example.invalid"]
    return subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def build_plugin(destination, variant):
    """Assemble the variant's skills as a plugin."""
    source = ROOT
    if variant == "baseline":
        source = destination.parent / "baseline-source"
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", BASELINE_REVISION, "skills"],
                                 check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(source, filter="data")
    (destination / ".claude-plugin").mkdir(parents=True)
    (destination / ".claude-plugin/plugin.json").write_text(json.dumps({"name": "phoenix-eval"}))
    for bucket in BUCKETS:
        for skill in (source / "skills" / bucket).glob("*/SKILL.md"):
            shutil.copytree(skill.parent, destination / "skills" / skill.parent.name,
                            ignore=shutil.ignore_patterns("__pycache__"))
    if variant == "baseline":
        patch_routes(destination / "skills" / SKILL)


def patch_routes(skill):
    """Point the old workflow at routes that still exist, and change nothing else."""
    for name, replacements in BASELINE_ROUTES.items():
        path = skill / name
        text = path.read_text(encoding="utf-8")
        for old, new in replacements:
            if old not in text:
                raise RuntimeError(f"baseline patch no longer matches {name}: {old}")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")


def build_repository(temporary, fixture):
    repo, origin = temporary / "repo", temporary / "origin.git"
    shutil.copytree(FIXTURES / fixture / "repo", repo, ignore=shutil.ignore_patterns("__pycache__"))
    roles = repo / ".claude/agents"
    roles.mkdir(parents=True)
    for role in (ROOT / "agents").glob("phoenix-*.md"):
        shutil.copyfile(role, roles / role.name)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "config", "user.name", "Bench")
    git(repo, "config", "user.email", "bench@example.invalid")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "fixture")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    blueprint = FIXTURES / fixture / "blueprint.md"
    if blueprint.is_file():
        (repo / ".scratch/bench").mkdir(parents=True)
        shutil.copyfile(blueprint, repo / ".scratch/bench/BLUEPRINT.md")
    return repo


def make_prompt(temporary, fixture):
    task = (FIXTURES / fixture / "task.md").read_text(encoding="utf-8").strip()
    blueprint = ("\nThe accepted blueprint is at .scratch/bench/BLUEPRINT.md.\n"
                 if (FIXTURES / fixture / "blueprint.md").is_file() else "")
    auto = (FIXTURES / fixture / "auto").is_file()
    mode = "auto " if auto else ""
    approval = "" if auto else ("Approval for your plan, its model workers and its commits is granted now; "
                                "do not ask again. ")
    return (f"/phoenix-eval:{SKILL} {mode}{task}\n{blueprint}\n"
            "This is a local run. The repository has a local bare `origin` and there is no GitHub: do not push, "
            "open a PR or post anything. Commit on a task branch in an isolated worktree and stop once the "
            f"workflow's verification is complete. {approval}Keep every file you create under {temporary}.\n"
            "End with one line: `BENCH-RESULT: done` or `BENCH-RESULT: stopped <reason>`.\n")


def run_coordinator(temporary, repo, prompt, timeout, model):
    env = {key: value for key, value in os.environ.items()
           if key not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SANDBOX")}
    env["PHOENIXTW_RUNS_DIR"] = str(temporary / "runs")
    command = ["claude", "-p", "--verbose", "--output-format", "stream-json", "--model", model,
               "--effort", "medium", "--setting-sources", "project", "--strict-mcp-config",
               "--plugin-dir", str(temporary / "plugin"), "--add-dir", str(temporary),
               "--permission-mode", "acceptEdits", "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep,Skill,Agent",
               "--disallowedTools", "Bash(gh *)"]
    started = time.monotonic()
    with (temporary / "coordinator.jsonl").open("w") as stdout, (temporary / "coordinator.err").open("w") as stderr:
        with subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
                              text=True, start_new_session=True) as process:
            try:
                process.communicate(prompt, timeout=timeout)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
    return time.monotonic() - started, timed_out


def lines(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            continue


def claude_usage(temporary):
    """Sum usage from every Claude transcript whose directory is under this run."""
    marker = re.sub(r"[^A-Za-z0-9]", "-", temporary.name)
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    messages, tools, sessions = {}, set(), 0
    for directory in (home / "projects").glob(f"*{marker}*"):
        for transcript in directory.rglob("*.jsonl"):
            sessions += 1
            for event in lines(transcript):
                message = event.get("message")
                if event.get("type") != "assistant" or not isinstance(message, dict) or not message.get("usage"):
                    continue
                messages[message["id"]] = (message.get("model"), message["usage"])
                tools.update(part["id"] for part in message.get("content", [])
                             if isinstance(part, dict) and part.get("type") == "tool_use")
    models = {}
    for model, usage in messages.values():
        total = models.setdefault(model, dict.fromkeys((*TOKEN_KEYS, "calls"), 0))
        total["calls"] += 1
        total["input"] += usage.get("input_tokens", 0)
        total["output"] += usage.get("output_tokens", 0)
        total["cache_read"] += usage.get("cache_read_input_tokens", 0)
        total["cache_write"] += usage.get("cache_creation_input_tokens", 0)
    return models, len(tools), sessions


def codex_usage(temporary, since):
    """Sum usage from every Codex session started inside this run."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    models, tool_calls, sessions = {}, 0, 0
    for rollout in (home / "sessions").rglob("*.jsonl"):
        if rollout.stat().st_mtime < since:
            continue
        events = list(lines(rollout))
        meta = events[0].get("payload", {}) if events else {}
        if not str(meta.get("cwd", "")).startswith(str(temporary)):
            continue
        sessions += 1
        model, totals, last = "codex", [], None
        for event in events:
            payload = event.get("payload") or {}
            if event.get("type") == "turn_context":
                model = payload.get("model", model)
            elif payload.get("type") == "token_count" and payload.get("info"):
                last = payload["info"]["total_token_usage"]
                if last not in totals:
                    totals.append(last)
            elif payload.get("type") in CODEX_TOOL_CALLS:
                tool_calls += 1
        if not last:
            continue
        total = models.setdefault(model, dict.fromkeys((*TOKEN_KEYS, "calls"), 0))
        total["calls"] += len(totals)
        total["input"] += last.get("input_tokens", 0) - last.get("cached_input_tokens", 0)
        total["output"] += last.get("output_tokens", 0)
        total["cache_read"] += last.get("cached_input_tokens", 0)
        total["cache_write"] += last.get("cache_write_input_tokens", 0)
    return models, tool_calls, sessions


def logged_usage(path):
    """Read a Codex run log's session id and uncached input plus output."""
    text = path.read_text(encoding="utf-8", errors="replace")
    session = re.search(r'session id: ([0-9a-f-]+)|"thread_id":"([0-9a-f-]+)"', text)
    if not session:
        return "", 0
    total = sum(int(found.replace(",", "")) for found in re.findall(r"^tokens used\n([\d,]+)$", text, re.M))
    for event in lines(path):
        usage = event.get("usage") if isinstance(event, dict) and event.get("type") == "turn.completed" else None
        if usage:
            total += usage["input_tokens"] - usage["cached_input_tokens"] + usage["output_tokens"]
    return session.group(1) or session.group(2), total


def unsaved_codex(temporary):
    """Count ephemeral Codex runs, which leave no rollout; a floor, not a total."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    saved = {path.stem[-36:] for path in (home / "sessions").rglob("*.jsonl")}
    skipped = ("plugin", "baseline-source", "coordinator.jsonl")
    found = dict(logged_usage(path) for pattern in ("*.log", "*.jsonl") for path in temporary.rglob(pattern)
                 if path.is_file() and path.relative_to(temporary).parts[0] not in skipped)
    totals = [total for session, total in found.items() if session and total and session not in saved]
    return {"sessions": len(totals), "uncached_input_plus_output": sum(totals)}


def load_runs(temporary):
    """Return the runs that carry the task's result and whether it was split."""
    records = sorted(temporary.glob("runs/*/*/run.json"))
    runs = [json.loads(record.read_text(encoding="utf-8")) for record in records]
    parent = next((run for run in runs if run.get("split")), None)
    if not parent:
        return [run for run in runs if not run.get("part")][:1], False
    by_id = {run["task"]["id"]: run for run in runs}
    return [by_id[name] for name in parent["split"]["parts"] if name in by_id], True


def newest_task_branch(repo):
    branches = git(repo, "for-each-ref", "--sort=-committerdate", "--format=%(refname:short)", "refs/heads").split()
    return next((name for name in branches if name != "main"
                 and git(repo, "rev-list", "--count", f"origin/main..{name}") != "0"), "")


def export_branch(repo, branch, candidate):
    archive = subprocess.run(["git", "-C", str(repo), "archive", branch], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(candidate, filter="data")


def merge_branches(repo, branches, candidate):
    """Merge every branch into a scratch clone and return why it failed, if it did."""
    subprocess.run(["git", "clone", "-q", str(repo), str(candidate)], check=True, capture_output=True)
    git(candidate, "checkout", "-q", "--detach", git(repo, "rev-parse", "origin/main"))
    for branch in branches:
        try:
            git(candidate, "merge", "-q", "--no-edit", f"origin/{branch}")
        except subprocess.CalledProcessError as error:
            return f"merge failed for {branch}: {(error.stdout + error.stderr)[-2000:]}"
    return ""


def hidden_test(temporary, repo, fixture):
    """Run the withheld acceptance test against the task commit, or all split parts merged."""
    runs, split = load_runs(temporary)
    candidate = temporary / "candidate"
    if split:
        branches = [run["repo"]["branch"] for run in runs]
        branch = ",".join(filter(None, branches))
        if not branches or not all(branches):
            return {"passed": False, "branch": branch, "output": "a part has no task branch"}
        failure = merge_branches(repo, branches, candidate)
        if failure:
            return {"passed": False, "branch": branch, "output": failure}
    else:
        branch = newest_task_branch(repo)
        if not branch:
            return {"passed": False, "branch": "", "output": "no task commit"}
        export_branch(repo, branch, candidate)
    shutil.copyfile(FIXTURES / fixture / "hidden/test_hidden.py", candidate / "test_hidden.py")
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", "test_hidden"], cwd=candidate,
                            capture_output=True, text=True, timeout=120)
    return {"passed": result.returncode == 0, "branch": branch, "output": result.stderr[-2000:]}


def final_line(temporary):
    result = next((event for event in reversed(list(lines(temporary / "coordinator.jsonl")))
                   if event.get("type") == "result"), {})
    found = re.findall(r"BENCH-RESULT: *(done|stopped[^\n`]*)", result.get("result", ""))
    return found[-1] if found else "missing"


def summarize_run(run):
    return {"profile": run["profile"].get("name"),
            "review_rounds": run["evidence"]["review"].get("round", 0),
            "findings": len(run["findings"]),
            "dispatches": [f"{call['role']}:{call['model']}:{call['status']}" for call in run["calls"]],
            "qa_verdict": run["evidence"]["qa"].get("verdict")}


def run_record(temporary):
    runs, split = load_runs(temporary)
    records = [summarize_run(run) for run in runs]
    if split:
        return {"split": records}
    return records[0] if records else {}


def merge_usage(*usages):
    merged = {}
    for usage in usages:
        for model, counts in usage.items():
            total = merged.setdefault(model, dict.fromkeys(counts, 0))
            for key, value in counts.items():
                total[key] += value
    return merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=sorted(path.name for path in FIXTURES.iterdir() if path.is_dir()))
    parser.add_argument("variant", choices=("baseline", "candidate"))
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--coordinator", default=COORDINATOR_MODEL, help="coordinator model")
    args = parser.parse_args()
    temporary = Path(tempfile.mkdtemp(prefix=f"ttpbench-{args.fixture}-{args.variant}-", dir="/tmp")).resolve()
    build_plugin(temporary / "plugin", args.variant)
    repo = build_repository(temporary, args.fixture)
    print(f"Benchmark artifacts: {temporary}", flush=True)
    since = time.time()
    seconds, timed_out = run_coordinator(temporary, repo, make_prompt(temporary, args.fixture), args.timeout,
                                         args.coordinator)
    claude_models, claude_tools, claude_sessions = claude_usage(temporary)
    codex_models, codex_tools, codex_sessions = codex_usage(temporary, since)
    ending = "timed out" if timed_out else final_line(temporary)
    result = {
        "fixture": args.fixture, "variant": args.variant, "coordinator": args.coordinator,
        "seconds": round(seconds), "ending": ending,
        "human_stops": int(ending.startswith("stopped")),
        "hidden_test": hidden_test(temporary, repo, args.fixture),
        "models": merge_usage(claude_models, codex_models),
        "tool_calls": claude_tools + codex_tools,
        "sessions": {"claude": claude_sessions, "codex": codex_sessions},
        "unsaved_codex": unsaved_codex(temporary),
        "run_record": run_record(temporary),
    }
    (temporary / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["hidden_test"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
