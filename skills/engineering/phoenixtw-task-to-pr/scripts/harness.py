"""Run model CLIs and checks as bounded processes and read their event streams."""

import json
import os
import signal
import subprocess
import time
from pathlib import Path


STRIPPED_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SANDBOX")
CODEX_TOOL_ITEMS = ("command_execution", "file_change", "mcp_tool_call", "web_search", "collab_tool_call")
SEVERITIES = ("P0", "P1", "P2", "P3")
FINDING_KEYS = ("severity", "axis", "location", "trigger", "consequence", "fix")


def run_process(argv, stdin, cwd, timeout, log_path):
    """Run argv in its own process group, streaming output to log_path."""
    env = {key: value for key, value in os.environ.items() if key not in STRIPPED_ENV}
    started = time.monotonic()
    with open(log_path, "wb") as log, open(f"{log_path}.err", "wb") as errors:
        process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=log, stderr=errors,
                                   start_new_session=True)
        timed_out = False
        try:
            process.communicate(stdin.encode(), timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    return {"exit_code": process.returncode, "timed_out": timed_out,
            "seconds": round(time.monotonic() - started, 2)}


def events(log_path):
    for line in Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def parse_claude(log_path):
    """Read a stream-json trace; usage covers the worker and its subagents."""
    result, tool_uses = None, 0
    for event in events(log_path):
        if event.get("type") == "assistant":
            tool_uses += sum(part.get("type") == "tool_use" and part.get("name") != "StructuredOutput"
                             for part in event.get("message", {}).get("content", []) if isinstance(part, dict))
        elif event.get("type") == "result":
            result = event
    if result is None:
        return {"ok": False, "message": "", "structured": None, "tool_uses": tool_uses}
    tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for usage in result.get("modelUsage", {}).values():
        tokens["input"] += usage.get("inputTokens", 0)
        tokens["output"] += usage.get("outputTokens", 0)
        tokens["cache_read"] += usage.get("cacheReadInputTokens", 0)
        tokens["cache_write"] += usage.get("cacheCreationInputTokens", 0)
    return {"ok": not result.get("is_error"), "message": result.get("result", ""),
            "structured": result.get("structured_output"), "tokens": tokens, "tool_uses": tool_uses,
            "cost_usd": result.get("total_cost_usd"), "turns": result.get("num_turns"),
            "denials": len(result.get("permission_denials", []))}


def parse_codex(log_path):
    """Read codex exec events; input tokens exclude cached ones, as Claude's do."""
    message, tool_uses, completed, failed = "", 0, 0, False
    tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for event in events(log_path):
        kind, item = event.get("type"), event.get("item", {})
        if kind == "item.completed":
            if item.get("type") == "agent_message":
                message = item.get("text", "")
            elif item.get("type") in CODEX_TOOL_ITEMS:
                tool_uses += 1
        elif kind == "turn.completed":
            completed += 1
            usage = event.get("usage", {})
            cached = usage.get("cached_input_tokens", 0)
            tokens["input"] += usage.get("input_tokens", 0) - cached
            tokens["cache_read"] += cached
            tokens["cache_write"] += usage.get("cache_write_input_tokens", 0)
            tokens["output"] += usage.get("output_tokens", 0)
        elif kind == "turn.failed":
            failed = True
    return {"ok": bool(completed) and not failed, "message": message, "structured": as_object(message),
            "tokens": tokens, "tool_uses": tool_uses, "turns": completed}


def parse_text(log_path):
    """Any other harness: its whole output is the final message."""
    message = Path(log_path).read_text(encoding="utf-8", errors="replace").strip()
    return {"ok": True, "message": message, "structured": as_object(message)}


def as_object(text):
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


PARSERS = {"claude": parse_claude, "codex": parse_codex, "text": parse_text}


def invoke(route, prompt, cwd, timeout, log_path):
    """Run one model worker; status is ok, failed, timeout or unavailable."""
    try:
        process = run_process(route.argv, prompt, cwd, timeout, log_path)
    except OSError as error:
        return {"status": "unavailable", "error": str(error), "seconds": 0, "exit_code": None}
    outcome = PARSERS.get(route.events, parse_text)(log_path)
    ok = outcome.pop("ok")
    status = "timeout" if process["timed_out"] else "ok" if ok and process["exit_code"] == 0 else "failed"
    return {**outcome, "status": status, "exit_code": process["exit_code"], "seconds": process["seconds"]}


def check_review(payload, head):
    """Return the findings of a usable review or explain why it cannot count."""
    if not isinstance(payload, dict):
        raise ValueError("no structured verdict")
    findings = payload.get("findings")
    if payload.get("reviewed_head") != head:
        raise ValueError(f"reviewed_head {payload.get('reviewed_head')!r} is not {head}")
    if not isinstance(findings, list) or not all(
            isinstance(item, dict) and all(isinstance(item.get(key), str) and item[key] for key in FINDING_KEYS)
            and item["severity"] in SEVERITIES for item in findings):
        raise ValueError("findings are incomplete")
    uncovered = payload.get("uncovered", [])
    if not isinstance(uncovered, list) or not all(isinstance(item, str) for item in uncovered):
        raise ValueError("uncovered must be a list of strings")
    if (payload.get("verdict"), bool(findings)) not in (("clean", False), ("findings", True)):
        raise ValueError(f"verdict {payload.get('verdict')!r} disagrees with {len(findings)} finding(s)")
    return findings
