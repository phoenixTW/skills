#!/usr/bin/env python3
"""Check task-to-PR scenarios, their Kiwi proof, the CI gate and the PR verification section."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from task_to_pr_sandbox import SKILL, Sandbox

sys.path.insert(0, str(SKILL / "scripts"))

import gates
import policy
import report
import scenarios


BLUEPRINT = """# Blueprint: totals

## Happy path

<!-- 9. **Commented out** -->
1. **Quantity is 2**
   - Setup: one item priced 20.00
   - Action: ask for the total
   - Expected: returns 40.00
     with two decimals

<!--
## Edge cases

1. **Only an example**
-->

## EDGE CASES

1. **Quantity is huge**
   - **Setup:** one item
   - **Expected**: no overflow

## Failure scenarios

1. **Quantity is 0** → answers 400
2. **Price is missing**

## Touch list

1. **Not a scenario**
"""
HAPPY = {"kind": "happy", "when": "quantity is 2", "expect": "returns the total for 2", "criteria": ["AC1"]}
FAILURE = {"kind": "failure", "when": "quantity is 0", "expect": '400 "quantity must be > 0"', "criteria": ["AC2"]}
CRITERIA = ["value is 2", "quantity 0 is rejected"]


def stored(key, kind, when, expect, criteria=(), setup="", action="", source="scope"):
    return {"id": key, "kind": kind, "when": when, "expect": expect, "criteria": list(criteria), "setup": setup,
            "action": action, "source": source}


def opened(case, blueprint=None, **scope):
    box = Sandbox(case)
    if blueprint:
        (box.repo / "PLAN.md").write_text(blueprint)
        scope["blueprint"] = "PLAN.md"
    box.ok("init")
    result = box.scope(**scope)
    case.assertEqual(result.returncode, 0, result.stderr)
    return box


class ScopeTest(unittest.TestCase):
    def test_scope_numbers_listed_scenarios_within_their_kind(self):
        box = Sandbox(self)
        box.ok("init")
        second = {**HAPPY, "when": "quantity is 3"}

        result = box.scope(acceptance=CRITERIA, scenarios=[HAPPY, FAILURE, second])

        self.assertEqual(box.record()["scope"]["scenarios"], [
            stored("H1", "happy", "quantity is 2", "returns the total for 2", ["AC1"]),
            stored("F1", "failure", "quantity is 0", '400 "quantity must be > 0"', ["AC2"]),
            stored("H2", "happy", "quantity is 3", "returns the total for 2", ["AC1"])])
        self.assertEqual(result.stdout.splitlines()[1:], [
            "H1 happy: quantity is 2 -> returns the total for 2",
            'F1 failure: quantity is 0 -> 400 "quantity must be > 0"',
            "H2 happy: quantity is 3 -> returns the total for 2"])

    def test_scope_refuses_a_malformed_scenario(self):
        box = Sandbox(self)
        box.ok("init")
        cases = ("H1", [5], [{**HAPPY, "kind": "sad"}], [{**HAPPY, "when": " "}], [{**HAPPY, "expect": 4}],
                 [{**HAPPY, "criteria": []}], [{**HAPPY, "criteria": ["AC2"]}], [{**HAPPY, "criteria": "AC1"}],
                 [{**HAPPY, "extra": "x"}])

        results = [box.scope(scenarios=scenarios) for scenarios in cases]

        self.assertEqual([(result.returncode, result.stderr.startswith("refused: scenario"), "Traceback" in
                           result.stderr) for result in results], [(1, True, False)] * len(cases))
        self.assertEqual(box.record()["scope"], {})

    def test_blueprint_scenarios_come_first_and_skip_comments_and_fences(self):
        box = opened(self, blueprint=BLUEPRINT, scenarios=[HAPPY])

        scenarios = box.record()["scope"]["scenarios"]

        self.assertEqual(scenarios, [
            stored("H1", "happy", "Quantity is 2", "returns 40.00 with two decimals", setup="one item priced 20.00",
                   action="ask for the total", source="blueprint"),
            stored("E1", "edge", "Quantity is huge", "no overflow", setup="one item", source="blueprint"),
            stored("F1", "failure", "Quantity is 0", "answers 400", source="blueprint"),
            stored("F2", "failure", "Price is missing", "Price is missing", source="blueprint"),
            stored("H2", "happy", "quantity is 2", "returns the total for 2", ["AC1"])])

    def test_blueprint_labels_written_on_one_line_are_still_read(self):
        plan = ("## Edge cases\n\n1. **New commit**\n   - Setup: ready run. Action: commit a change, then\n"
                "     report. Expected: NO.\n")
        box = opened(self, blueprint=plan, scenarios=[])

        scenarios = box.record()["scope"]["scenarios"]

        self.assertEqual(scenarios, [stored("E1", "edge", "New commit", "NO.", setup="ready run.",
                                            action="commit a change, then report.", source="blueprint")])

    def test_scope_hash_changes_only_with_listed_scenarios(self):
        box = opened(self, scenarios=[])
        empty = box.record()["scope"]["sha256"]

        box.scope(scenarios=[HAPPY])
        listed = box.record()["scope"]["sha256"]
        box.scope(scenarios=[])

        self.assertEqual((box.record()["scope"]["sha256"], listed != empty), (empty, True))


EDGE = "## Edge cases\n\n"


def parsed(plan):
    """Return each parsed scenario's kind and name, or the refusal."""
    try:
        return [(item["kind"], item["when"]) for item in scenarios.parse_blueprint(plan)]
    except policy.PolicyError as error:
        return str(error)


def stray(number, line, title="Edge cases"):
    return f'blueprint line {number} under "{title}" is not a numbered scenario: {line}'


ZERO = [("edge", "zero")]
TWO = [("edge", "one <!-- unclosed"), ("edge", "zero")]


