"""Write a run's report and its PR verification section from recorded evidence."""

import gates
import planning
import policy
import scenarios
import split


START = "<!-- phoenixtw-verification:start -->"
END = "<!-- phoenixtw-verification:end -->"
VALUE_LIMIT = 160
MARKDOWN = str.maketrans({"\\": "\\\\", "|": "\\|", "`": "\\`", "[": "\\[", "<": "&lt;", "@": "&#64;&#8203;",
                          "#": "#&#8203;"})
VERIFIED, FAILED, PENDING = "✅ verified", "❌ failed", "⏳ not verified yet"
SKIPPED = "not run (documentation only)"
REMOVED = "removed from the plan after approval:"


def shortened(value):
    text = scenarios.one_line(str(value))
    return text if len(text) <= VALUE_LIMIT else f"{text[:VALUE_LIMIT - 1]}…"


def inert(value):
    """Make untrusted text one line that cannot break a table, link or mention."""
    return scenarios.one_line(str(value)).translate(MARKDOWN)


def escape(value):
    return shortened(value).translate(MARKDOWN)


def code(value):
    safe = shortened(value).replace("`", "'").replace("<!--", "<! --")
    return f"`{safe}`"


def verdict_label(run):
    label = policy.LABELS[run["profile"]["name"]]
    return f"{label} (local, unpublished)" if run["repo"]["local"] else label


def usage_lines(calls):
    totals = {}
    for call in calls:
        key = (call["role"], call["model"])
        total = totals.setdefault(key, {"calls": 0, "failed": 0, "in": 0, "cached": 0, "out": 0,
                                        "seconds": 0.0, "cost": 0.0})
        tokens = call.get("tokens", {})
        total["calls"] += 1
        total["failed"] += call["status"] != "ok"
        total["in"] += tokens.get("input", 0) + tokens.get("cache_write", 0)
        total["cached"] += tokens.get("cache_read", 0)
        total["out"] += tokens.get("output", 0)
        total["seconds"] += call.get("seconds", 0)
        total["cost"] += call.get("cost_usd") or 0
    return [f"- {role} {model}: {t['calls']} call(s), {t['failed']} failed, {t['in']} in, {t['cached']} cached, "
            f"{t['out']} out, {t['seconds']:.0f}s" + (f", ${t['cost']:.2f}" if t["cost"] else "")
            for (role, model), t in totals.items()]


def is_current(run, gate):
    """Say whether this gate's evidence belongs to the commit in the worktree."""
    return gates.evidence_state(run, gate) in ("done", "failed")


def documentation_only(run):
    worktree = gates.live_worktree(run)
    if run["profile"].get("name") != "fast" or not worktree:
        return False
    changes = gates.changed_files(worktree, run["repo"]["base_sha"])
    by_mode = gates.code_by_mode(worktree, run["repo"]["base_sha"])
    return bool(changes) and not policy.first_code(changes, by_mode)


def kiwi_entries(run):
    """Return Kiwi's scenario entries by id, only when they are for this commit."""
    if not is_current(run, "qa"):
        return None
    return {entry["id"]: entry for entry in run["evidence"]["qa"].get("scenarios", [])}


def outcome_of(run, entry):
    if entry["status"] == "failed":
        return FAILED, f"Kiwi: {escape(entry['observed'])}"
    if entry["status"] != "passed":
        return PENDING, f"Kiwi: {escape(entry['status'])}"
    if run["evidence"]["qa"]["verdict"] != "CERTIFIED":
        return PENDING, "Kiwi: passed, but the run is not certified"
    return VERIFIED, f"Kiwi: {escape(entry['observed'])}"


def scenario_rows(run):
    """Return (scenario, result, proof) for every scenario in the scope."""
    items = run["scope"].get("scenarios", [])
    if documentation_only(run):
        return [(item, SKIPPED, "none") for item in items]
    entries = kiwi_entries(run)
    if entries is None:
        unrecorded = gates.unrecorded_qa(run)
        reason = "the latest Kiwi run is not recorded" if unrecorded else "Kiwi has not run on this commit"
        return [(item, PENDING, reason) for item in items]
    return [(item, *(outcome_of(run, entries[item["id"]]) if item["id"] in entries
                     else (PENDING, "Kiwi did not report it"))) for item in items]


