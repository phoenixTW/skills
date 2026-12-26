"""Temporary repositories and fake model CLIs for the task-to-PR tests."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/engineering/phoenixtw-task-to-pr"
CLI = SKILL / "scripts/task_state.py"

FAKE_HARNESS = r'''
import json, os, re, sys, time
from pathlib import Path

name = Path(sys.argv[0]).name
stage = Path(os.environ["FAKE_DIR"])
plan = json.loads((stage / "plan.json").read_text()).get(name, {})
prompt = sys.stdin.read()
with (stage / "calls.jsonl").open("a") as calls:
    calls.write(json.dumps({"name": name, "argv": sys.argv[1:], "prompt": prompt, "start": time.time()}) + "\n")
time.sleep(plan.get("sleep", 0))
for path, content in plan.get("write", {}).items():
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
head = re.search(r"^Head: (\w+)$", prompt, re.M)
structured = None
if "--json-schema" in sys.argv or "--output-schema" in sys.argv:
    structured = {"verdict": plan.get("verdict", "clean"),
                  "reviewed_head": plan.get("head", head.group(1) if head else ""),
                  "findings": plan.get("findings", []), "uncovered": plan.get("uncovered", [])}
message = plan.get("raw", json.dumps(structured) if structured else "done")
if "qa" in plan:
    qa_dir = [sys.argv[i + 1] for i, part in enumerate(sys.argv) if part == "--add-dir"][-1]
    report = dict(plan["qa"])
    expectation = re.search(r"^Expectation: (.+) sha256=(\w+)$", prompt, re.M)
    report.setdefault("blueprint", {"path": expectation.group(1), "sha256": expectation.group(2)})
    report.setdefault("repositories", [{"candidate_revision": head.group(1)}])
    listed = re.findall(r"^- ([HEF]\d+) \(", Path(expectation.group(1)).read_text(), re.M)
    report.setdefault("required_scenario_ids", listed)
    report.setdefault("scenarios", [{"id": key, "required": True, "status": "passed", "observed": f"{key} observed"}
                                    for key in listed])
    Path(qa_dir, "qa-report.json").write_text(json.dumps(report))
if name == "claude":
    events = [{"type": "system", "subtype": "init"},
              {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read"}]}}]
    result = {"type": "result", "is_error": False, "result": message, "num_turns": 2, "duration_ms": 10,
              "total_cost_usd": 0.5, "modelUsage": {"m": {"inputTokens": 10, "outputTokens": 20,
              "cacheReadInputTokens": 30, "cacheCreationInputTokens": 40}}}
    if structured is not None and "raw" not in plan:
        result["structured_output"] = structured
    events.append(result)
else:
    events = [{"type": "thread.started", "thread_id": "t1"},
              {"type": "item.completed", "item": {"type": "command_execution", "exit_code": 0}},
              {"type": "item.completed", "item": {"type": "agent_message", "text": message}},
              {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60,
               "cache_write_input_tokens": 0, "output_tokens": 5}}]
for event in events:
    print(json.dumps(event), flush=True)
sys.exit(plan.get("exit", 0))
'''

FAKE_VALIDATOR = r'''
import json, sys
from pathlib import Path

report = json.loads((Path(sys.argv[1]) / "qa-report.json").read_text())
if report.get("invalid"):
    print("Invalid QA evidence: fake", file=sys.stderr)
    sys.exit(1)
print(f"{report['verdict']}: report consistency validated")
'''


FAKE_GH = r'''
import json, os, subprocess, sys
from pathlib import Path

stage = Path(os.environ["FAKE_DIR"])
plan = json.loads((stage / "plan.json").read_text()).get("gh", {})
with (stage / "gh.jsonl").open("a") as calls:
    calls.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
if sys.argv[1:3] == ["pr", "view"]:
    if "view_stderr" in plan:
        print(plan["view_stderr"], file=sys.stderr)
        sys.exit(1)
    records = [json.loads(path.read_text()) for path in stage.glob("runs/*/*/run.json")]
    branch = next(run["repo"]["branch"] for run in records if run["pr"]["url"] == sys.argv[3])
    shown = plan.get("pr_head") or subprocess.run(
        ["git", "--git-dir", str(stage / "origin.git"), "rev-parse", f"refs/heads/{branch}"],
        capture_output=True, text=True, check=True).stdout.strip()
    view = {"headRefOid": shown, "state": plan.get("pr_state", "OPEN"), "baseRefName": plan.get("pr_base", "main")}
    print(plan.get("view_raw", json.dumps(view)))
    sys.exit(0)
if "stderr" in plan:
    print(plan["stderr"], file=sys.stderr)
else:
    print(plan.get("raw", json.dumps(plan.get("checks", [{"name": "build", "bucket": "pass"}]))))
sys.exit(plan.get("exit", 0))
'''


def default_scenarios(acceptance):
    """Return one scenario per acceptance criterion."""
    return [{"kind": "happy" if number == 1 else "edge", "when": f"{text} is checked", "expect": text,
             "criteria": [f"AC{number}"]} for number, text in enumerate(acceptance, 1)]


class Sandbox:
    """A bare origin, a clone of it and fake model CLIs, isolated from the user."""

    def __init__(self, case, files=None):
        temporary = tempfile.TemporaryDirectory(prefix="phoenix-ttp-")
        case.addCleanup(temporary.cleanup)
        self.case = case
        self.stage = Path(temporary.name).resolve()
        self.repo = self.stage / "repo"
        self.worktree = self.stage / "worktree"
        self.origin = self.stage / "origin.git"
        bin_dir = self.stage / "bin"
        bin_dir.mkdir()
        for name, script in (("claude", FAKE_HARNESS), ("codex", FAKE_HARNESS), ("gh", FAKE_GH)):
            path = bin_dir / name
            path.write_text(f"#!{sys.executable}\n{script}")
            path.chmod(0o755)
        validator = self.stage / "qa-skill/scripts/validate.py"
        validator.parent.mkdir(parents=True)
        validator.write_text(FAKE_VALIDATOR)
        (self.stage / "qa-skill/SKILL.md").write_text("fake Kiwi\n")
        self.config = self.stage / "config.json"
        self.config.write_text("{}")
        self.env = dict(os.environ, FAKE_DIR=str(self.stage), PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                        PHOENIXTW_RUNS_DIR=str(self.stage / "runs"), PHOENIXTW_CONFIG=str(self.config),
                        PHOENIXTW_QA_SKILL=str(self.stage / "qa-skill"), PHOENIXTW_QA_PYTHON=sys.executable,
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.fake()
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.stage)
        self.git("clone", "-q", str(self.origin), str(self.repo), cwd=self.stage)
        self.commit({"app.py": "value = 1\n", ".gitignore": "__pycache__/\n", **(files or {})}, cwd=self.repo)
        self.git("push", "-q", "origin", "HEAD:main", cwd=self.repo)
        self.git("fetch", "-q", "origin", cwd=self.repo)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.worktree, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files, cwd=None):
        target = Path(cwd or self.worktree)
        for name, content in files.items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.git("add", "-A", cwd=target)
        self.git("commit", "-qm", "change", cwd=target)
        return self.git("rev-parse", "HEAD", cwd=target)

    def move_base(self, files):
        other = self.stage / f"other-{len(list(self.stage.glob('other-*')))}"
        self.git("clone", "-q", str(self.origin), str(other), cwd=self.stage)
        self.commit(files, cwd=other)
        self.git("push", "-q", "origin", "HEAD:main", cwd=other)

    def fake(self, **plan):
        (self.stage / "plan.json").write_text(json.dumps(plan))

    def calls(self):
        path = self.stage / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def gh_calls(self):
        path = self.stage / "gh.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def certify(self, task="T1", gh=None, **report):
        """Have the fake Kiwi report on this head, then record its verdict."""
        self.fake(claude={"qa": {"verdict": "CERTIFIED", **report}}, **({"gh": gh} if gh else {}))
        self.ok("dispatch", "--role", "qa", task=task)
        return self.run("qa", task=task)

    def command(self, *args, task="T1"):
        return [sys.executable, "-B", str(CLI), args[0], "--task", task, "--repo", str(self.repo), *args[1:]]

    def run(self, *args, task="T1"):
        return subprocess.run(self.command(*args, task=task), cwd=self.stage, env=self.env,
                              capture_output=True, text=True, timeout=120)

    def ok(self, *args, task="T1"):
        result = self.run(*args, task=task)
        self.case.assertEqual(result.returncode, 0, f"{args}\n{result.stdout}\n{result.stderr}")
        return result.stdout

    def refused(self, *args, task="T1"):
        result = self.run(*args, task=task)
        self.case.assertEqual(result.returncode, 1, f"{args}\n{result.stdout}\n{result.stderr}")
        return result.stdout + result.stderr

    def status(self, task="T1"):
        return json.loads(self.ok("status", "--json", task=task))

    def record_path(self, task="T1"):
        return next((self.stage / "runs").glob(f"*/{task}/run.json"))

    def record(self, task="T1"):
        return json.loads(self.record_path(task).read_text())

    def scope(self, task="T1", **changes):
        scope = {"requirements": "Change the value.", "acceptance": ["value is 2"], "constraints": ["no new deps"],
                 "seams": ["app.value"], "checks": ["true"],
                 "context_refs": [{"path": "app.py", "why": "holds the value"}], **changes}
        scope.setdefault("scenarios", default_scenarios(scope["acceptance"]))
        path = self.stage / "scope.json"
        path.write_text(json.dumps(scope))
        return self.run("scope", "--file", str(path), task=task)

    def plan(self, *profile_args, local=False, **scope):
        self.ok("init", "--title", "Change value", *(["--local"] if local else []))
        result = self.scope(**scope)
        self.case.assertEqual(result.returncode, 0, result.stderr)
        self.ok("profile", *(profile_args or ("--change", "app.py:200")))
        self.ok("approve", "--publish", "push", "--publish", "pr")

    def isolate(self, task="T1"):
        branch = "feat/task" if task == "T1" else f"feat/{task}"
        path = self.worktree if task == "T1" else self.stage / f"worktree-{task}"
        self.git("worktree", "add", "-q", "-b", branch, str(path), "origin/main", cwd=self.repo)
        self.ok("workspace", "--path", str(path), task=task)
        return path

    def start(self, *profile_args, **options):
        self.plan(*profile_args, **options)
        self.isolate()

    def publish(self):
        self.git("push", "-q", "-f", "origin", "feat/task")
        self.ok("pr", "--number", "7", "--url", "https://example.invalid/pull/7",
                "--head", self.git("rev-parse", "HEAD"))