class BlueprintTest(unittest.TestCase):
    def test_only_an_explicit_empty_note_may_precede_the_first_scenario(self):
        notes = ("None.", "none yet", "N/A", "n/a: no edges", "Not applicable here.", "  NONE")
        prose = ("Nonetheless it may fail", "Nothing", "The upload may be empty", "(none)", "_None_",
                 "not applicablex")

        results = [parsed(EDGE + line + "\n") for line in (*notes, *prose)]

        self.assertEqual(results, [[]] * len(notes) + [stray(3, line) for line in prose])

    def test_scenarios_under_any_other_heading_are_refused(self):
        item = "\n\n1. **zero**\n"
        refused = ("## Scenarios", "## Failure cases", "## Negative scenarios", "### Other Cases", "# Scenario")
        allowed = ("## Touch list", "## Showcase", "## Casework")
        section_first = "## Edge cases" + item + "\n## Notes\n"

        results = [parsed(section_first + heading + item) for heading in (*refused, *allowed)]
        empty = parsed("## Scenarios\n\nSee below.\n\n## Edge cases" + item)
        nested = parsed(section_first + "### Edge cases" + item)

        titles = [heading.lstrip("# ") for heading in refused]
        self.assertEqual(results, [f'blueprint line 6 has scenarios under "{title}"; use Happy path, Edge cases or '
                                   "Failure scenarios" for title in titles] + [ZERO] * len(allowed))
        self.assertEqual((empty, nested), (ZERO, "blueprint line 6 must be a level-2 heading: ### Edge cases"))

    def test_outdented_bullet_ends_a_label(self):
        plan = EDGE + "1. **zero**\n     - Expected: rejected\n   - a later note\n"

        items = scenarios.parse_blueprint(plan)

        self.assertEqual([item["expect"] for item in items], ["rejected"])

    def test_scenario_heading_at_another_level_is_refused_unless_its_section_exists(self):
        plans = ("## Happy path\n\n1. **one**\n\n### Edge cases\n\n1. **zero**\n",
                 "# Failure scenarios\n\n1. **zero**\n", " ## Edge cases\n\n1. **zero**\n",
                 "### Edge cases of the design\n\ntext\n\n## Edge cases\n\n1. **zero**\n")

        results = [parsed(plan) for plan in plans]

        self.assertEqual(results, [stray(5, "### Edge cases", "Happy path"),
                                   'blueprint line 1 must be a level-2 heading: # Failure scenarios',
                                   'blueprint line 1 must be a level-2 heading: ## Edge cases', ZERO])

    def test_every_variant_is_parsed_fully_or_refused(self):
        cases = (
            ("## Edge cases:\n\n1. **zero**\n", ZERO),
            ("## Failure scenarios (errors)\n\n1. **zero**\n", [("failure", "zero")]),
            (EDGE + "1) **zero**\n", ZERO),
            (EDGE + " 1. **zero**\n", ZERO),
            (EDGE + "- **zero**\n", stray(3, "- **zero**")),
            (EDGE + "1. one <!-- unclosed\n2. **zero**\n", TWO),
            (EDGE + "1. one <!-- unclosed\n2. **zero**\n\n<!-- note -->\n", TWO),
            (EDGE + "1. one <!-- unclosed\n   <!-- also\n2. **zero**\n\n<!-- note -->\n", TWO),
            (EDGE + "1. one <!-- unclosed <!-- note -->\n2. **zero**\n", TWO),
            (EDGE + "1. **zero**\nand more\n", stray(4, "and more")),
            (EDGE + "<!--\n1. **example**\n-->\n1. **zero**\n", ZERO),
            (EDGE + "1. **zero** <!-- 2. **example** -->\n", ZERO),
            (EDGE + "<!--\nexample\n-->\n- **zero**\n", stray(6, "- **zero**")),
            (EDGE + "```\n1. **zero**\n```\n", stray(3, "```")),
            (EDGE + "1. **zero**\n### Later\n1. **one**\n", stray(4, "### Later")),
            (EDGE + "1.\n", stray(3, "1.")),
            (EDGE + "    1. **zero**\n", stray(3, "1. **zero**")),
            (EDGE + "**zero**\n", stray(3, "**zero**")),
            (EDGE + "None.\n", []),
            (EDGE + "1. **zero**\n\t- Expected: 0\n  more\n", ZERO),
            (EDGE + "1. **zero**\n# Appendix\n- note\n", ZERO),
        )

        outcomes = [parsed(plan) for plan, _ in cases]

        self.assertEqual(outcomes, [expected for _, expected in cases])

    def test_scope_refuses_a_blueprint_line_it_cannot_read(self):
        box = Sandbox(self)
        (box.repo / "PLAN.md").write_text("## Failure scenarios\n\n- **zero**\n")
        box.ok("init")

        result = box.scope(blueprint="PLAN.md")

        self.assertEqual((result.returncode, result.stderr, box.record()["scope"]),
                         (1, f"refused: {stray(3, '- **zero**', 'Failure scenarios')}\n", {}))


class GapTest(unittest.TestCase):
    def test_approval_is_refused_while_a_scenario_gap_stands(self):
        cases = (([], "scenarios: list at least one happy, edge or failure scenario"),
                 ([HAPPY], "scenarios: nothing covers AC2"))

        outcomes = []
        for scenarios, reason in cases:
            box = opened(self, acceptance=CRITERIA, scenarios=scenarios)
            hint = box.ok("profile", "--change", "app.py:200")
            outcomes.append((reason in hint.splitlines(), box.refused("approve"), box.status()["stages"]["plan"]))

        self.assertEqual(outcomes, [(True, f"refused: {reason}\n", "pending") for _, reason in cases])

    def test_blueprint_scenarios_and_documentation_runs_need_no_coverage(self):
        planned = opened(self, blueprint=BLUEPRINT, acceptance=CRITERIA, scenarios=[])
        planned.ok("profile", "--change", "app.py:200")
        documented = opened(self, scenarios=[])
        documented.ok("profile", "--change", "README.md:2", "--cosmetic")

        outputs = [planned.ok("approve"), documented.ok("approve")]

        self.assertEqual(outputs, ["approved; publication: none\n"] * 2)


def reviewed(case, *profile_args, files=None, scope=None, local=False):
    """Return a run whose committed change has passed checks and review."""
    box = Sandbox(case)
    box.start(*profile_args, local=local, **(scope or {}))
    box.commit(files or {"app.py": "value = 2\n"})
    box.ok("adopt")
    box.ok("verify")
    box.ok("dispatch", "--role", "review")
    return box


def documented(case, **scope):
    """Return a fast run that has committed a documentation change and passed checks."""
    box = Sandbox(case)
    box.start("--change", "README.md:1", "--cosmetic", **scope)
    box.fake(claude={"write": {"README.md": "Spelled right.\n"}})
    box.ok("dispatch", "--role", "implement")
    box.commit({})
    box.ok("verify")
    return box


class KiwiRequirementTest(unittest.TestCase):
    def test_standard_run_without_kiwi_misses_qa(self):
        box = reviewed(self, local=True)

        output = box.refused("gate")

        self.assertEqual(output, "missing: qa\n")

    def test_standard_run_with_kiwi_passes(self):
        box = reviewed(self, local=True)
        certified = box.certify()

        output = box.ok("gate")

        self.assertEqual((certified.returncode, output), (0, "gate passed: Kiwi CERTIFIED (local, unpublished)\n"))

    def test_standard_kiwi_failure_is_repaired_by_the_routine_implementer(self):
        box = reviewed(self)
        box.certify(verdict="FAILED", findings=[{"id": "Q1", "blocking": True, "summary": "boundary off"}])

        box.fake(claude={"write": {"app.py": "value = 3\n"}})
        box.ok("dispatch", "--role", "implement")

        record = box.record()
        self.assertEqual((record["failures"]["qa"], record["calls"][-1]["model"]), (1, "claude-sonnet-5-6"))

    def test_typo_inside_a_code_file_is_standard_and_names_the_file(self):
        box = opened(self)

        output = box.ok("profile", "--change", "README.md:1", "--change", "app.py:1", "--change", "lib.py:1",
                        "--cosmetic")

        self.assertEqual(output.splitlines()[:2], [
            "profile: standard (recommended standard; signals: code:app.py)", "gates: checks, review, qa"])

    def test_override_to_fast_is_refused_on_code(self):
        box = opened(self)

        lowered = ("profile", "--change", "app.py:1", "--override", "fast", "--reason", "user asked")

        outputs = [box.refused(*lowered, *extra) for extra in ((), ("--cosmetic",))]

        self.assertEqual(outputs, ["refused: app.py is code; a code change always runs Kiwi\n"] * 2)

    def test_only_documents_are_fast(self):
        documents = ("README.md", "a.markdown", "a.rst", "a.adoc", "logo.PNG", "a.jpg", "a.jpeg", "a.gif", "a.webp",
                     "a.pdf", "LICENSE", "sub/NOTICE", "AUTHORS", "CHANGELOG", "README", "README.TXT", "LICENSE.txt")
        code = ("app.py", "config.json", "ci.yml", "Makefile", "requirements.txt", "requirements-dev.txt",
                "constraints.txt", "CMakeLists.txt", "LICENSE.py", "notes.txt", "docs/a.MDX", "a.svg", "readme.TXT",
                "Changelog", "scripts/changelog", "bin/notice.txt", "authors", "License")
        box = opened(self)

        names = []
        for path in (*documents, *code):
            names.append(box.ok("profile", "--change", f"{path}:1", "--cosmetic").split()[1])

        self.assertEqual(names, ["fast"] * len(documents) + ["standard"] * len(code))

    def test_declared_documentation_that_touches_code_returns_to_planning(self):
        box = documented(self, scenarios=[])
        box.commit({"app.py": "value = 2\n"})

        risen = box.refused("gate")
        box.ok("profile")
        replanned = (box.status()["stages"]["plan"], box.refused("gate"))

        self.assertIn("profile must rise to standard: code app.py", risen.splitlines())
        self.assertEqual(replanned[0], "pending")
        self.assertIn("scenarios: list at least one happy, edge or failure scenario", replanned[1].splitlines())

    def test_old_record_keeps_its_gates_without_a_scenario_gap(self):
        box = reviewed(self, local=True)
        record = box.record()
        del record["scope"]["scenarios"]
        box.record_path().write_text(json.dumps(record))

        outputs = [box.ok("status"), box.refused("gate"), box.ok("report")]

        self.assertEqual(outputs[1], "missing: qa\n")
        self.assertEqual(["scenarios" in text.lower() or "Traceback" in text for text in outputs], [False] * 3)


