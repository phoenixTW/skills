#!/usr/bin/env python3
"""Run Kiwi against an isolated real UI/API fixture with a signed-in harness."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import runpy
import socket
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "skills/in-progress/qa"
FIXTURE = ROOT / "evals/fixtures/kiwi"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("claude", "codex"))
    parser.add_argument("variant", choices=("passing", "broken"))
    parser.add_argument("--surface", choices=("ui", "api"), default="ui")
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    directory = Path(tempfile.mkdtemp(prefix=f"kiwi-{args.provider}-{args.variant}-{args.surface}-")).resolve()
    repo, artifacts = directory / "candidate", directory / "qa"
    shutil.copytree(FIXTURE, repo)
    artifacts.mkdir()
    print(f"Pilot artifacts: {directory}", flush=True)
    if args.variant == "broken":
        app = repo / "app.py"
        app.write_text(app.read_text().replace("if not 1 <= value <= 10:", "if not 0 <= value <= 10:"))
    subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=repo, check=True)
    extension = "md" if args.provider == "claude" else "toml"
    source = ROOT / "agents" / ("codex" if args.provider == "codex" else "")
    destination = repo / ("." + args.provider) / "agents"
    destination.mkdir(parents=True)
    for path in source.glob("phoenix-qa-*." + extension):
        shutil.copyfile(path, destination / path.name)
    for argv in (["init", "-q"], ["add", "-A"], ["-c", "user.name=Kiwi Pilot", "-c", "user.email=pilot@example.invalid", "commit", "-qm", "Fixture candidate"]):
        subprocess.run(["git", *argv], cwd=repo, check=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = os.environ.copy()
    for key in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SANDBOX"):
        env.pop(key, None)
    env.update(KIWI_QA_PORT=str(port), KIWI_QA_RESULTS=str(artifacts / "playwright-results"))
    contract = repo / ("contract-api.md" if args.surface == "api" else "contract.md")
    prompt = (f"Invoke the exact Phoenix Kiwi QA skill {QA / 'SKILL.md'} by reading it and its referenced files. "
              f"QA the task in {contract} against this candidate repository. "
              f"Write all your artifacts to {artifacts}. Use native fresh subagents (or the portable prompts in independent native contexts) and retain the actual role IDs. "
              f"The project's documented local tests are installed. Use port {port} and the artifact path for Playwright results; "
              "limit actions to this disposable candidate and the artifact directory, with loopback services only. "
              "Perform the full workflow, including the independent summarizer and its machine-readable review. "
              "No application source edits or publication. Report the actual verdict; the fixture expectation is intentionally withheld. "
              "Record the actual child session IDs as both session_id and trace_ref. For Claude use the child agent ID.")
    (directory / "prompt.txt").write_text(prompt)
    if args.provider == "codex":
        command = ["codex", "-a", "never", "exec", "--sandbox", "workspace-write", "-c",
                   "sandbox_workspace_write.network_access=true", "--add-dir", str(artifacts), "--json"]
    else:
        command = ["claude", "-p", "--verbose", "--output-format", "stream-json", "--setting-sources", "project",
                   "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--permission-mode", "acceptEdits",
                   "--allowedTools", "Agent,Read,Glob,Grep,Bash,Write,Edit", "--add-dir", str(artifacts), "--no-session-persistence"]
    if args.model:
        command += ["--model", args.model]
    with (directory / "trace.jsonl").open("w") as stdout, (directory / "stderr.log").open("w") as stderr:
        with subprocess.Popen(command, cwd=repo, stdin=subprocess.PIPE, text=True, stdout=stdout, stderr=stderr,
                              env=env, start_new_session=True) as process:
            try:
                process.communicate(prompt, timeout=args.timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                print(f"Pilot interrupted or timed out; partial evidence retained in {directory}", flush=True)
                return 1
            exit_status = process.returncode
    print(f"Provider exit {exit_status}; inspect {directory / 'trace.jsonl'} and {artifacts}", flush=True)
    if exit_status:
        return exit_status
    verifier = runpy.run_path(str(QA / "scripts/validate.py"))
    try:
        events = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines() if line.strip()]
        verdict = verifier["validate_report"](artifacts, events)
        team = json.loads((artifacts / "qa-team.json").read_text())
        roles = {entry["role"] for entry in team["roles"]}
        if not {"general", "automation", "summarizer"} <= roles:
            raise ValueError("Pilot did not run all three independent core roles")
        verifier["verify_delegation"](team, events)
        review = json.loads((artifacts / "qa-review.json").read_text())
        expected = "CERTIFIED" if args.variant == "passing" else "FAILED"
        if verdict != expected or review["verdict"] != expected:
            raise ValueError(f"Expected {expected}; observed {verdict} / {review['verdict']}")
    except (ValueError, OSError, KeyError) as error:
        print(f"Pilot failed: {error}")
        return 1
    print(f"Pilot passed: {verdict}; actual independent core roles verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
