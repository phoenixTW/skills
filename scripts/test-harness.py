#!/usr/bin/env python3
"""Check task-to-PR dispatch, review, escalation and Kiwi records with fake model CLIs."""

import json
import subprocess
import unittest

from task_to_pr_sandbox import Sandbox


FINDING = {"severity": "P2", "axis": "Spec", "location": "app.py:1", "trigger": "value read", "consequence": "wrong",
           "fix": "set 3"}
IMPLEMENT = {"write": {"app.py": "value = 2\n"}}
DOCUMENT = {"write": {"README.md": "Spelled right.\n"}}


def models(box):
    return [call["argv"][call["argv"].index("--model") + 1] for call in box.calls()]


class Flow(unittest.TestCase):
    def build(self, *profile_args, implementation=IMPLEMENT, **scope):
        box = Sandbox(self)
        box.start(*profile_args, **scope)
        box.fake(claude=implementation)
        box.ok("dispatch", "--role", "implement")
        box.commit({})
        return box

    def critical(self):
        box = Sandbox(self)
        (box.repo / ".scratch").mkdir()
        (box.repo / ".scratch/BLUEPRINT.md").write_text("Accepted plan\n")
        box.start("--change", "app.py:1", "--flag", "money", blueprint=".scratch/BLUEPRINT.md")
        box.fake(claude=IMPLEMENT)
        box.ok("dispatch", "--role", "implement")
        box.commit({})
        box.ok("verify")
        box.ok("dispatch", "--role", "review")
        return box


class ProfileFlowTest(Flow):
    def test_fast_change_passes_with_checks_only(self):
        box = self.build("--change", "README.md:2", "--cosmetic", implementation=DOCUMENT)
        box.ok("verify")
        box.publish()

        output = box.ok("gate")

        self.assertIn("documentation only, checks passed, not Kiwi certified", output)
        self.assertEqual(models(box), ["claude-sonnet-5-6"])
        self.assertIn("--strict-mcp-config", box.calls()[0]["argv"])

    def test_standard_change_needs_a_review_of_the_same_head(self):
        box = self.build()
        box.ok("verify")
        box.ok("dispatch", "--role", "review")
        box.certify()
        box.publish()

        output = box.ok("gate")

        self.assertIn("gate passed: Kiwi CERTIFIED", output)
        self.assertEqual(models(box), ["claude-sonnet-5-6", "gpt-6.1-terra", "claude-opus-5-6"])
        self.assertIn("value is 2", box.calls()[1]["prompt"])

    def test_critical_change_needs_kiwi_on_the_exact_head(self):
        box = self.critical()
        box.fake(claude={"qa": {"verdict": "CERTIFIED"}})
        box.ok("dispatch", "--role", "qa")
        box.ok("qa")
        box.publish()

        output = box.ok("gate")
        box.git("commit", "--amend", "-qm", "reworded")
        amended = box.status()["stages"]

        self.assertIn("gate passed: Kiwi CERTIFIED", output)
        self.assertEqual(models(box), ["claude-opus-5-6", "gpt-6.1-terra", "claude-opus-5-6"])
        self.assertEqual((amended["checks"], amended["qa"]), ("done", "stale"))

    def test_critical_without_blueprint_stops_before_implementation(self):
        box = Sandbox(self)
        box.start("--change", "app.py:1", "--flag", "auth")

        output = box.refused("dispatch", "--role", "implement")

        self.assertIn("/blueprint", output)
        self.assertEqual(box.calls(), [])

    def test_usage_is_recorded_per_call(self):
        box = self.build()
        box.ok("verify")
        box.ok("dispatch", "--role", "review")

        tokens = [call["tokens"] for call in box.record()["calls"]]

        self.assertEqual(tokens, [{"input": 10, "output": 20, "cache_read": 30, "cache_write": 40},
                                  {"input": 40, "output": 5, "cache_read": 60, "cache_write": 0}])
        self.assertIn("claude-sonnet-5-6: 1 call(s)", box.ok("report"))