REVIEW_RULE = ("In uncovered, name each behaviour this diff changes that no scenario covers; report it as a finding "
               "too when leaving it unproven is a real risk. Otherwise return uncovered empty.")
RULES = {
    "implement_routine": "Write an automated test for each scenario below, asserting its expected outcome.",
    "review": REVIEW_RULE,
    "plan_review": "Report a missing happy, edge or failure scenario that the criteria need as a finding.",
    "qa": "Report every required scenario of the expectation file under its given id, as required.",
}


def report_of(*entries):
    """Return Kiwi report fields for (id, status, required) entries."""
    return {"required_scenario_ids": [key for key, _, required in entries if required],
            "scenarios": [{"id": key, "status": status, "required": required, "observed": f"saw {key}"}
                          for key, status, required in entries]}


class BriefTest(unittest.TestCase):
    def test_briefs_list_the_scenarios_and_their_rule(self):
        box = opened(self, blueprint="Plan\n", acceptance=CRITERIA, scenarios=[HAPPY, FAILURE])
        line = "- H1 happy: quantity is 2 -> returns the total for 2"

        briefs = {role: box.ok("brief", "--role", role) for role in RULES}

        self.assertEqual({role: (line in text.splitlines(), f"- {RULES[role]}" in text.splitlines())
                          for role, text in briefs.items()},
                         {"implement_routine": (True, True), "review": (True, True), "plan_review": (True, True),
                          "qa": (False, True)})

    def test_implementer_without_scenarios_gets_no_test_rule(self):
        box = opened(self, scenarios=[])

        text = box.ok("brief", "--role", "implement_routine")

        self.assertEqual(("## Scenarios" in text, RULES["implement_routine"] in text), (False, False))

    def test_review_records_what_no_scenario_covers(self):
        box = reviewed(self)

        box.fake(codex={"uncovered": ["concurrent orders"]})
        box.ok("dispatch", "--role", "review")

        self.assertEqual(box.record()["evidence"]["review"]["uncovered"], ["concurrent orders"])

    def test_review_output_without_uncovered_counts_as_empty(self):
        box = reviewed(self)
        head = box.git("rev-parse", "HEAD")

        box.fake(codex={"raw": json.dumps({"verdict": "clean", "reviewed_head": head, "findings": []})})
        box.ok("dispatch", "--role", "review")

        self.assertEqual(box.record()["evidence"]["review"]["uncovered"], [])

    def test_review_with_malformed_uncovered_is_unusable(self):
        box = reviewed(self)

        outputs = []
        for uncovered in ("none", [1]):
            box.fake(codex={"uncovered": uncovered})
            outputs.append("uncovered must be a list of strings" in box.refused("dispatch", "--role", "review"))

        self.assertEqual(outputs, [True, True])


class KiwiProofTest(unittest.TestCase):
    def test_expectation_lists_the_required_scenarios(self):
        box = opened(self, blueprint=BLUEPRINT, scenarios=[HAPPY])

        text = (box.record_path().parent / "qa/expectation.md").read_text()

        self.assertEqual(text.split("## Required scenarios\n\n")[1].splitlines(), [
            "Report each one under exactly this id, as a required scenario.",
            "",
            "- H1 (happy): Quantity is 2. Setup: one item priced 20.00. Action: ask for the total. "
            "Expected: returns 40.00 with two decimals.",
            "- E1 (edge): Quantity is huge. Setup: one item. Expected: no overflow.",
            "- F1 (failure): Quantity is 0. Expected: answers 400.",
            "- F2 (failure): Price is missing. Expected: Price is missing.",
            "- H2 (happy): quantity is 2. Expected: returns the total for 2."])

    def test_certification_without_every_scenario_is_rejected(self):
        box = reviewed(self, scope={"acceptance": CRITERIA, "scenarios": [HAPPY, FAILURE]})
        passed = ("H1", "passed", True)
        cases = ((report_of(passed), "scenario F1 is missing from the report"),
                 (report_of(passed, ("F1", "blocked", True)), "scenario F1 is blocked"),
                 (report_of(passed, ("F1", "passed", False)), "scenario F1 is not required"),
                 ({**report_of(passed, ("F1", "passed", True)), "required_scenario_ids": ["H1"]},
                  "scenario F1 is not required"),
                 ({"scenarios": "broken", "required_scenario_ids": 5}, "scenario H1 is missing from the report"))

        outcomes = []
        for report, problem in cases:
            result = box.certify(**report)
            outcomes.append((result.returncode, f"- {problem}" in result.stdout.splitlines(),
                             box.record()["evidence"]["qa"]["verdict"]))

        self.assertEqual(outcomes, [(1, True, "REJECTED")] * len(cases))

    def test_failed_scenario_is_recorded_with_what_kiwi_saw(self):
        box = reviewed(self, scope={"acceptance": CRITERIA, "scenarios": [HAPPY, FAILURE]})

        result = box.certify(verdict="FAILED", **report_of(("H1", "passed", True), ("F1", "failed", True)))

        self.assertEqual((result.returncode, box.record()["evidence"]["qa"]["scenarios"]), (1, [
            {"id": "H1", "status": "passed", "observed": "saw H1"},
            {"id": "F1", "status": "failed", "observed": "saw F1"}]))

    def test_critical_run_certifies_every_blueprint_scenario(self):
        box = Sandbox(self)
        (box.repo / "PLAN.md").write_text(BLUEPRINT)
        box.start("--change", "app.py:1", "--flag", "money", local=True, blueprint="PLAN.md", scenarios=[])
        box.commit({"app.py": "value = 2\n"})
        box.ok("adopt")
        box.ok("verify")
        box.ok("dispatch", "--role", "review")

        certified = box.certify()
        gate = box.ok("gate")

        self.assertEqual((certified.returncode, gate), (0, "gate passed: Kiwi CERTIFIED (local, unpublished)\n"))
        self.assertEqual([item["id"] for item in box.record()["evidence"]["qa"]["scenarios"]], ["H1", "E1", "F1", "F2"])


def ready(case, *profile_args, **options):
    """Return a published, certified run."""
    box = reviewed(case, *profile_args, **options)
    case.assertEqual(box.certify().returncode, 0)
    box.publish()
    return box