def verified_count(rows):
    return sum(result == VERIFIED for _, result, _ in rows)


def noted_findings(run):
    """Return Kiwi's non-blocking findings, only when they are for this commit."""
    return run["evidence"]["qa"].get("noted", []) if is_current(run, "qa") else []


def removed_lines(run, label, shown):
    """Return one line per approved scenario that the scope no longer lists."""
    return [f"- {label} {item['id']} {shown(item['when'])} -> {shown(item['expect'])}"
            + (f" (Kiwi: {shown(item['status'])})" if item.get("status") else "")
            for item in planning.removed_scenarios(run)]


def report_lines(run, failures):
    """Return one run's report, derived from its evidence and gate failures."""
    profile = run["profile"]
    lines = [f"# {run['task']['title'] or run['task']['id']}",
             f"Result: {verdict_label(run) if not failures else 'incomplete, not verified'}",
             f"Profile: {profile.get('name', 'not set')}"]
    if profile.get("overridden"):
        lines.append(f"Override from {profile['recommended']}: {profile['reason']}")
    rows = scenario_rows(run)
    if rows:
        lines.append(f"Scenarios: {verified_count(rows)}/{len(rows)} verified")
    lines += removed_lines(run, REMOVED, scenarios.one_line)
    lines += [f"- Kiwi also noted: {scenarios.one_line(text)}" for text in noted_findings(run)]
    if run["approval"].get("by") == "auto":
        lines.append("Approved by: auto (user started an auto run)")
    lines += [f"- {stage}: {state}" for stage, state in gates.stages(run).items()]
    lines += [f"- outstanding: {failure}" for failure in failures]
    review = run["evidence"]["review"]
    if review:
        lines.append(f"Review rounds: {review['round']}")
    for finding in run["findings"]:
        challenged = finding.get("challenge")
        note = "" if not challenged else f" (challenge {'agreed' if challenged['agreed'] else 'disagreed'})"
        lines.append(f"- {finding['id']} {finding['status']}{note}: {finding['detail']}"
                     + (f" | {finding['evidence']}" if finding["evidence"] else ""))
    lines += [f"- unblocked: {item['reason']} (was: {'; '.join(item['cleared'])})" for item in run["unblocks"]]
    if run["scope"].get("assumptions"):
        lines.append("Assumptions made without the user:")
        lines += [f"- {item}" for item in run["scope"]["assumptions"]]
    lines += usage_lines(run["calls"])
    if run["pr"]["url"]:
        lines.append(f"PR: {run['pr']['url']} at {run['pr']['head']}")
    return lines


def split_report_lines(directory, run):
    """Return the parent's title and result followed by every part's report."""
    judged = split.judge_parts(directory, run)
    result = "every part passed its profile's gates" + (" (local, unpublished)" if run["repo"]["local"] else "")
    if any(failures for _, failures in judged):
        result = "incomplete, not verified"
    lines = [f"# {run['task']['title'] or run['task']['id']}", f"Result: {result}", "Profile: split"]
    lines += removed_lines(run, REMOVED, scenarios.one_line)
    for part, failures in judged:
        lines += ["", *report_lines(part, failures)]
    return lines


def left_to_do(failures, rows):
    unverified = [item["id"] for item, result, _ in rows if result not in (VERIFIED, SKIPPED)]
    remaining = [*failures, *([f"scenarios not verified: {', '.join(unverified)}"] if unverified else [])]
    return ["Left to do:", "", *[f"- {inert(item)}" for item in remaining], ""] if remaining else []