class ReviewTest(Flow):
    def setUp(self):
        self.box = self.build()
        self.box.ok("verify")

    def review(self, **behavior):
        self.box.fake(codex=behavior, claude=IMPLEMENT)
        return self.box.run("dispatch", "--role", "review")

    def test_unusable_review_output_records_no_evidence(self):
        cases = ({"raw": "looks good to me"}, {"head": "0" * 40}, {"verdict": "clean", "findings": [FINDING]},
                 {"verdict": "findings", "findings": []}, {"write": {"app.py": "value = 9\n"}}, {"exit": 1})

        outcomes = []
        for behavior in cases:
            outcomes.append((self.review(**behavior).returncode, self.box.record()["evidence"]["review"]))
            self.box.git("checkout", "-q", "--", "app.py")

        self.assertEqual(outcomes, [(1, {})] * len(cases))
        self.assertIn("missing: review", self.box.refused("gate"))

    def test_rejected_minor_finding_passes_without_another_round(self):
        self.review(verdict="findings", findings=[FINDING])
        blocked = self.box.refused("gate")
        self.box.ok("finding", "--finding", "F1", "--status", "rejected", "--evidence", "app.py:1 already returns 3")
        self.box.certify()
        self.box.publish()

        self.box.ok("gate")

        self.assertIn("open finding: F1", blocked)
        self.assertIn("app.py:1 already returns 3", self.box.ok("report"))

    def test_rejected_serious_finding_needs_a_second_reviewer(self):
        self.review(verdict="findings", findings=[{**FINDING, "severity": "P1"}])
        self.box.ok("finding", "--finding", "F1", "--status", "rejected", "--evidence", "guarded")
        self.box.publish()
        alone = self.box.refused("gate")

        self.box.fake(codex={"verdict": "clean"})
        self.box.ok("dispatch", "--role", "review", "--challenge", "F1")
        self.box.certify()
        self.box.ok("gate")

        self.assertIn("failed: review", alone)
        self.assertEqual(self.box.record()["findings"][0]["challenge"]["agreed"], True)

    def test_refuted_challenge_reopens_the_finding(self):
        self.review(verdict="findings", findings=[{**FINDING, "severity": "P0"}])
        self.box.ok("finding", "--finding", "F1", "--status", "rejected", "--evidence", "guarded")

        self.box.fake(codex={"verdict": "findings", "findings": [{**FINDING, "severity": "P0"}]})
        self.box.ok("dispatch", "--role", "review", "--challenge", "F1")

        finding = self.box.record()["findings"][0]
        self.assertEqual((finding["status"], finding["reopened"], len(self.box.record()["findings"])), ("open", 1, 1))

    def test_second_non_clean_round_blocks_the_next_fix(self):
        self.review(verdict="findings", findings=[FINDING])
        self.box.fake(claude={"write": {"app.py": "value = 3\n"}})
        self.box.ok("dispatch", "--role", "implement", "--fixes", "review")
        self.box.ok("finding", "--finding", "F1", "--status", "fixed", "--evidence", "changed app.py")
        self.box.commit({})
        self.review(verdict="findings", findings=[FINDING])

        output = self.box.refused("dispatch", "--role", "implement", "--fixes", "review")

        self.assertIn("review repair ladder spent", output)

    def test_later_rounds_move_fixes_to_the_top_tier_and_reuse_finding_ids(self):
        self.box.config.write_text(json.dumps({"retries": {"max_review_rounds": 10}}))

        for value in (3, 4, 5):
            self.review(verdict="findings", findings=[FINDING])
            self.box.fake(claude={"write": {"app.py": f"value = {value}\n"}})
            self.box.ok("dispatch", "--role", "implement", "--fixes", "review")
            self.box.ok("finding", "--finding", "F1", "--status", "fixed", "--evidence", "changed app.py")
            self.box.commit({})

        implementers = [model for model in models(self.box)[1:] if model.startswith("claude")]

        self.assertEqual(implementers, ["claude-sonnet-5-6", "claude-sonnet-5-6", "claude-opus-5-6"])
        self.assertEqual(len(self.box.record()["findings"]), 1)

    def test_fourth_reopening_blocks_the_run(self):
        self.box.config.write_text(json.dumps({"retries": {"max_review_rounds": 10}}))
        for _ in range(4):
            self.review(verdict="findings", findings=[FINDING])
            self.box.ok("finding", "--finding", "F1", "--status", "fixed", "--evidence", "claimed")
        self.review(verdict="findings", findings=[FINDING])

        result = self.review(verdict="clean")

        self.assertEqual(result.returncode, 1)
        self.assertIn("F1", "".join(self.box.record()["blockers"]))

    def test_missing_harness_fails_without_substitution(self):
        self.box.config.write_text(json.dumps({"harnesses": {"codex": {"read": ["phoenix-no-such-cli", "{model}"]}}}))
        before = len(self.box.calls())

        output = self.box.refused("dispatch", "--role", "review")

        call = self.box.record()["calls"][-1]
        self.assertIn("codex", output)
        self.assertIn("gpt-6.1-terra", output)
        self.assertEqual((call["status"], len(self.box.calls())), ("unavailable", before))

    def test_timeout_kills_the_worker_and_only_that_stage_reruns(self):
        self.box.config.write_text(json.dumps({"timeouts": {"dispatch_seconds": 1}}))

        result = self.review(sleep=30)
        self.box.config.write_text("{}")
        status = self.box.status()

        self.assertEqual((result.returncode, self.box.record()["calls"][-1]["status"]), (1, "timeout"))
        self.assertEqual((status["stages"]["checks"], status["next"]), ("done", "review"))


    def test_findings_at_one_location_stay_separate_and_keep_their_severity(self):
        self.review(verdict="findings", findings=[{**FINDING, "severity": "P0"}, {**FINDING, "severity": "P3"}])
        self.review(verdict="findings", findings=[{**FINDING, "severity": "P3"}])

        severities = [finding["severity"] for finding in self.box.record()["findings"]]

        self.assertEqual(severities, ["P0", "P3"])

    def test_later_clean_review_does_not_settle_an_unchallenged_serious_rejection(self):
        self.review(verdict="findings", findings=[{**FINDING, "severity": "P0"}])
        self.box.ok("finding", "--finding", "F1", "--status", "rejected", "--evidence", "guarded")
        self.review(verdict="clean")
        self.box.publish()

        output = self.box.refused("gate")

        self.assertIn("F1 needs a challenge review", output)

    def test_review_by_the_routine_reviewer_does_not_count_once_critical(self):
        self.review(verdict="clean")

        self.box.ok("profile", "--flag", "auth")

        self.assertEqual(self.box.status()["stages"]["review"], "stale")