class CiGateTest(unittest.TestCase):
    def test_gate_reads_the_pr_checks_once(self):
        box = ready(self)
        before = len(box.gh_calls())

        output = box.ok("gate")

        self.assertEqual(output, "gate passed: Kiwi CERTIFIED\n")
        url = "https://example.invalid/pull/7"
        self.assertEqual(box.gh_calls()[before:], [
            {"argv": ["pr", "checks", url, "--json", "name,bucket"], "cwd": str(box.repo)},
            {"argv": ["pr", "view", url, "--json", "headRefOid,state,baseRefName"], "cwd": str(box.repo)}])

    def test_gate_names_checks_that_are_not_passing(self):
        box = ready(self)
        build, lint, docs = ({"name": name, "bucket": "pass"} for name in ("build", "lint", "docs"))
        cases = (({"checks": [{**build, "bucket": "fail"}, {**lint, "bucket": "cancel"}, docs], "exit": 1},
                  "CI failed: build, lint\n"),
                 ({"checks": [build, {**lint, "bucket": "pending"}], "exit": 8}, "CI pending: lint\n"),
                 ({"stderr": "HTTP 502\nmore detail", "exit": 1}, "CI unknown: HTTP 502\n"),
                 ({"raw": "{}"}, "CI unknown: unexpected gh output\n"))

        outputs = []
        for plan, _ in cases:
            box.fake(gh=plan)
            outputs.append(box.refused("gate"))

        self.assertEqual(outputs, [expected for _, expected in cases])

    def test_pr_without_checks_and_skipped_checks_pass(self):
        box = ready(self)
        plans = ({"stderr": "no checks reported on the 'feat/task' branch", "exit": 1},
                 {"checks": [{"name": "deploy", "bucket": "skipping"}]})

        outputs = []
        for plan in plans:
            box.fake(gh=plan)
            outputs.append(box.ok("gate"))

        self.assertEqual(outputs, ["gate passed: Kiwi CERTIFIED\n"] * 2)

    def test_checks_of_another_commit_are_unknown(self):
        box = ready(self)
        cases = (({"pr_head": "a" * 40}, "CI unknown: the PR shows aaaaaaaaaaaa\n"),
                 ({"view_stderr": "HTTP 502\nmore detail"}, "CI unknown: HTTP 502\n"),
                 ({"view_raw": "[]"}, "CI unknown: unexpected gh output\n"))

        outputs = []
        for plan, _ in cases:
            box.fake(gh=plan)
            outputs.append(box.refused("gate"))

        self.assertEqual(outputs, [expected for _, expected in cases])

    def test_open_or_merged_pr_on_the_run_base_passes(self):
        box = ready(self)

        outputs = []
        for state in ("OPEN", "MERGED"):
            box.fake(gh={"pr_state": state, "pr_base": "main"})
            outputs.append((box.ok("gate"), section(box)[1]))

        self.assertEqual(outputs, [("gate passed: Kiwi CERTIFIED\n", "## Ready to merge: YES")] * 2)

    def test_closed_or_retargeted_pr_is_unknown(self):
        box = ready(self)
        cases = (({"pr_state": "CLOSED"}, "CI unknown: the PR is closed"),
                 ({"pr_base": "release"}, "CI unknown: the PR targets release, not main"))

        outputs = []
        for plan, _ in cases:
            box.fake(gh=plan)
            lines = section(box)
            outputs.append((box.refused("gate"), lines[1], left_to_do(lines)))

        self.assertEqual(outputs, [(f"{reason}\n", "## Ready to merge: NO", [f"- {reason}"]) for _, reason in cases])

    def test_base_branch_containing_a_slash_stays_whole(self):
        box = Sandbox(self)
        box.git("push", "-q", "origin", "HEAD:feat/base", cwd=box.repo)
        box.git("fetch", "-q", "origin", cwd=box.repo)
        box.git("remote", "set-head", "origin", "feat/base", cwd=box.repo)
        box.start()
        box.commit({"app.py": "value = 2\n"})
        box.ok("adopt")
        box.ok("verify")
        box.ok("dispatch", "--role", "review")
        self.assertEqual(box.certify().returncode, 0)
        box.publish()
        box.fake(gh={"pr_base": "feat/base"})

        output = box.ok("gate")

        self.assertEqual((box.record()["repo"]["base_ref"], output),
                         ("origin/feat/base", "gate passed: Kiwi CERTIFIED\n"))

    def test_local_base_branch_containing_a_slash_stays_whole(self):
        run = {"repo": {"path": ".", "base_ref": "feat/base"}}

        with mock.patch.object(gates, "git", return_value="origin"):
            parts = gates.base_parts(run)

        self.assertEqual(parts, ("", "feat/base"))

    def test_view_without_state_or_base_is_unexpected(self):
        box = ready(self)
        commit = box.git("rev-parse", "HEAD")
        views = ({"headRefOid": commit, "baseRefName": "main"}, {"headRefOid": commit, "state": "OPEN"})

        outputs = []
        for view in views:
            box.fake(gh={"view_raw": json.dumps(view)})
            outputs.append(box.refused("gate"))

        self.assertEqual(outputs, ["CI unknown: unexpected gh output\n"] * 2)

    def test_missing_ci_outcome_fails_the_gate(self):
        failures = gates.ci_failures(None)

        self.assertEqual(failures, ["CI unknown: the checks were not read"])

    def test_missing_gh_is_unknown(self):
        box = ready(self)
        tools = box.stage / "tools"
        tools.mkdir()
        os.symlink(shutil.which("git"), tools / "git")
        box.env["PATH"] = str(tools)

        output = box.refused("gate")

        self.assertEqual((output.startswith("CI unknown: "), "gh" in output, "Traceback" in output),
                         (True, True, False))

    def test_slow_gh_is_unknown(self):
        run = {"pr": {"url": "u"}, "repo": {"path": "."}}
        expired = subprocess.TimeoutExpired("gh", 30)

        with mock.patch.object(gates.subprocess, "run", side_effect=expired) as called:
            outcome = gates.ci(run)

        self.assertEqual(outcome, {"state": "unknown", "detail": "gh pr checks timed out after 30s"})
        self.assertEqual(called.call_args.kwargs["timeout"], 30)

    def test_ci_is_not_read_without_a_published_head_or_for_status(self):
        box = ready(self)
        before = len(box.gh_calls())

        box.ok("status")
        box.ok("finding", "--add", "x")
        box.commit({"app.py": "value = 3\n"})
        box.refused("gate")

        self.assertEqual(len(box.gh_calls()), before)


START, END = "<!-- phoenixtw-verification:start -->", "<!-- phoenixtw-verification:end -->"
TABLE = ["| ID | Scenario | Expected | Result | Proof |", "| --- | --- | --- | --- | --- |"]
PAIR = {"acceptance": CRITERIA, "scenarios": [HAPPY, FAILURE]}


def section(box, task="T1"):
    return box.ok("report", "--pr", task=task).splitlines()


def rows(lines):
    return [line for line in lines if line.startswith(("| H", "| E", "| F"))]


def bullet(lines, label):
    return [line.split(":** ", 1)[1] for line in lines if line.startswith(f"- **{label}:**")]


def left_to_do(lines):
    start = lines.index("Left to do:") + 2
    return lines[start:lines.index("", start)]


def fail_first_listing(box):
    """Put a git on PATH that fails the first ls-remote and logs every one."""
    log, real = box.stage / "listings", shutil.which("git")
    wrapper = box.stage / "bin/git"
    wrapper.write_text(f"#!{sys.executable}\nimport os, sys\nfrom pathlib import Path\n"
                       f"log = Path({str(log)!r})\nif 'ls-remote' in sys.argv:\n"
                       "    first = not log.exists()\n    with log.open('a') as calls:\n"
                       "        calls.write('listed\\n')\n    if first:\n        sys.exit(128)\n"
                       f"os.execv({real!r}, [{real!r}, *sys.argv[1:]])\n")
    wrapper.chmod(0o755)
    return log