def summary_sentence(run, rows, commit, ready):
    result = f"Result: {verdict_label(run) if ready else 'incomplete, not verified'}."
    if not rows:
        return f"No scenarios listed. {result}"
    if all(status == SKIPPED for _, status, _ in rows):
        return f"{len(rows)} scenario(s) listed, {SKIPPED}. {result}"
    at = f" at `{commit}`" if commit else ""
    return f"{verified_count(rows)}/{len(rows)} scenarios verified{at}. {result}"


def table_lines(rows):
    if not rows:
        return []
    lines = ["| ID | Scenario | Expected | Result | Proof |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {item['id']} | {inert(item['when'])} | {inert(item['expect'])} | {result} | {proof} |"
              for item, result, proof in rows]
    return [*lines, ""]


def review_lines(run):
    if is_current(run, "review"):
        uncovered = run["evidence"]["review"].get("uncovered")
        if uncovered is None:
            return []
        named = "; ".join(map(escape, uncovered)) or "the reviewer named nothing"
        return [f"- **Not covered:** {named}"]
    if documentation_only(run) and not run["evidence"]["review"]:
        return ["- **Review and Kiwi:** not run; only documents changed"]
    return []


def coverage_lines(run, rows):
    lines = review_lines(run)
    listed = {item["kind"] for item, _, _ in rows}
    unlisted = [kind for kind in scenarios.KINDS if kind not in listed]
    if rows and unlisted:
        lines.append(f"- **No scenario listed for:** {', '.join(unlisted)}")
    known = {item["id"] for item, _, _ in rows}
    extra = [entry for key, entry in (kiwi_entries(run) or {}).items() if key not in known]
    if extra:
        passed = sum(entry["status"] == "passed" for entry in extra)
        lines.append(f"- Kiwi also ran {len(extra)} more scenario(s), {passed} passed")
    return lines + [f"- **Kiwi also noted:** {inert(text)}" for text in noted_findings(run)]


def checks_line(run):
    state = gates.evidence_state(run, "checks")
    commands, word = run["scope"].get("checks", []), "not run on this commit"
    if state == "done":
        word = "passed"
    elif state == "failed":
        results = run["evidence"]["checks"]["commands"]
        failed = [item["command"] for item in results if item["exit_code"] != 0 or item["timed_out"]]
        commands, word = failed or commands, "failed"
    return f"- **Checks:** {', '.join(map(code, commands)) or 'none'} {word}"


def ci_line(run, outcome):
    if run["repo"]["local"]:
        return "- **CI:** local run, not published"
    if not outcome:
        reason = "the PR does not show this commit" if run["pr"]["url"] else "no PR recorded"
        return f"- **CI:** unknown: {reason}"
    detail = escape(outcome["detail"])
    words = {"pass": detail, "fail": f"failed: {detail}", "pending": f"pending: {detail}",
             "none": "no checks reported on this PR", "unknown": f"unknown: {detail}"}
    return f"- **CI:** {words[outcome['state']]}"


def ci_ready(run, outcome):
    return run["repo"]["local"] or bool(outcome) and outcome["state"] in ("pass", "none")


def section_lines(run, failures, outcome):
    """Return the PR body's verification section for this run."""
    rows = scenario_rows(run)
    proven = all(result in (VERIFIED, SKIPPED) for _, result, _ in rows)
    ready = not failures and proven and ci_ready(run, outcome)
    worktree = gates.live_worktree(run)
    commit = gates.head(worktree)[:12] if worktree else ""
    lines = [START, f"## Ready to merge: {'YES' if ready else 'NO'}", ""]
    if not ready:
        lines += left_to_do(failures, rows)
    removed = removed_lines(run, "**Removed from the plan after approval:**", escape)
    lines += [summary_sentence(run, rows, commit, ready), "", *removed, *([""] if removed else []),
              *table_lines(rows), *coverage_lines(run, rows),
              checks_line(run), ci_line(run, outcome)]
    assumptions = run["scope"].get("assumptions", [])
    if assumptions:
        lines.append(f"- **Assumed without you:** {'; '.join(map(escape, assumptions))}")
    if commit:
        lines += ["", f"This covers commit `{commit}` only. A later commit is not verified."]
    return [*lines, END]