class GuardTest(Flow):
    def test_adopted_commits_stay_at_least_standard_after_a_dispatch(self):
        box = Sandbox(self)
        box.start("--change", "README.md:1", "--cosmetic")
        box.commit({"README.md": "text\n"})
        box.ok("adopt")
        box.fake(claude=DOCUMENT)
        box.ok("dispatch", "--role", "implement")

        output = box.refused("profile", "--override", "fast", "--reason", "user asked")

        self.assertIn("adopted", output)

    def test_critical_work_never_goes_to_the_mechanical_route(self):
        box = Sandbox(self)
        (box.repo / "PLAN.md").write_text("Accepted plan\n")
        box.start("--change", "app.py:1", "--flag", "auth", blueprint="PLAN.md")

        output = box.refused("dispatch", "--role", "mechanical")

        self.assertIn("critical", output)
        self.assertEqual(box.calls(), [])

    def test_qa_worker_that_edits_source_records_nothing_usable(self):
        box = self.critical()
        box.fake(claude={"qa": {"verdict": "CERTIFIED"}, "write": {"app.py": "value = 9\n"}})

        output = box.refused("dispatch", "--role", "qa")
        box.git("checkout", "-q", "--", "app.py")

        self.assertIn("changed during qa", output)
        self.assertIn("dispatch --role qa", box.refused("qa"))

    def test_finished_uncommitted_implementation_is_not_dispatched_again_on_resume(self):
        box = Sandbox(self)
        box.start()
        box.fake(claude=IMPLEMENT)
        box.ok("dispatch", "--role", "implement")

        status = box.status()

        self.assertEqual((status["stages"]["implement"], status["next"]), ("uncommitted", "implement"))

    def test_any_repair_of_failing_checks_counts_on_the_ladder(self):
        box = self.build(checks=["false"])
        box.refused("verify")

        for arguments in ((), ("--fixes", "feedback"), (), ("--fixes", "review")):
            box.ok("dispatch", "--role", "implement", *arguments)
        box.scope(checks=["false"], acceptance=["value is 3"])
        box.ok("approve")
        output = box.refused("dispatch", "--role", "implement")

        self.assertIn("checks repair ladder spent", output)