class SectionTest(unittest.TestCase):
    def test_ready_standard_run_lists_every_scenario_as_verified(self):
        box = ready(self, scope=PAIR)
        commit = box.git("rev-parse", "HEAD")[:12]

        box.ok("gate")
        output = section(box)

        self.assertEqual(output, [
            START, "## Ready to merge: YES", "",
            f"2/2 scenarios verified at `{commit}`. Result: Kiwi CERTIFIED.", "", *TABLE,
            "| H1 | quantity is 2 | returns the total for 2 | ✅ verified | Kiwi: H1 observed |",
            '| F1 | quantity is 0 | 400 "quantity must be > 0" | ✅ verified | Kiwi: F1 observed |', "",
            "- **Not covered:** the reviewer named nothing", "- **No scenario listed for:** edge",
            "- **Checks:** `true` passed", "- **CI:** 1 passed", "",
            f"This covers commit `{commit}` only. A later commit is not verified.", END])

    def test_ready_critical_run_lists_the_blueprint_scenarios(self):
        box = Sandbox(self)
        (box.repo / "PLAN.md").write_text(BLUEPRINT)
        box.start("--change", "app.py:1", "--flag", "money", blueprint="PLAN.md", scenarios=[])
        box.commit({"app.py": "value = 2\n"})
        box.ok("adopt")
        box.ok("verify")
        box.ok("dispatch", "--role", "review")
        box.certify()
        box.publish()

        box.ok("gate")
        output = section(box)

        self.assertEqual((output[1], [row.split(" | ")[3] for row in rows(output)]),
                         ("## Ready to merge: YES", ["✅ verified"] * 4))

    def test_documentation_run_says_no_review_or_kiwi_ran(self):
        box = documented(self, scenarios=[])
        box.publish()
        commit = box.git("rev-parse", "HEAD")[:12]

        output = section(box)

        self.assertEqual(output, [
            START, "## Ready to merge: YES", "",
            "No scenarios listed. Result: documentation only, checks passed, not Kiwi certified.", "",
            "- **Review and Kiwi:** not run; only documents changed", "- **Checks:** `true` passed",
            "- **CI:** 1 passed", "", f"This covers commit `{commit}` only. A later commit is not verified.", END])

    def test_documentation_run_does_not_wait_for_listed_scenarios(self):
        box = documented(self)
        box.publish()

        output = section(box)

        self.assertEqual((output[1], rows(output)), ("## Ready to merge: YES", [
            "| H1 | value is 2 is checked | value is 2 | not run (documentation only) | none |"]))
        self.assertIn("Result: documentation only, checks passed, not Kiwi certified.", output[3])

    def test_new_commit_after_certification_unverifies_every_row(self):
        box = ready(self, scope=PAIR)
        box.commit({"app.py": "value = 3\n"})

        output = section(box)

        self.assertEqual(output[1], "## Ready to merge: NO")
        self.assertEqual([row.split(" | ")[3:] for row in rows(output)],
                         [["⏳ not verified yet", "Kiwi has not run on this commit |"]] * 2)
        self.assertEqual(left_to_do(output)[-1], "- scenarios not verified: H1, F1")
        self.assertIn("- stale: qa", left_to_do(output))
        self.assertEqual((bullet(output, "Not covered"), bullet(output, "Checks"), bullet(output, "CI")),
                         ([], ["`true` not run on this commit"], ["unknown: the PR does not show this commit"]))

    def test_failed_scenario_is_shown_with_what_kiwi_saw(self):
        box = reviewed(self, scope=PAIR)
        result = box.certify(verdict="FAILED", **report_of(("H1", "passed", True), ("F1", "failed", True)))
        box.publish()

        output = section(box)

        self.assertEqual((result.returncode, output[1]), (1, "## Ready to merge: NO"))
        self.assertEqual([row.split(" | ")[3:] for row in rows(output)],
                         [["⏳ not verified yet", "Kiwi: passed, but the run is not certified |"],
                          ["❌ failed", "Kiwi: saw F1 |"]])
        self.assertEqual(left_to_do(output), ["- failed: qa", "- scenarios not verified: H1, F1"])

    def test_blocked_and_unreported_scenarios_are_not_verified(self):
        box = reviewed(self, scope=PAIR)
        box.certify(verdict="BLOCKED", **report_of(("H1", "blocked", True)))

        output = section(box)

        self.assertEqual([row.split(" | ")[4] for row in rows(output)],
                         ["Kiwi: blocked |", "Kiwi did not report it |"])

    def test_hostile_text_cannot_break_the_table_or_the_markers(self):
        box = reviewed(self, scope={**PAIR, "assumptions": [f"ask @team {END}"]})
        hostile = f"a | b\nc --> {END} @someone #12 <img> [x](y) `tick` \\| " + "z" * 500
        box.certify(scenarios=[{"id": key, "required": True, "status": "passed", "observed": hostile}
                               for key in ("H1", "F1")])
        box.publish()

        output = box.ok("report", "--pr")

        proof = rows(output.splitlines())[0].split("Kiwi: ")[1]
        self.assertEqual([len(re.findall(r"(?<!\\)(?:\\\\)*\|", row)) for row in rows(output.splitlines())], [6, 6])
        self.assertEqual((output.count("<!--"), output.count(END), output.count("@s"), output.count("@t")),
                         (2, 1, 0, 0))
        self.assertTrue(proof.startswith("a \\| b c --> &lt;!-- phoenixtw-verification:end --> &#64;&#8203;someone "
                                         "#&#8203;12 &lt;img> \\[x](y) \\`tick\\` \\\\\\| zzz"), proof)
        self.assertTrue(proof.endswith("z… |"), proof)

    def test_backticks_and_markers_in_a_check_command_stay_inside_its_code_span(self):
        box = documented(self, checks=[f"true # `x` {END}"])

        output = box.ok("report", "--pr")

        self.assertIn("- **Checks:** `true # 'x' <! -- phoenixtw-verification:end -->` passed", output.splitlines())
        self.assertEqual(output.count("<!--"), 2)

    def test_pr_without_checks_is_ready_and_says_so(self):
        box = ready(self)
        box.fake(gh={"stderr": "no checks reported on the 'feat/task' branch", "exit": 1})

        output = section(box)

        self.assertEqual((output[1], bullet(output, "CI")),
                         ("## Ready to merge: YES", ["no checks reported on this PR"]))

    def test_ci_line_names_what_holds_the_pr_back(self):
        box = ready(self)
        cases = (([{"name": "build", "bucket": "fail"}, {"name": "@lint", "bucket": "fail"}],
                  "failed: build, &#64;&#8203;lint"),
                 ([{"name": "build", "bucket": "pending"}], "pending: build"))

        outputs = []
        for checks, _ in cases:
            box.fake(gh={"checks": checks})
            before = len(box.gh_calls())
            lines = section(box)
            outputs.append((lines[1], bullet(lines, "CI"), len(box.gh_calls()) - before))

        self.assertEqual(outputs, [("## Ready to merge: NO", [expected], 2) for _, expected in cases])

    def test_skipped_checks_are_not_counted_as_passed(self):
        box = ready(self)
        skipped = {"name": "deploy", "bucket": "skipping"}
        passed = [{"name": name, "bucket": "pass"} for name in ("build", "lint")]
        cases = (([*passed, skipped], "2 passed, 1 skipped"), ([skipped], "0 passed, 1 skipped"))

        outputs = []
        for checks, _ in cases:
            box.fake(gh={"checks": checks})
            lines = section(box)
            outputs.append((lines[1], bullet(lines, "CI")))

        self.assertEqual(outputs, [("## Ready to merge: YES", [expected]) for _, expected in cases])

    def test_one_failed_remote_listing_cannot_hide_failing_ci(self):
        box = ready(self)
        commit = box.git("rev-parse", "HEAD")
        box.fake(gh={"checks": [{"name": "build", "bucket": "fail"}]})
        listings = fail_first_listing(box)

        first = section(box)
        calls = len(listings.read_text().splitlines())
        second = section(box)

        self.assertEqual((first[1], left_to_do(first), bullet(first, "CI"), calls), (
            "## Ready to merge: NO", [f"- PR head mismatch: local {commit}, recorded {commit}, remote none"],
            ["unknown: the PR does not show this commit"], 1))
        self.assertEqual((second[1], left_to_do(second)), ("## Ready to merge: NO", ["- CI failed: build"]))

    def test_only_passing_or_absent_ci_is_ready(self):
        box = ready(self)
        run = box.record()
        states = (None, "fail", "pending", "unknown", "pass", "none")

        headings = [report.section_lines(run, [], state and gates.ci_outcome(state))[1] for state in states]

        self.assertEqual(headings, ["## Ready to merge: NO"] * 4 + ["## Ready to merge: YES"] * 2)

    def test_failed_mandatory_check_is_named_and_not_ready(self):
        box = Sandbox(self)
        box.start(local=True, checks=["true", "false"])
        box.commit({"app.py": "value = 2\n"})
        box.ok("adopt")
        box.refused("verify")

        output = section(box)

        self.assertEqual((output[1], bullet(output, "Checks"), "- failed: checks" in left_to_do(output)),
                         ("## Ready to merge: NO", ["`false` failed"], True))

    def test_removed_scenario_stays_visible_with_kiwi_status(self):
        box = reviewed(self, local=True, scope=PAIR)
        box.certify(verdict="FAILED", **report_of(("H1", "passed", True), ("F1", "failed", True)))
        box.scope(acceptance=CRITERIA, scenarios=[HAPPY])
        removed = 'F1 quantity is 0 -> 400 "quantity must be > 0" (Kiwi: failed)'

        output = section(box)
        plain = box.ok("report").splitlines()

        start = next(number for number, line in enumerate(output) if "scenarios verified" in line)
        self.assertEqual(output[start + 1:start + 5], [
            "", f"- **Removed from the plan after approval:** {removed}", "", TABLE[0]])
        self.assertIn(f"- removed from the plan after approval: {removed}", plain)

    def test_removed_scenario_does_not_change_the_answer(self):
        box = reviewed(self, scope=PAIR)
        box.scope(acceptance=CRITERIA, scenarios=[{**HAPPY, "criteria": ["AC1", "AC2"]}])
        box.ok("approve", "--publish", "push")
        box.ok("dispatch", "--role", "implement")
        box.ok("verify")
        box.ok("dispatch", "--role", "review")
        box.certify()
        box.publish()

        output = section(box)

        self.assertEqual((output[1], [line for line in output if "Removed" in line]), ("## Ready to merge: YES", [
            '- **Removed from the plan after approval:** F1 quantity is 0 -> 400 "quantity must be > 0"']))
        self.assertEqual(box.record()["planned"], [
            {"id": "H1", "kind": "happy", "when": "quantity is 2", "expect": "returns the total for 2",
             "status": "passed"},
            {"id": "F1", "kind": "failure", "when": "quantity is 0", "expect": '400 "quantity must be > 0"'}])

    def test_record_without_planned_scenarios_still_reports(self):
        box = ready(self)
        record = box.record()
        record.pop("planned", None)
        box.record_path().write_text(json.dumps(record))

        output = section(box)

        self.assertEqual((output[1], [line for line in output if "Removed" in line]), ("## Ready to merge: YES", []))

    def test_review_recorded_without_uncovered_names_nothing(self):
        box = ready(self)
        record = box.record()
        del record["evidence"]["review"]["uncovered"]
        box.record_path().write_text(json.dumps(record))

        output = section(box)

        self.assertEqual((output[1], bullet(output, "Not covered")), ("## Ready to merge: YES", []))

    def test_documentation_line_needs_a_documentation_only_change(self):
        box = documented(self, scenarios=[])
        box.commit({"app.py": "value = 2\n"})

        output = section(box)

        self.assertEqual((output[1], bullet(output, "Review and Kiwi")), ("## Ready to merge: NO", []))

    def test_left_to_do_is_never_cut(self):
        rows = [({"id": f"H{number}"}, report.PENDING, "") for number in range(1, 80)]
        failure = "CI failed: " + "@a|" * 100

        lines = report.left_to_do([failure], rows)

        self.assertEqual(lines, ["Left to do:", "", "- CI failed: " + "&#64;&#8203;a\\|" * 100,
                                 f"- scenarios not verified: {', '.join(item['id'] for item, _, _ in rows)}", ""])

    def test_local_run_uncovered_behaviour_assumptions_and_extra_scenarios(self):
        box = reviewed(self, local=True, scope={"assumptions": ["prices are in cents", "one currency"]})
        box.fake(codex={"uncovered": ["concurrent orders", "a | b"]})
        box.ok("dispatch", "--role", "review")
        box.certify(**report_of(("H1", "passed", True), ("X1", "passed", False), ("X2", "failed", False)))

        output = section(box)

        self.assertEqual([line for line in output if line.startswith("- ")], [
            "- **Not covered:** concurrent orders; a \\| b", "- **No scenario listed for:** edge, failure",
            "- Kiwi also ran 2 more scenario(s), 1 passed", "- **Checks:** `true` passed",
            "- **CI:** local run, not published", "- **Assumed without you:** prices are in cents; one currency"])

    def test_run_without_a_worktree_is_not_ready(self):
        box = opened(self)
        box.ok("profile", "--change", "app.py:200")

        output = section(box)

        self.assertEqual((output[1], rows(output)[0].split(" | ")[4], output[-2].startswith("- **")),
                         ("## Ready to merge: NO", "Kiwi has not run on this commit |", True))
        self.assertIn("- missing: isolated worktree", left_to_do(output))

    def test_old_record_has_no_table(self):
        box = ready(self)
        record = box.record()
        del record["scope"]["scenarios"]
        box.record_path().write_text(json.dumps(record))

        output = section(box)

        self.assertEqual((output[1], rows(output), output[3].startswith("No scenarios listed.")),
                         ("## Ready to merge: YES", [], True))

    def test_plain_report_counts_verified_scenarios(self):
        box = reviewed(self, local=True, scope=PAIR)
        before = box.ok("report")

        box.certify()

        self.assertIn("Scenarios: 0/2 verified", before.splitlines())
        self.assertIn("Scenarios: 2/2 verified", box.ok("report").splitlines())


