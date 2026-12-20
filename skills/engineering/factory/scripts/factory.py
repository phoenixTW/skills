#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema[format-nongpl]>=4.23,<5"]
# ///
"""Run a six-stage, cross-provider factory in a dedicated Git worktree."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import signal
import shutil
import subprocess
import sys
import uuid

from jsonschema import Draft202012Validator, ValidationError

SKILL = Path(__file__).resolve().parents[1]
STAGES = ("blueprint", "implementation", "review", "fixes", "qa", "pr")
COMPANION_SKILLS = ("blueprint", "coding-standards", "tdd", "refactoring", "codebase-design", "code-simplification", "code-review", "qa", "pr", "accessibility-engineering", "performance-optimization")
DEFAULT_MODELS = {
    "blueprint": ["claude-opus-5-5", "medium"],
    "implementation": ["claude-sonnet-5-5", "high"],
    "review": ["gpt-6.2-sol", "medium"],
    "qa": ["gpt-6.1-terra", "high"],
    "pr": ["gpt-6-luna", "low"],
}
STRING = {"type": "string", "minLength": 1}


class FactoryError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise FactoryError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def command(args, cwd, *, prompt=None, timeout=300, log=None):
    # Child CLIs need to start their own sessions, even when invoked from Claude/Codex.
    env = os.environ.copy()
    for key in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SANDBOX"):
        env.pop(key, None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GH_PROMPT_DISABLED"] = "1"
    if log is not None:
        # Retain partial logs on timeouts and avoid buffering large agent transcripts.
        with log.open("w", encoding="utf-8") as stdout, log.with_suffix(".stderr").open("w", encoding="utf-8") as stderr:
            with subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, text=True,
                                  stdout=stdout, stderr=stderr, env=env, start_new_session=True) as process:
                try:
                    process.communicate(prompt or "", timeout=timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt):
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    raise
                result = process
        require(result.returncode == 0, f"{args[0]} exited {result.returncode}; see {log} and its .stderr")
        return log.read_text(encoding="utf-8")
    result = subprocess.run(args, cwd=cwd, input=prompt or "", text=True,
                            capture_output=True, env=env, timeout=timeout)
    require(result.returncode == 0, f"{args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def git(cwd, *args):
    return command(["git", *args], cwd)


def clean(cwd):
    return not git(cwd, "status", "--porcelain", "--untracked-files=all")


def object_schema(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def array(item):
    return {"type": "array", "items": item}


def choices(*values):
    return {"type": "string", "enum": list(values)}


SCENARIO = object_schema(id=STRING, category=choices("happy", "edge", "failure"), setup=STRING, action=STRING, expected=STRING)
SCHEMAS = {
    "blueprint": object_schema(status=choices("ready", "blocked"), plan=STRING, scenarios=array(SCENARIO)),
    "implementation": object_schema(status=choices("ready", "blocked"), summary=STRING, checks=array(STRING)),
    "review": object_schema(status=choices("complete", "blocked"), summary=STRING, findings=array(object_schema(
        id=STRING, severity=choices("critical", "high", "medium", "low"), location=STRING, detail=STRING))),
    "fixes": object_schema(status=choices("ready", "blocked"), summary=STRING, checks=array(STRING), resolutions=array(object_schema(
        id=STRING, status=choices("fixed", "rejected", "unresolved"), evidence=STRING))),
    "qa": object_schema(status=choices("ready", "blocked"), summary=STRING),
    "pr": object_schema(status=choices("ready", "blocked"), title=STRING, body=STRING),
}


def indexed(items):
    result = {item["id"]: item for item in items}
    require(len(result) == len(items) and all(result), "Duplicate or empty IDs in stage output")
    return result


def validate_shape(value, schema):
    try:
        Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER).validate(value)
    except ValidationError as error:
        raise FactoryError(f"Invalid structured output at {error.json_path}: {error.message}") from error


def load_config(repo):
    path = repo / ".factory.json"
    config = read_json(path) if path.exists() else {}
    require(isinstance(config, dict) and set(config) <= {"base_branch", "models", "timeout_seconds", "claude_permission_mode", "checks"}, "Invalid .factory.json fields")
    models = {**DEFAULT_MODELS, **config.get("models", {})}
    require(set(models) == set(DEFAULT_MODELS), "Unknown model stage in .factory.json")
    for model in models.values():
        require(isinstance(model, list) and len(model) == 2 and isinstance(model[0], str) and model[0] and model[1] in {"low", "medium", "high", "xhigh", "max"}, "Models must be [model ID, effort]")
    config["models"] = models
    config.setdefault("timeout_seconds", 3600)
    config.setdefault("claude_permission_mode", "auto")
    config.setdefault("checks", [])
    require(type(config["timeout_seconds"]) is int and config["timeout_seconds"] > 0, "Invalid timeout_seconds")
    require(config["claude_permission_mode"] in {"auto", "acceptEdits", "dontAsk", "bypassPermissions"}, "Invalid Claude permission mode")
    require(isinstance(config["checks"], list) and all(isinstance(c, list) and c and all(isinstance(a, str) and a for a in c) for c in config["checks"]), "checks must be argv arrays")
    return config


def skill_path(name):
    for directory in (SKILL.parent, SKILL.parent.parent / "engineering", SKILL.parent.parent / "in-progress", SKILL.parent.parent / "productivity"):
        path = directory / name / "SKILL.md"
        if path.is_file():
            if name == "qa" and not (path.parent / "assets/qa-review.schema.json").is_file():
                continue
            return path
    raise FactoryError(f"Required Phoenix skill {name} is missing or incompatible; install the full Phoenix plugin or factory dependencies")


def snapshot_skills(directory):
    """Keep the exact skill instructions and their references available in the run."""
    for name in COMPANION_SKILLS:
        shutil.copytree(skill_path(name).parent, directory / "skills" / name)
    return {str(path.relative_to(directory)): digest(path) for path in (directory / "skills").rglob("*") if path.is_file()}


def command_payload(invocation):
    """Remove Codex's shell launcher while preserving the exact executed command."""
    try:
        argv = shlex.split(invocation)
    except ValueError:
        return invocation.strip()
    if len(argv) == 3 and Path(argv[0]).name in {"bash", "zsh", "sh", "dash"} and argv[1] in {"-lc", "-c"}:
        return argv[2].strip()
    return invocation.strip()