class PlanReviewTest(unittest.TestCase):
    def build(self, *flags, profile=("--change", "app.py:4", "--flag", "money")):
        box = Sandbox(self)
        (box.repo / "PLAN.md").write_text("Intended plan\n")
        box.ok("init", *(flags or ("--auto",)))
        box.scope(blueprint="PLAN.md")
        box.ok("profile", *profile)
        return box

    def test_auto_critical_run_is_approved_only_after_a_passing_plan_review(self):
        box = self.build()

        early = box.refused("approve")
        reviewed = box.ok("review-plan")
        box.ok("approve")

        call, recorded = box.calls()[0], box.record()["calls"][0]
        head = box.record()["repo"]["base_sha"]
        self.assertIn("critical auto runs need a passing plan review; run review-plan", early)
        self.assertEqual(reviewed, "plan review: passed\n")
        self.assertEqual((models(box), recorded["effort"], call["argv"][call["argv"].index("--sandbox") + 1]),
                         (["gpt-6.1-terra"], "high", "read-only"))
        self.assertEqual((recorded["role"], recorded["access"], recorded["head"], recorded["artifact_dir"]),
                         ("plan_review", "read", head, ""))
        self.assertEqual(box.record()["evidence"]["plan"],
                         {"scope_sha256": box.record()["scope"]["sha256"], "passed": True, "findings": [],
                          "model": "gpt-6.1-terra", "round": 1})
        for text in (f"Head: {head}", "Blueprint under review", "No code for this plan exists yet"):
            self.assertIn(text, call["prompt"])
        self.assertIn("plan_review gpt-6.1-terra: 1 call(s)", box.ok("report"))

    def test_missing_blueprint_advice_differs_only_for_auto_runs(self):
        outputs = []
        for flags in (("--auto",), ()):
            box = Sandbox(self)
            box.ok("init", *flags)
            box.scope()

            outputs.append(box.ok("profile", "--change", "app.py:4", "--flag", "money").splitlines()[-1])

        self.assertEqual(outputs, [
            "critical needs a blueprint: write one, name it in the scope file, then run scope and review-plan",
            "critical needs an accepted blueprint: stop and ask the user to run /blueprint",
        ])

    def test_minor_findings_are_printed_and_pass(self):
        box = self.build()
        box.fake(codex={"verdict": "findings", "findings": [FINDING, {**FINDING, "severity": "P3"}]})

        output = box.ok("review-plan")

        self.assertEqual(output.splitlines(), [
            "[P2] Spec app.py:1: value read -> wrong. Fix: set 3",
            "[P3] Spec app.py:1: value read -> wrong. Fix: set 3",
            "plan review: passed",
        ])
        self.assertEqual(box.record()["findings"], [])

    def test_edited_blueprint_needs_another_plan_review(self):
        box = self.build()
        box.ok("review-plan")
        (box.repo / "PLAN.md").write_text("Another plan\n")
        box.scope(blueprint="PLAN.md")

        output = box.refused("approve")

        self.assertIn("run review-plan", output)

    def test_late_rise_to_critical_waits_for_a_plan_review(self):
        box = self.build(profile=("--change", "app.py:200"))
        box.ok("approve")
        box.isolate()
        box.commit({"app.py": "value = 2\n"})
        box.ok("profile", "--flag", "money")

        waiting = (box.status()["stages"]["plan"], box.refused("dispatch", "--role", "implement"),
                   box.refused("gate"))
        box.ok("review-plan")

        self.assertEqual(waiting[0], "pending")
        self.assertIn("run review-plan", waiting[1])
        self.assertIn("missing: plan review", waiting[2])
        self.assertEqual(box.status()["stages"]["plan"], "done")
        self.assertIn(f"Head: {box.git('rev-parse', 'HEAD')}", box.calls()[0]["prompt"])

    def test_second_failed_plan_review_blocks_until_unblocked(self):
        box = self.build()
        box.fake(codex={"verdict": "findings", "findings": [{**FINDING, "severity": "P1"}]})

        first = box.refused("review-plan")
        unblocked = box.record()["blockers"]
        box.refused("review-plan")
        blocked = (box.record()["blockers"], box.refused("approve"), box.refused("review-plan"), len(box.calls()))
        box.ok("unblock", "--reason", "user allows two more")
        reset = box.record()["failures"]["plan"]
        box.refused("review-plan")

        self.assertTrue(first.endswith("plan review: failed\n"), first)
        self.assertEqual((unblocked, blocked[0], blocked[3]), ([], ["plan review failed 2 rounds"], 2))
        self.assertIn("run review-plan", blocked[1])
        self.assertIn("run is blocked", blocked[2])
        self.assertEqual((reset, box.record()["failures"]["plan"], box.record()["blockers"]), (0, 1, []))

    def test_passing_plan_review_resets_the_failed_count(self):
        box = self.build()
        box.fake(codex={"verdict": "findings", "findings": [{**FINDING, "severity": "P0"}]})
        box.refused("review-plan")

        box.fake()
        box.ok("review-plan")

        self.assertEqual((box.record()["failures"]["plan"], box.record()["evidence"]["plan"]["round"]), (0, 2))

    def test_unusable_reviewer_records_only_the_call(self):
        missing = {"harnesses": {"codex": {"read": ["phoenix-no-such-cli", "{model}"]}}}
        cases = (({"raw": "looks good"}, {}, "failed"), ({"head": "0" * 40}, {}, "failed"),
                 ({"sleep": 30}, {"timeouts": {"dispatch_seconds": 1}}, "timeout"), ({}, missing, "unavailable"))

        outcomes = []
        for behavior, config, _ in cases:
            box = self.build()
            box.fake(codex=behavior)
            box.config.write_text(json.dumps(config))

            box.refused("review-plan")

            record = box.record()
            outcomes.append(("plan" in record["evidence"], record["failures"].get("plan", 0),
                             [call["status"] for call in record["calls"]]))

        self.assertEqual(outcomes, [(False, 0, [status]) for _, _, status in cases])

    def test_plan_review_needs_a_current_scope_with_a_blueprint(self):
        box = self.build()
        (box.repo / "PLAN.md").write_text("Edited plan\n")
        stale = box.refused("review-plan")
        box.scope()

        bare = box.refused("review-plan")

        self.assertIn("record the current scope first", stale)
        self.assertIn("needs a blueprint", bare)
        self.assertEqual(box.calls(), [])