PARTS = [{"id": "docs", "title": "Explain", "requirements": "Explain the limit.", "acceptance": ["AC2"],
          "files": ["README.md"], "cosmetic": True},
         {"id": "code", "title": "Reject", "requirements": "Reject zero.", "acceptance": ["AC3", "AC1"],
          "files": ["app.py"]}]
SHARED = {"kind": "edge", "when": "quantity is huge", "expect": "no overflow", "criteria": ["AC1", "AC2", "AC3"]}
THREE = ["value is 2", "limit is documented", "quantity 0 is rejected"]


def redispatch(box, verdict="FAILED", **report):
    """Finish a newer Kiwi run on this head without recording its verdict."""
    box.fake(claude={"qa": {"verdict": verdict, **report}})
    box.ok("dispatch", "--role", "qa")


class UnrecordedKiwiTest(unittest.TestCase):
    def test_newer_kiwi_run_makes_the_recorded_verdict_stale(self):
        box = ready(self, scope=PAIR)

        redispatch(box, **report_of(("H1", "failed", True), ("F1", "failed", True)))
        output = section(box)
        refused = box.refused("gate")

        self.assertEqual((output[1], [row.split(" | ")[3:] for row in rows(output)], refused), (
            "## Ready to merge: NO",
            [["⏳ not verified yet", "the latest Kiwi run is not recorded |"]] * 2, "stale: qa\n"))
        self.assertEqual(box.status()["next"], "qa")

    def test_recording_the_newer_run_replaces_the_verdict(self):
        box = ready(self, scope=PAIR)
        redispatch(box, **report_of(("H1", "passed", True), ("F1", "failed", True)))

        box.run("qa")
        output = section(box)

        self.assertEqual([row.split(" | ")[3] for row in rows(output)], ["⏳ not verified yet", "❌ failed"])


def bumped(box, commit):
    """Commit a gitlink at vendor without checking a submodule out."""
    (box.worktree / "vendor").mkdir(exist_ok=True)
    box.git("update-index", "--add", "--cacheinfo", f"160000,{commit},vendor")
    box.git("commit", "-qm", "bump")


def vendored(case):
    """Return a sandbox whose base has a submodule that git is told to ignore."""
    box = Sandbox(case, files={".gitmodules": '[submodule "vendor"]\n\tpath = vendor\n\turl = ../vendor\n'
                                               "\tignore = all\n"})
    box.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},vendor", cwd=box.repo)
    box.git("commit", "-qm", "vendor", cwd=box.repo)
    box.git("push", "-q", "origin", "HEAD:main", cwd=box.repo)
    box.git("fetch", "-q", "origin", cwd=box.repo)
    return box


def first_line(box, *args):
    return box.ok("profile", "--cosmetic", *args).splitlines()[0]


def risen(path):
    return f"profile: standard (recommended standard; signals: code:{path})"