def matches_execution(item, invocation):
    if item["type"] == "command_execution":
        return item.get("exit_code") == 0 and command_payload(item.get("command", "")) == command_payload(invocation)
    result = item.get("result")
    if item.get("status") != "completed" or item.get("error") or not result:
        return False
    if isinstance(result, dict) and (result.get("is_error") or result.get("isError")):
        return False
    try:
        expected = json.loads(invocation)
    except ValueError:
        return False
    return expected == {key: item.get(key) for key in ("server", "tool", "arguments")}


def github_repo(repo, *, push=False):
    remotes = git(repo, "remote", "get-url", *(["--push", "--all"] if push else []), "origin").splitlines()
    require(len(remotes) == 1, "Factory requires exactly one GitHub origin URL")
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?", remotes[0])
    require(match, "Factory publication requires a GitHub origin URL; use --local for other repositories")
    return match[1]


class Run:
    def __init__(self, directory):
        self.directory = directory.resolve()
        self.state_path = self.directory / "state.json"
        self.state = read_json(self.state_path)
        self.worktree = self.directory / "worktree"
        self.config = self.state["config"]

    def save(self):
        write_json(self.state_path, self.state)

    def path(self, name):
        return self.directory / name

    def output(self, stage):
        return read_json(self.path(stage + ".json"))

    def instructions(self, *names):
        sections = []
        for name in names:
            path = self.path(f"skills/{name}/SKILL.md")
            sections.append(f"Phoenix skill {name} ({path}); resolve its relative references from that path:\n{path.read_text(encoding='utf-8')}")
        return "\n\n".join(sections) + "\n\nThe factory stage instructions below override interactive approval and publication steps in the skills. Follow the specified structured output contract.\n"


    def assert_candidate(self, *, allow_dirty=False):
        require(git(self.worktree, "branch", "--show-current") == self.state["branch"], "Factory worktree branch changed")
        require(git(self.worktree, "rev-parse", "HEAD") == self.state["candidate"], "Factory candidate HEAD changed unexpectedly")
        require(allow_dirty or clean(self.worktree), "Factory candidate has unexpected source changes")

    def stage_log(self, stage):
        log = self.path(stage + ".stdout")
        if log.exists():
            attempt = uuid.uuid4().hex
            log.rename(self.path(f"{stage}-{attempt}.stdout"))
            stderr = log.with_suffix(".stderr")
            if stderr.exists():
                stderr.rename(self.path(f"{stage}-{attempt}.stderr"))
        return log

    def claude(self, stage, prompt, *, resume=None, compact=False):
        model, effort = self.config["models"]["implementation" if stage in {"fixes", "compact"} else stage]
        session = resume or str(uuid.uuid4())
        args = ["claude", "-p", "--model", model, "--effort", effort, "--permission-prompts", "none",
                "--permission-mode", "dontAsk" if stage == "blueprint" else self.config["claude_permission_mode"], "--add-dir", str(self.directory)]
        if stage == "blueprint":
            args += ["--tools", "Read,Glob,Grep,WebSearch,WebFetch,Bash", "--allowedTools",
                     "Bash(gh issue view *),Bash(git log *),Bash(git show *),Bash(git ls-files *)"]
        args += ["--resume" if resume else "--session-id", session]
        if compact:
            args += ["--output-format", "stream-json", "--verbose"]
        else:
            args += ["--output-format", "json", "--json-schema", json.dumps(SCHEMAS[stage])]
        response = command(args, self.worktree, prompt=prompt, timeout=self.config["timeout_seconds"], log=self.stage_log(stage))
        events = [json.loads(line) for line in response.splitlines() if line.strip()] if compact else [json.loads(response)]
        result = next((event for event in reversed(events) if event.get("type") == "result"), {})
        require(result.get("subtype") == "success" and not result.get("is_error") and result.get("session_id") == session, f"Claude {stage} did not complete in session {session}")
        if compact:
            require(any(event.get("type") == "system" and event.get("subtype") == "compact_boundary" for event in events), "Claude did not confirm session compaction")
            return session
        return result.get("structured_output"), session

    def codex(self, stage, prompt):
        model, effort = self.config["models"][stage]
        schema = self.path(stage + ".schema.json")
        write_json(schema, SCHEMAS[stage])
        last = self.path(stage + ".response.json")
        last.unlink(missing_ok=True)
        args = ["codex", "-a", "never", "exec", "--model", model, "-c", f'model_reasoning_effort="{effort}"',
                "--sandbox", "workspace-write" if stage == "qa" else "read-only", "--json", "--output-schema", str(schema), "-o", str(last)]
        if stage == "qa":
            args += ["--add-dir", str(self.path("qa"))]
        response = command(args + ["-"], self.worktree, prompt=prompt, timeout=self.config["timeout_seconds"], log=self.stage_log(stage))
        events = [json.loads(line) for line in response.splitlines() if line.strip()]
        session = next((event.get("thread_id") for event in events if event.get("type") == "thread.started"), None)
        require(session and any(event.get("type") == "turn.completed" for event in events) and not any(event.get("type") == "turn.failed" for event in events), f"Codex {stage} did not complete")
        return read_json(last), session

    def commit(self, stage, entry):
        self.assert_candidate(allow_dirty=True)
        git(self.worktree, "add", "-A")
        tree = git(self.worktree, "write-tree")
        require(tree != git(self.worktree, "rev-parse", self.state["base_sha"] + "^{tree}"), "Implementation produced no source changes")
        self.state["pending_commit"] = {"stage": stage, "entry": entry, "tree": tree, "parent": self.state["candidate"]}
        self.save()
        self.finish_commit()

    def finish_commit(self):
        pending = self.state["pending_commit"]
        parent, tree, stage = pending["parent"], pending["tree"], pending["stage"]
        require(git(self.worktree, "branch", "--show-current") == self.state["branch"], "Factory worktree branch changed")
        self.verify_history()
        for name, sha in pending["entry"]["artifacts"].items():
            require(digest(self.path(name)) == sha, f"Pending handoff changed: {name}")
        head = git(self.worktree, "rev-parse", "HEAD")
        if head == parent:
            require(git(self.worktree, "write-tree") == tree and not git(self.worktree, "diff", "--name-only") and not git(self.worktree, "ls-files", "--others", "--exclude-standard"), "Pending commit source changed")
            if tree != git(self.worktree, "rev-parse", "HEAD^{tree}"):
                git(self.worktree, "commit", "-m", f"factory: {stage}")
                head = git(self.worktree, "rev-parse", "HEAD")
        require(git(self.worktree, "rev-parse", "HEAD^{tree}") == tree and clean(self.worktree), "Pending commit tree changed")
        require(head == parent or git(self.worktree, "rev-list", "--parents", "-n", "1", head).split()[1:] == [parent], "Pending commit ancestry changed")
        require(git(self.worktree, "diff", "--name-only", self.state["base_sha"], head), "Implementation produced no committed changes")
        self.state["candidate"] = head
        pending["entry"]["candidate"] = head
        self.state["completed"][stage] = pending["entry"]
        del self.state["pending_commit"]
        self.save()

    def prompt(self, stage):
        base = self.state["base_sha"]
        candidate = self.state["candidate"]
        common = (f"You are the {stage} stage of an unattended software factory. Work only in this isolated worktree. "
                  f"Base commit: {base}. Candidate commit: {candidate}. "
                  "The caller has authorized this run without intermediary questions. Resolve facts yourself; report blockers explicitly. "
                  "The runner owns git commits, pushes and PR creation. Do not commit, switch branches, push or publish. Leave only intended source and regression test changes in the worktree.\n")
        blueprint = f"Read the immutable blueprint {self.path('BLUEPRINT.md')} and structured scenario list {self.path('blueprint.json')}. "
        if stage == "blueprint":
            return common + self.instructions("blueprint", "coding-standards", "tdd") + (
                "\nUse the blueprint format, but override its interactive approval and file-writing steps. Return plan Markdown with goal, constraints, file/method touch list, call flow, TDD seams and ordered steps. "
                "Return all acceptance criteria as explicit uniquely identified required happy/edge/failure scenarios in the scenarios array. The runner accepts these seams and writes the blueprint. "
                "Report blocked if essential decisions or ticket contents cannot be determined.\nRequirement:\n" + self.path("request.md").read_text())
        if stage == "implementation":
            return common + blueprint + self.instructions("tdd", "code-simplification", "coding-standards") + (
                "\nThe blueprint authorizes its test seams. Implement using /tdd red-green slices first, then apply Code Simplification in this same session. "
                "Run relevant typechecks and tests, record exact commands and observed results, and report blocked for incomplete implementation or failed required checks. Leave source and regression tests ready to commit.")
        if stage == "review":
            return common + blueprint + self.instructions("code-review") + (
                f"\nRead git diff {base}...{candidate} and the repository standards. Perform both standards and spec review independently within your fresh session. "
                "Return all actionable findings with stable IDs, severity, location, trigger, consequence and supporting evidence in detail. Complete may include findings. Blocked means review could not be performed. Keep source unchanged.")
        if stage == "fixes":
            return common + blueprint + f"Read review findings from {self.path('review.json')}. " + (
                f"Also resolve QA defects described in {self.state['qa_repair_report']}. " if self.state.get("qa_repair_report") else "") + (
                "Resume implementation and fix every valid finding using the original TDD seams. Rerun affected checks. Return one resolution per finding with concrete evidence; rejected findings must provide evidence of invalidity. Report blocked for unresolved findings.")
        if stage == "qa":
            return common + blueprint + self.instructions("qa") + (
                f"\nUse {self.path('qa')} as the QA artifact destination. Write qa-plan.md, qa-report.json and qa-report.md plus retained evidence per QA skill. "
                f"Set blueprint SHA-256 to {digest(self.path('BLUEPRINT.md'))}. Use the exact scenario IDs, categories, Setup, Action and Expected strings from blueprint.json. "
                "Independently execute every required scenario, audit applicable unit/integration/acceptance coverage, retain actual command logs and hash evidence. "
                f"Also verify the review resolutions in {self.path('fixes.json')}. "
                "Record the exact candidate revision and observed source identity. Keep application source unchanged. Return ready only with a ready QA report. No required skips or unproven scenarios."
                + (f"\nFor risk-triggered specialties, use the snapshotted companion guidance {self.path('skills/accessibility-engineering/SKILL.md')} and {self.path('skills/performance-optimization/SKILL.md')} where applicable. "
                   "Use native Codex delegation with distinct actual spawned thread IDs in qa-team.json (use the child ID as trace_ref). Wait for the delegated roles, preserve their returned outputs, and include the independent review artifacts required by the snapshotted QA skill. If native delegation or its evidence is unavailable, report blocked." if self.path("skills/qa/assets/qa-review.schema.json").is_file() else ""))
        report = read_json(self.path("qa/qa-report.json"))
        facts = {
            "blueprint": self.path("BLUEPRINT.md").read_text(encoding="utf-8"),
            "implementation": self.output("implementation"), "review": self.output("review"),
            "fixes": self.output("fixes"), "qa_scenarios": report["scenarios"],
            "qa_summary": self.path("qa/qa-report.md").read_text(encoding="utf-8"),
            "candidate_diff_stat": git(self.worktree, "diff", "--stat", base, candidate),
            "configured_checks": self.config["checks"],
        }
        return common + self.instructions("pr") + (
            "\nAll required QA and configured check gates have already passed. Draft a concise PR title and body with concrete evidence and review disposition from the supplied handoffs. "
            "The complete facts are embedded below; no filesystem tools are required. Return ready only for an actual PR draft, or blocked if drafting is impossible. "
            "Do not include local-only artifact links, secrets, or claim unexecuted checks. The runner publishes your draft.\nHandoffs:\n" + json.dumps(facts, ensure_ascii=False))


    def verify_qa_review(self, events):
        """Validate the new QA contract using the snapshotted skill's verifier."""
        verifier = self.path("skills/qa/scripts/validate.py")
        if not self.path("skills/qa/assets/qa-review.schema.json").is_file():
            return  # Existing runs retain the gate from before independent QA.
        require(verifier.is_file(), "QA independent review verifier is missing")
        validate_report = runpy.run_path(str(verifier))["validate_report"]
        try:
            require(validate_report(self.path("qa"), events) == "CERTIFIED", "QA is not certified")
        except (ValueError, OSError, KeyError) as error:
            raise FactoryError(str(error)) from error

    def verify_qa(self, *, allow_replay=False):
        """Validate the publication-relevant subset of the QA skill's evidence contract."""
        qa = self.path("qa")
        report = read_json(qa / "qa-report.json")
        validate_shape(report, read_json(self.path("skills/qa/assets/qa-report.schema.json")))
        require(report["schema_version"] == 1 and report["recommendation"] == "ready" and not report["limitations"], "QA is not ready")
        require(report["blueprint"]["sha256"] == digest(self.path("BLUEPRINT.md")), "QA blueprint hash mismatch")
        require(any(Path(repo["path"]).resolve() == self.worktree and repo["candidate_revision"] == self.state["candidate"] and repo["observed_revision"] == self.state["candidate"] for repo in report["repositories"]), "QA candidate mismatch")
        require(all(repo["source_unchanged"] is True and repo["candidate_revision"] == repo["observed_revision"] and repo["source_state_before"] == repo["source_state_after"] for repo in report["repositories"]), "QA source changed")
        require(not any(finding["blocking"] for finding in report["findings"]), "QA has blocking findings")
        expected = indexed(self.output("blueprint")["scenarios"])
        scenarios = indexed(report["scenarios"])
        checks = indexed(report["checks"])
        artifacts = indexed(report["artifacts"])
        events = [json.loads(line) for line in self.path("qa.stdout").read_text().splitlines() if line.strip()]
        executed = [event["item"] for event in events if event.get("type") == "item.completed" and event.get("item", {}).get("type") in {"command_execution", "mcp_tool_call"}]
        require(executed, "QA transcript contains no executed commands or MCP tools")
        replay_dir = self.path("qa-replay")
        replay_path = replay_dir / "factory-replays.json"
        if allow_replay:
            require(not replay_dir.exists(), "QA replay directory already exists")
            replay_dir.mkdir()
        replays = read_json(replay_path) if replay_path.exists() else {
            "candidate": self.state["candidate"], "report_sha256": digest(qa / "qa-report.json"), "checks": {},
        }
        require(replays["candidate"] == self.state["candidate"] and replays["report_sha256"] == digest(qa / "qa-report.json"), "QA replay inputs changed")

        def replay(check):
            key = check["id"]
            invocation = check["command"]
            cwd = Path(check["cwd"]).resolve()
            if key not in replays["checks"]:
                require(allow_replay and not invocation.lstrip().startswith("{") and (cwd.is_relative_to(self.worktree) or cwd.is_relative_to(qa)), f"QA check {key} has no matching successful tool execution and cannot be replayed")
                # A QA agent may run several tests through a subprocess wrapper. Independently
                # execute the reported check so the evidence is tied to a real exit status.
                log = replay_dir / ("factory-replay-" + hashlib.sha256(key.encode()).hexdigest()[:16] + ".log")
                command(["codex", "sandbox", "--permission-profile", ":workspace", "-C", str(cwd), "--", "/bin/sh", "-c", invocation],
                        cwd, timeout=self.config["timeout_seconds"], log=log)
                self.assert_candidate()
                replays["checks"][key] = {"command": invocation, "cwd": str(cwd), "exit_status": 0,
                    "artifacts": {str(path.relative_to(replay_dir)): digest(path) for path in (log, log.with_suffix(".stderr"))}}
                write_json(replay_path, replays)
            entry = replays["checks"][key]
            require(entry["command"] == invocation and entry["cwd"] == str(cwd) and entry["exit_status"] == 0 and entry["artifacts"], f"QA check {key} replay changed")
            for name, sha in entry["artifacts"].items():
                path = (replay_dir / name).resolve()
                require(path.is_relative_to(replay_dir) and path.is_file() and digest(path) == sha, f"QA check {key} replay evidence changed")
        require(set(report["required_scenario_ids"]) == set(expected) == {key for key, value in scenarios.items() if value["required"] is True}, "QA did not account for every blueprint scenario")
        kiwi = self.path("skills/qa/assets/qa-review.schema.json").is_file()
        for artifact in artifacts.values():
            path = (qa / artifact["path"]).resolve()
            require(path.is_relative_to(qa) and path.is_file() and (path.stat().st_size or (kiwi and artifact["kind"] == "command_log")) and digest(path) == artifact["sha256"], "QA evidence is missing, external or changed")

        self.verify_qa_review(events)

        def evidence(ids):
            require(ids and set(ids) <= set(artifacts), "QA evidence references missing artifacts")

        def passed_checks(ids):
            require(ids and set(ids) <= set(checks), "QA scenario has missing checks")
            for key in ids:
                check = checks[key]
                require(check["status"] == "passed" and check["executed"] is True and check["exit_status"] == 0 and check["command"] and check["started_at"] and check["ended_at"], f"QA check {key} did not execute successfully")
                evidence(check["evidence_ids"])
                invocation = check["command"]
                if not any(matches_execution(item, invocation) for item in executed):
                    replay(check)
                require(any(artifacts[artifact_id]["kind"] in {"command_log", "response", "screenshot", "trace"} and (qa / artifacts[artifact_id]["path"]).stat().st_size for artifact_id in check["evidence_ids"]), f"QA check {key} lacks execution evidence")

        passed_checks([key for key, check in checks.items() if check["required"] is True])
        for key, scenario in expected.items():
            actual = scenarios[key]
            require(all(actual[field] == value for field, value in scenario.items()), f"QA changed blueprint scenario {key}")
            require(actual["status"] == "passed" and actual["observed"], f"QA scenario {key} did not pass")
            require(all(checks.get(check_id, {}).get("required") is True for check_id in actual["check_ids"]), f"QA scenario {key} must use required checks")
            passed_checks(actual["check_ids"])
            evidence(actual["evidence_ids"])
            require(actual["coverage"]["acceptance"]["applicable"] is True, f"QA scenario {key} has no acceptance check")
            for level in ("unit", "integration", "acceptance"):
                coverage = actual["coverage"][level]
                if coverage["applicable"] is True:
                    require(coverage["status"] == "covered" and coverage["test_refs"], f"QA {key} lacks {level} coverage")
                    passed_checks(coverage["check_ids"])
                else:
                    require(coverage["applicable"] is False and coverage["status"] == "not_applicable" and coverage["rationale"], f"QA {key} lacks coverage rationale")
        for name in ("qa-plan.md", "qa-report.md"):
            require((qa / name).is_file() and (qa / name).stat().st_size > 0, f"Missing {name}")

    def verify_history(self):
        for name, sha in self.state["input_artifacts"].items():
            require(self.path(name).is_file() and digest(self.path(name)) == sha, f"Run input changed: {name}")
        for entry in self.state["completed"].values():
            for name, sha in entry["artifacts"].items():
                require(self.path(name).is_file() and digest(self.path(name)) == sha, f"Previous handoff changed: {name}")

    def publish(self, draft):
        self.verify_history()
        self.verify_qa()
        self.assert_candidate()
        if self.state["local"]:
            return None
        repo = self.state["github_repo"]
        branch = self.state["branch"]
        base = self.state["base_branch"]
        require(github_repo(self.worktree) == repo and github_repo(self.worktree, push=True) == repo, "GitHub origin or push URL changed")
        # An interrupted create may already have opened the PR. Query by exact head/base before retrying.
        existing = json.loads(command(["gh", "pr", "list", "--repo", repo, "--head", branch, "--base", base,
                                       "--state", "all", "--json", "url,headRefOid,state"], self.worktree))
        if existing:
            require(len(existing) == 1 and existing[0]["state"] == "OPEN" and existing[0]["headRefOid"] == self.state["candidate"], "Existing PR does not match verified candidate")
            return existing[0]["url"]
        git(self.worktree, "push", "origin", f"{self.state['candidate']}:refs/heads/{branch}")
        url = command(["gh", "pr", "create", "--repo", repo, "--base", base, "--head", branch,
                       "--title", draft["title"], "--body-file", str(self.path("PR.md"))], self.worktree)
        pr = json.loads(command(["gh", "pr", "view", url, "--repo", repo, "--json", "url,headRefOid,state"], self.worktree))
        require(pr["state"] == "OPEN" and pr["headRefOid"] == self.state["candidate"], "Created PR does not match verified candidate")
        return pr["url"]

    def execute_stage(self, stage):
        self.verify_history()
        self.assert_candidate(allow_dirty=stage in {"implementation", "fixes"} and self.state["stage"] == stage)
        self.state.update(status="running", stage=stage, error=None)
        self.save()
        print(f"[{stage}] {self.state['candidate']}", flush=True)
        if stage == "fixes" and not self.state.get("compacted"):
            self.claude("compact", "/compact Preserve implementation decisions, blueprint, test seams and check results.",
                        resume=self.state["completed"]["implementation"]["session"], compact=True)
            self.state["compacted"] = True
            self.save()
        if stage == "qa":
            # A fresh attempt must not reuse evidence from a failed QA attempt.
            qa = self.path("qa")
            if qa.exists():
                qa.rename(self.path("qa-attempt-" + uuid.uuid4().hex))
            qa.mkdir()
            replay_dir = self.path("qa-replay")
            if replay_dir.exists():
                replay_dir.rename(self.path("qa-replay-attempt-" + uuid.uuid4().hex))
        if stage in {"blueprint", "implementation", "fixes"}:
            resume = self.state["completed"]["implementation"]["session"] if stage == "fixes" else None
            value, session = self.claude(stage, self.prompt(stage), resume=resume)
        else:
            value, session = self.codex(stage, self.prompt(stage))
        if stage != "fixes":
            require(session not in {entry["session"] for entry in self.state["completed"].values()}, "Fresh stage reused an earlier session ID")
        validate_shape(value, SCHEMAS[stage])
        write_json(self.path(stage + ".json"), value)
        require(value.get("status") != "blocked", f"{stage} reported a blocker; see {stage}.json")
        artifacts = [stage + ".json", stage + ".stdout"]
        if stage == "blueprint":
            require(indexed(value["scenarios"]), "Blueprint requires at least one acceptance scenario")
            scenarios = "\n".join(f"### {s['id']} ({s['category']})\n- Setup: {s['setup']}\n- Action: {s['action']}\n- Expected: {s['expected']}\n" for s in value["scenarios"])
            self.path("BLUEPRINT.md").write_text(value["plan"] + "\n\n## Required scenarios\n\n" + scenarios, encoding="utf-8")
            artifacts.append("BLUEPRINT.md")
        elif stage == "review":
            indexed(value["findings"])
        elif stage == "fixes":
            findings = indexed(self.output("review")["findings"])
            resolutions = indexed(value["resolutions"])
            require(set(findings) == set(resolutions), "Review findings missing dispositions")
            for key, finding in findings.items():
                status = resolutions[key]["status"]
                require(status != "unresolved" and (finding["severity"] not in {"critical", "high"} or status == "fixed"), f"Blocking or unresolved review finding {key}")
        if stage in {"implementation", "fixes"}:
            require(value["checks"], f"{stage} did not record verification commands")
        else:
            self.assert_candidate()
        if stage == "qa":
            self.verify_qa(allow_replay=True)
            for index, argv in enumerate(self.config["checks"]):
                log = f"qa/configured-check-{index}.log"
                command(argv, self.worktree, timeout=self.config["timeout_seconds"], log=self.path(log))
                artifacts.extend([log, str(Path(log).with_suffix(".stderr"))])
            self.assert_candidate()
            artifacts.extend(["qa/qa-report.json", "qa/qa-report.md", "qa/qa-plan.md"])
            if self.path("qa-replay/factory-replays.json").exists():
                artifacts.append("qa-replay/factory-replays.json")
                artifacts.extend("qa-replay/" + name for replay in read_json(self.path("qa-replay/factory-replays.json"))["checks"].values() for name in replay["artifacts"])
        if stage == "pr":
            self.path("PR.md").write_text(value["body"] + "\n", encoding="utf-8")
            self.state["pr_url"] = self.publish(value)
            artifacts.append("PR.md")
        self.verify_history()
        entry = {"session": session, "candidate": self.state["candidate"],
                 "artifacts": {name: digest(self.path(name)) for name in artifacts}}
        if stage in {"implementation", "fixes"}:
            self.commit(stage, entry)
        else:
            self.state["completed"][stage] = entry
            self.save()

    def prepare_qa_repair(self):
        require(self.state["status"] == "failed" and self.state["stage"] == "qa" and "fixes" in self.state["completed"], "--repair-qa requires a failed QA stage")
        self.assert_candidate()
        self.verify_history()
        require(self.path("qa/qa-report.json").is_file(), "No QA defect report is available; retry QA normally")
        archive = self.path("qa-repair-" + uuid.uuid4().hex)
        archive.mkdir()
        shutil.copytree(self.path("qa"), archive / "qa")
        shutil.copy2(self.path("fixes.json"), archive / "fixes.json")
        write_json(archive / "state.json", self.state)
        self.state["qa_repair_report"] = str(archive / "qa/qa-report.json")
        del self.state["completed"]["fixes"]
        self.state.update(compacted=False, stage="fixes", status="pending", error=None)
        self.save()

    def execute(self, *, repair_qa=False):
        with self.path("lock").open("w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise FactoryError("Factory run is already active") from error
            # Reload after acquiring the lock in case another process advanced the run.
            self.state = read_json(self.state_path)
            try:
                if repair_qa:
                    self.prepare_qa_repair()
                if self.state.get("pending_commit"):
                    self.finish_commit()
                for stage in STAGES:
                    if stage not in self.state["completed"]:
                        self.execute_stage(stage)
                self.state.update(status="complete", stage=None, error=None)
                self.save()
                print(self.state.get("pr_url") or f"Local candidate: {self.state['candidate']}", flush=True)
            except (FactoryError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired, KeyboardInterrupt) as error:
                self.state.update(status="failed", error=str(error) or type(error).__name__)
                self.save()
                raise FactoryError(f"{self.state['stage']}: {self.state['error']}") from error


def start(args):
    request = args.task_file.read_text(encoding="utf-8") if args.task_file else args.task
    require(request and request.strip(), "Supply a requirement with --task or --task-file")
    repo = Path(git(Path.cwd(), "rev-parse", "--show-toplevel"))
    config = load_config(repo)
    for name in COMPANION_SKILLS:
        skill_path(name)
    command(["claude", "--version"], repo)
    command(["codex", "--version"], repo)
    github = None
    if args.local:
        base = config.get("base_branch") or git(repo, "rev-parse", "HEAD")
        base_sha = git(repo, "rev-parse", "--verify", base + "^{commit}")
    else:
        github = github_repo(repo)
        metadata = json.loads(command(["gh", "repo", "view", github, "--json", "defaultBranchRef"], repo))
        base = config.get("base_branch") or metadata["defaultBranchRef"]["name"]
        git(repo, "check-ref-format", "--branch", base)
        fetch_ref = "refs/phoenix-factory/" + uuid.uuid4().hex
        git(repo, "fetch", "--no-tags", "origin", f"refs/heads/{base}:{fetch_ref}")
        try:
            base_sha = git(repo, "rev-parse", fetch_ref)
        finally:
            git(repo, "update-ref", "-d", fetch_ref)
        require(github_repo(repo, push=True) == github, "GitHub origin push URL differs from fetch URL")
    run_id = uuid.uuid4().hex
    root = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "phoenix-factory"
    directory = (root / run_id).resolve()
    directory.mkdir(parents=True, mode=0o700)
    input_artifacts = snapshot_skills(directory)
    branch = "factory/" + run_id
    git(repo, "worktree", "add", "-b", branch, str(directory / "worktree"), base_sha)
    (directory / "request.md").write_text(request, encoding="utf-8")
    input_artifacts["request.md"] = digest(directory / "request.md")
    write_json(directory / "state.json", {"version": 1, "repo": str(repo), "github_repo": github, "base_branch": base,
               "base_sha": base_sha, "candidate": base_sha, "branch": branch, "config": config, "local": args.local,
               "status": "pending", "stage": None, "error": None, "completed": {}, "pr_url": None, "input_artifacts": input_artifacts})
    print(f"Run: {directory}", flush=True)
    Run(directory).execute()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("start")
    task = new.add_mutually_exclusive_group(required=True)
    task.add_argument("--task")
    task.add_argument("--task-file", type=Path)
    new.add_argument("--local", action="store_true", help="Complete all stages and prepare PR body locally without publishing")
    resume = sub.add_parser("resume")
    resume.add_argument("run", type=Path)
    resume.add_argument("--repair-qa", action="store_true", help="Resume Sonnet to fix defects from failed QA, then rerun fresh QA")
    sub.add_parser("status").add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "start":
            start(args)
        elif args.command == "resume":
            Run(args.run).execute(repair_qa=args.repair_qa)
        else:
            print(json.dumps(Run(args.run).state, indent=2))
    except (FactoryError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print(f"Factory stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