class RepairTest(Flow):
    def test_repeated_failures_escalate_then_block_until_unblocked(self):
        box = self.build(checks=["false"])
        box.refused("verify")

        for value in range(3, 7):
            box.fake(claude={"write": {"app.py": f"value = {value}\n"}})
            box.ok("dispatch", "--role", "implement", "--fixes", "checks")
        output = box.refused("dispatch", "--role", "implement", "--fixes", "checks")
        blockers = box.record()["blockers"]
        box.ok("unblock", "--reason", "user allows another try")
        box.ok("dispatch", "--role", "implement", "--fixes", "checks")

        self.assertEqual(models(box)[1:], ["claude-sonnet-5-6"] * 2 + ["claude-opus-5-6"] * 2 + ["claude-sonnet-5-6"])
        self.assertIn("checks", output)
        self.assertEqual(len(blockers), 1)

    def test_failed_implementation_records_no_evidence(self):
        box = Sandbox(self)
        box.start()
        box.fake(claude={"exit": 1})

        box.refused("dispatch", "--role", "implement")

        self.assertEqual(box.record()["evidence"]["implement"], {})


class ParallelTest(Flow):
    def test_verify_and_review_overlap_and_both_are_recorded(self):
        box = self.build(checks=["sleep 2"])
        box.fake(codex={"sleep": 2})

        processes = [subprocess.Popen(box.command(*arguments), env=box.env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True)
                     for arguments in (("verify",), ("dispatch", "--role", "review"))]
        results = [(process.communicate(timeout=60), process.returncode) for process in processes]

        record = box.record()
        self.assertEqual([code for _, code in results], [0, 0], results)
        self.assertTrue(record["evidence"]["checks"]["passed"])
        self.assertEqual(record["evidence"]["review"]["verdict"], "clean")


class QATest(Flow):
    def certify(self, box, **report):
        box.fake(claude={"qa": report})
        box.ok("dispatch", "--role", "qa")
        return box.run("qa")

    def test_only_a_bound_certified_report_passes(self):
        box = self.critical()
        cases = ({"verdict": "FAILED", "findings": [{"id": "Q1", "blocking": True, "summary": "boundary off"}]},
                 {"verdict": "BLOCKED"}, {"verdict": "CERTIFIED", "invalid": True},
                 {"verdict": "CERTIFIED", "repositories": [{"candidate_revision": "0" * 40}]},
                 {"verdict": "CERTIFIED", "blueprint": {"path": "x", "sha256": "0" * 64}})

        outcomes = []
        for report in cases:
            outcomes.append((self.certify(box, **report).returncode,
                             box.record()["evidence"]["qa"]["verdict"] == "CERTIFIED"))
        found = [finding["detail"] for finding in box.record()["findings"]]
        bound = self.certify(box, verdict="CERTIFIED").returncode

        self.assertEqual(outcomes, [(1, False)] * len(cases))
        self.assertEqual((found, bound), (["boundary off"], 0))
        self.assertEqual([finding["status"] for finding in box.record()["findings"]], ["fixed"])

    def test_certification_dies_with_the_criteria(self):
        box = self.critical()
        self.certify(box, verdict="CERTIFIED")

        box.scope(blueprint=".scratch/BLUEPRINT.md", acceptance=["value is 3"])
        box.ok("approve", "--publish", "push")

        self.assertEqual(box.status()["stages"]["qa"], "stale")
        self.assertIn("dispatch --role qa", box.refused("qa"))

    def test_kiwi_waits_for_checks_and_review(self):
        box = self.build()

        output = box.refused("dispatch", "--role", "qa")

        self.assertIn("verify", output)


if __name__ == "__main__":
    unittest.main()