class CodeByModeTest(unittest.TestCase):
    def test_an_ignored_submodule_on_another_commit_makes_the_worktree_dirty(self):
        box = vendored(self)
        clone = box.repo / "vendor"
        clone.mkdir(exist_ok=True)
        before = gates.dirty(box.repo)

        box.git("init", "-q", cwd=clone)
        box.commit({"lib.py": "value = 1\n"}, cwd=clone)

        self.assertEqual((before, gates.dirty(box.repo)), ([], ["vendor"]))

    def test_executables_and_links_are_code_whatever_their_name(self):
        box = Sandbox(self, files={"README.md": "Old.\n", "guide.md": "Guide.\n", "tool.md": "Tool.\n"})
        os.chmod(box.repo / "tool.md", 0o755)
        os.symlink("app.py", box.repo / "link.md")
        box.commit({}, cwd=box.repo)
        box.git("push", "-q", "origin", "HEAD:main", cwd=box.repo)
        box.git("fetch", "-q", "origin", cwd=box.repo)
        box.start("--change", "README.md:1", "--cosmetic")
        base = box.git("rev-parse", "HEAD")
        work = box.worktree
        cases = (("README.md", lambda: os.chmod(work / "README.md", 0o755), True),
                 ("tool.md", lambda: os.chmod(work / "tool.md", 0o644), True),
                 ("link.md", lambda: (work / "link.md").unlink(), True),
                 ("new.md", lambda: os.symlink("app.py", work / "new.md"), True),
                 ("guide.md", lambda: ((work / "guide.md").unlink(), os.symlink("app.py", work / "guide.md")), True),
                 ("run.md", lambda: (work / "run.md").touch(mode=0o755), True),
                 ("untracked.md", lambda: os.symlink("app.py", work / "untracked.md"), False),
                 ("loose.md", lambda: (work / "loose.md").touch(mode=0o755), False))

        outputs = []
        for _, change, committed in cases:
            change()
            if committed:
                box.commit({})
            outputs.append(first_line(box))
            box.git("reset", "-q", "--hard", base)
            box.git("clean", "-qfd")

        self.assertEqual(outputs, [risen(path) for path, _, _ in cases])

    def test_mode_change_ends_a_documentation_only_run(self):
        box = documented(self, scenarios=[])
        os.chmod(box.worktree / "README.md", 0o755)
        box.commit({})
        box.publish()

        output = section(box)

        self.assertEqual((output[1], bullet(output, "Review and Kiwi")), ("## Ready to merge: NO", []))
        self.assertIn("- profile must rise to standard: code README.md", left_to_do(output))

    def test_ignored_submodule_bump_is_still_a_code_change(self):
        box = vendored(self)
        box.start("--change", "README.md:1", "--cosmetic")
        box.commit({"README.md": "New.\n"})
        bumped(box, "2" * 40)

        output = first_line(box)

        self.assertEqual(output, risen("vendor"))

    def test_ignored_submodule_bump_on_the_base_is_drift(self):
        box = vendored(self)
        box.start()
        bumped(box, "2" * 40)
        box.git("update-index", "--cacheinfo", f"160000,{'3' * 40},vendor", cwd=box.repo)
        box.git("commit", "-qm", "bump", cwd=box.repo)
        box.git("push", "-q", "origin", "HEAD:main", cwd=box.repo)

        drift = box.status()["drift"]

        self.assertEqual(drift, {"moved": True, "overlap": ["vendor"]})

    def test_reviewer_diff_shows_an_ignored_submodule_bump(self):
        box = vendored(self)
        box.start()
        bumped(box, "2" * 40)
        box.ok("adopt")
        box.ok("verify")

        box.ok("dispatch", "--role", "review")

        patch = next((box.record_path().parent / "inputs").glob("*-diff.patch")).read_text()
        self.assertIn(f"+Subproject commit {'2' * 40}", patch.splitlines())


class LoweredFastTest(unittest.TestCase):
    def test_fast_override_returns_to_planning_when_code_changes(self):
        box = Sandbox(self)
        box.start("--change", "README.md:200", "--override", "fast", "--reason", "long guide", local=True)
        box.fake(claude={"write": {"app.py": "value = 2\n"}})
        box.ok("dispatch", "--role", "implement")
        box.commit({})
        box.ok("verify")

        output = box.refused("gate")

        self.assertIn("profile must rise to standard: code app.py", output.splitlines())


class DuplicateScenarioTest(unittest.TestCase):
    def test_scope_refuses_scenarios_that_read_the_same(self):
        box = Sandbox(self)
        box.ok("init")
        (box.repo / "PLAN.md").write_text("## Happy path\n\n1. **quantity is 2** → returns the total for 2\n")
        spaced = {**HAPPY, "when": "quantity  is 2 "}
        cases = (({"scenarios": [HAPPY, HAPPY]}, "H1 and H2"), ({"scenarios": [HAPPY, spaced]}, "H1 and H2"),
                 ({"scenarios": [FAILURE, HAPPY], "blueprint": "PLAN.md", "acceptance": CRITERIA}, "H1 and H2"))

        results = [box.scope(**scope) for scope, _ in cases]

        self.assertEqual([(result.returncode, result.stderr) for result in results], [
            (1, f"refused: scenarios {pair} read the same; make the name or expected result different\n")
            for _, pair in cases])
        self.assertEqual(box.record()["scope"], {})


NOTED = [{"id": "Q1", "blocking": False, "summary": "slow | for\n@ops " + "y" * 200},
         {"id": "Q2", "blocking": False, "summary": "no retry"}, {"id": "Q3", "blocking": True, "summary": "gates it"}]


class NotedFindingTest(unittest.TestCase):
    def test_kiwi_notes_are_shown_without_changing_the_answer(self):
        box = reviewed(self, scope=PAIR)
        box.certify(findings=NOTED)
        box.publish()

        output = section(box)
        plain = box.ok("report").splitlines()

        self.assertEqual((output[1], bullet(output, "Kiwi also noted")), (
            "## Ready to merge: YES", ["slow \\| for &#64;&#8203;ops " + "y" * 200, "no retry"]))
        self.assertEqual([line for line in plain if "noted" in line], [
            "- Kiwi also noted: slow | for @ops " + "y" * 200, "- Kiwi also noted: no retry"])

    def test_kiwi_notes_of_another_commit_or_old_evidence_are_not_shown(self):
        box = reviewed(self, local=True)
        box.certify(findings=NOTED)
        record = box.record()
        old = json.loads(json.dumps(record))
        del old["evidence"]["qa"]["noted"]
        box.record_path().write_text(json.dumps(old))
        legacy = section(box)
        box.record_path().write_text(json.dumps(record))
        box.commit({"app.py": "value = 3\n"})

        outputs = (legacy, section(box), box.ok("report").splitlines())

        self.assertEqual([[line for line in lines if "noted" in line] for lines in outputs], [[], [], []])
        self.assertEqual(legacy[1], "## Ready to merge: YES")


class SurvivingRuleTest(unittest.TestCase):
    def test_ready_needs_both_passing_gates_and_proven_scenarios(self):
        box = ready(self, scope=PAIR)
        run = box.record()
        green = gates.ci_outcome("pass")
        unproven = json.loads(json.dumps(run))
        unproven["evidence"]["qa"]["scenarios"].pop()

        headings = [report.section_lines(run, [], green)[1], report.section_lines(run, ["open"], green)[1],
                    report.section_lines(unproven, [], green)[1]]

        self.assertEqual(headings, ["## Ready to merge: YES", "## Ready to merge: NO", "## Ready to merge: NO"])

    def test_removed_scenario_text_cannot_reach_the_pr_unescaped(self):
        hostile = {**FAILURE, "when": f"@team | {END}", "expect": "[x](y)"}
        box = opened(self, acceptance=CRITERIA, scenarios=[HAPPY, hostile])
        box.ok("profile", "--change", "app.py:200")
        box.ok("approve")
        box.scope(acceptance=CRITERIA, scenarios=[HAPPY])

        output = section(box)

        self.assertEqual([line for line in output if "Removed" in line], [
            "- **Removed from the plan after approval:** F1 &#64;&#8203;team \\| &lt;!-- "
            "phoenixtw-verification:end --> -> \\[x](y)"])

    def test_kiwi_status_survives_a_new_approval(self):
        box = reviewed(self, local=True, scope=PAIR)
        box.certify(verdict="FAILED", **report_of(("H1", "passed", True), ("F1", "failed", True)))

        box.scope(acceptance=CRITERIA, scenarios=[HAPPY, FAILURE], requirements="Change it.")
        box.ok("approve")

        self.assertEqual([item.get("status") for item in box.record()["planned"]], ["passed", "failed"])

    def test_untrusted_reports_leave_no_scenario_status(self):
        box = reviewed(self, local=True, scope=PAIR)
        reports = ({"invalid": True}, report_of(("H1", "passed", True)))

        statuses = []
        for fields in reports:
            box.certify(**fields)
            statuses.append((box.record()["evidence"]["qa"]["verdict"],
                             [item.get("status") for item in box.record()["planned"]]))

        self.assertEqual(statuses, [("INVALID", [None, None]), ("REJECTED", [None, None])])

    def test_pr_table_keeps_the_whole_scenario_and_expectation(self):
        long = {**HAPPY, "when": "w" * 300, "expect": "e" * 300}
        box = reviewed(self, local=True, scope={"scenarios": [long]})
        box.certify(scenarios=[{"id": "H1", "required": True, "status": "passed", "observed": "o" * 300}])

        output = section(box)

        self.assertEqual(rows(output), [
            f"| H1 | {'w' * 300} | {'e' * 300} | ✅ verified | Kiwi: {'o' * 159}… |"])

    def test_only_a_fast_run_is_documentation_only(self):
        box = Sandbox(self)
        box.start(local=True)
        box.commit({"README.md": "New.\n"})
        box.ok("adopt")
        box.ok("verify")

        output = section(box)

        self.assertEqual(([row.split(" | ")[3] for row in rows(output)], bullet(output, "Review and Kiwi")),
                         (["⏳ not verified yet"], []))

    def test_timed_out_check_is_named_whatever_its_exit_code(self):
        box = reviewed(self, local=True, scope={"checks": ["true", "echo ok"]})
        record = box.record()
        record["evidence"]["checks"]["passed"] = False
        record["evidence"]["checks"]["commands"][0]["timed_out"] = True
        box.record_path().write_text(json.dumps(record))

        output = section(box)

        self.assertEqual(bullet(output, "Checks"), ["`true` failed"])

    def test_plain_report_says_incomplete_while_a_gate_fails(self):
        box = reviewed(self, local=True)

        output = box.ok("report").splitlines()

        self.assertEqual(output[1], "Result: incomplete, not verified")

    def test_scope_without_listed_scenarios_keeps_its_old_hash(self):
        box = opened(self, scenarios=[])
        hashed = ["Change the value.", [{"id": "AC1", "text": "value is 2"}], ["no new deps"], ["true"], ""]

        digest = box.record()["scope"]["sha256"]

        self.assertEqual(digest, hashlib.sha256(json.dumps(hashed, sort_keys=True).encode()).hexdigest())

    def test_report_fetches_the_base(self):
        box = reviewed(self)
        box.move_base({"app.py": "value = 9\n"})

        output = box.ok("report").splitlines()

        self.assertIn("- outstanding: base moved on task files: app.py; merge it and refresh the base", output)


def split_run(case, **scope):
    """Return an auto run profiled for a documentation part and a code part."""
    box = Sandbox(case)
    box.ok("init", "--auto")
    scope = {"acceptance": THREE, "scenarios": [HAPPY, SHARED], **scope}
    case.assertEqual(box.scope(**scope).returncode, 0)
    box.ok("profile", "--change", "README.md:2", "--change", "app.py:10")
    path = box.stage / "split.json"
    path.write_text(json.dumps({"parts": PARTS}))
    return box, str(path)


def publish_part(box, task, files):
    """Implement, verify, push and record a PR for one documentation part."""
    box.ok("approve", "--publish", "push", "--publish", "pr", task=task)
    worktree = box.isolate(task)
    box.fake(claude={"write": files})
    box.ok("dispatch", "--role", "implement", task=task)
    head = box.commit({}, cwd=worktree)
    box.ok("verify", task=task)
    box.git("push", "-q", "origin", f"feat/{task}", cwd=worktree)
    box.ok("pr", "--number", "8", "--url", "https://example.invalid/pull/8", "--head", head, task=task)


class SplitScenarioTest(unittest.TestCase):
    def test_scenario_removed_before_the_split_stays_in_every_report(self):
        extra = {"kind": "failure", "when": "quantity is 0", "expect": "400", "criteria": ["AC3"]}
        box, path = split_run(self, scenarios=[HAPPY, SHARED, extra])
        box.ok("approve")
        record = box.record()
        record["planned"][-1]["status"] = "failed"
        box.record_path().write_text(json.dumps(record))
        box.scope(acceptance=THREE, scenarios=[HAPPY, SHARED])

        box.ok("split", "--file", path)

        kept = {"id": "F1", "kind": "failure", "when": "quantity is 0", "expect": "400", "status": "failed"}
        self.assertEqual([box.record(task)["planned"] for task in ("T1-docs", "T1-code")], [[kept], [kept]])
        removed = "F1 quantity is 0 -> 400 (Kiwi: failed)"
        self.assertEqual(box.ok("report").splitlines()[1:4], [
            "Result: incomplete, not verified", "Profile: split",
            f"- removed from the plan after approval: {removed}"])
        box.ok("approve", task="T1-code")
        self.assertIn(f"- **Removed from the plan after approval:** {removed}", section(box, task="T1-code"))

    def test_each_part_gets_the_scenarios_of_its_criteria(self):
        box, path = split_run(self)

        box.ok("split", "--file", path)

        docs, code = box.record("T1-docs"), box.record("T1-code")
        self.assertEqual(docs["scope"]["scenarios"], [
            stored("E1", "edge", "quantity is huge", "no overflow", ["AC1"])])
        self.assertEqual(code["scope"]["scenarios"], [
            stored("H1", "happy", "quantity is 2", "returns the total for 2", ["AC2"]),
            stored("E1", "edge", "quantity is huge", "no overflow", ["AC2", "AC1"])])
        self.assertEqual(code["part"]["scenarios"], [
            {"kind": "happy", "when": "quantity is 2", "expect": "returns the total for 2"},
            {"kind": "edge", "when": "quantity is huge", "expect": "no overflow"}])

    def test_part_scope_may_not_drop_an_assigned_scenario(self):
        box, path = split_run(self)
        box.ok("split", "--file", path)
        assigned = json.loads((box.record_path("T1-code").parent / "scope.json").read_text())

        dropped = box.scope(task="T1-code", **{**assigned, "scenarios": assigned["scenarios"][:1]})
        added = box.scope(task="T1-code", **{**assigned, "scenarios": [*assigned["scenarios"], {
            "kind": "failure", "when": "quantity is 0", "expect": "400", "criteria": ["AC1"]}]})

        self.assertEqual((dropped.returncode, dropped.stderr, added.returncode),
                         (1, "refused: T1-code must keep its assigned scenario: quantity is huge\n", 0))

    def test_parent_with_blueprint_scenarios_cannot_be_split(self):
        box, path = split_run(self)
        (box.repo / "PLAN.md").write_text(BLUEPRINT)
        box.scope(acceptance=THREE, scenarios=[], blueprint="PLAN.md")

        output = box.refused("split", "--file", path)

        self.assertEqual(output, "refused: the blueprint covers the whole task; split before writing it\n")

    def test_split_parent_has_no_pr_section(self):
        box, path = split_run(self)
        box.ok("split", "--file", path)

        output = box.refused("report", "--pr")

        self.assertEqual(output, "refused: each part has its own PR; use report --pr on T1-docs, T1-code\n")

    def test_parent_status_reads_no_ci_for_a_published_part(self):
        box, path = split_run(self)
        box.ok("split", "--file", path)
        publish_part(box, "T1-docs", {"README.md": "The limit.\n"})
        before = len(box.gh_calls())

        output = box.ok("status")

        self.assertIn("T1-docs: fast, next: passed", output.splitlines())
        self.assertEqual(len(box.gh_calls()), before)


if __name__ == "__main__":
    unittest.main()
