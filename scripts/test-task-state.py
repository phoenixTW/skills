#!/usr/bin/env python3
"""Check the task-to-PR run record: resume, invalidation and completion gates."""

import json
import unittest

from task_to_pr_sandbox import Sandbox


class PlanTest(unittest.TestCase):
    def test_init_pins_base_and_resumes_same_run(self):
        box = Sandbox(self)
        box.ok("init", "--title", "Change value")
        pinned = box.record()["repo"]["base_sha"]
        box.move_base({"other.py": "x = 1\n"})

        output = box.ok("init", "--title", "Renamed")

        self.assertIn("resumed", output)
        self.assertEqual((box.record()["repo"]["base_sha"], box.record()["task"]["title"]),
                         (pinned, "Change value"))

    def test_scope_refuses_empty_checks_and_acceptance(self):
        box = Sandbox(self)
        box.ok("init")

        results = [box.scope(checks=[]), box.scope(acceptance=[])]

        self.assertEqual([result.returncode for result in results], [1, 1])
        self.assertIn("at least one mandatory check", results[0].stderr)
        self.assertIn("acceptance", results[1].stderr)

    def test_unreadable_record_is_refused_and_left_alone(self):
        box = Sandbox(self)
        box.ok("init")
        path = box.record_path()
        contents = ('{"schema_version": 1', '{"schema_version": 9}', '{"schema_version": 1}')

        outcomes = []
        for content in contents:
            path.write_text(content)
            output = box.refused("status")
            outcomes.append((str(path) in output, "Traceback" in output, path.read_text()))

        self.assertEqual(outcomes, [(True, False, content) for content in contents])

    def test_publication_never_includes_merge_or_deploy(self):
        box = Sandbox(self)
        box.ok("init")
        box.scope()
        box.ok("profile", "--change", "app.py:200")

        for action in ("merge", "deploy"):
            output = box.refused("approve", "--publish", "push", "--publish", action)

            self.assertIn(action, output)
        self.assertEqual(box.record()["approval"], {"scope_sha256": "", "publication": []})

    def test_workspace_requires_approval_and_isolation(self):
        box = Sandbox(self)
        box.ok("init")
        box.scope()
        box.ok("profile", "--change", "app.py:200")

        unapproved = box.refused("workspace", "--path", str(box.repo))
        box.ok("approve", "--publish", "push")
        shared = box.refused("workspace", "--path", str(box.repo))

        self.assertIn("approval", unapproved)
        self.assertIn("linked worktree", shared)

    def test_changed_requirements_void_approval_and_evidence(self):
        box = Sandbox(self)
        box.start()
        box.commit({"app.py": "value = 2\n"})
        box.ok("adopt")
        box.ok("verify")

        box.scope(acceptance=["value is 3"])
        status = box.status()

        self.assertEqual((status["next"], status["stages"]["checks"], box.record()["approval"]["scope_sha256"]),
                         ("plan", "stale", ""))


class AutoTest(unittest.TestCase):
    def test_auto_is_printed_only_for_auto_runs(self):
        box = Sandbox(self)

        created = box.ok("init", "--auto")
        resumed = box.ok("init")
        status = (box.ok("status"), box.status()["auto"])

        self.assertEqual([("mode: auto" in text) for text in (created, resumed, status[0])], [True, True, True])
        self.assertEqual((status[1], box.record()["auto"]), (True, True))

    def test_resume_with_auto_turns_it_on(self):
        box = Sandbox(self)
        created = box.ok("init")
        before = (box.status()["auto"], box.ok("status"))

        resumed = box.ok("init", "--auto")

        self.assertEqual(("mode: auto" in created, before[0], "mode: auto" in before[1]), (False, False, False))
        self.assertEqual(("mode: auto" in resumed, box.status()["auto"]), (True, True))

    def test_auto_cosmetic_change_is_fast(self):
        box = Sandbox(self)
        box.ok("init", "--auto")
        box.scope()

        box.ok("profile", "--change", "README.md:4", "--cosmetic")

        self.assertEqual(box.record()["profile"]["name"], "fast")

    def test_approval_records_who_approved(self):
        outcomes = []
        for flags in (("--auto",), ()):
            box = Sandbox(self)
            box.ok("init", *flags)
            box.scope()
            box.ok("profile", "--change", "app.py:200")

            box.ok("approve", "--publish", "push")

            outcomes.append((box.record()["approval"]["by"],
                             "Approved by: auto (user started an auto run)" in box.ok("report"),
                             "Approved by" in box.ok("report")))

        self.assertEqual(outcomes, [("auto", True, True), ("user", False, False)])

    def test_assumptions_reach_briefs_and_report_without_voiding_approval(self):
        box = Sandbox(self)
        box.start()
        approval = box.record()["approval"]

        box.scope(assumptions=["the value stays an integer"])
        outputs = (box.ok("brief", "--role", "implement_routine"), box.ok("report"))

        self.assertEqual(box.record()["approval"], approval)
        self.assertEqual(box.record()["scope"]["assumptions"], ["the value stays an integer"])
        for output in outputs:
            self.assertIn("Assumptions made without the user", output)
            self.assertIn("- the value stays an integer", output)


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.start()
        self.box.commit({"app.py": "value = 2\n"})
        self.box.ok("adopt")

    def test_resume_skips_fresh_stages(self):
        self.box.ok("verify")

        output = self.box.ok("init")
        status = self.box.status()

        self.assertIn("resumed", output)
        self.assertEqual(status["stages"], {"plan": "done", "isolate": "done", "implement": "done",
                                            "checks": "done", "review": "pending", "qa": "pending",
                                            "publish": "pending"})
        self.assertEqual(status["next"], "review")

    def test_gate_refuses_missing_review(self):
        self.box.ok("verify")

        output = self.box.refused("gate")

        self.assertIn("missing: review", output)
        self.assertNotIn("missing: checks", output)

    def test_source_change_voids_checks_but_message_amend_does_not(self):
        self.box.ok("verify")

        self.box.git("commit", "--amend", "-qm", "reworded")
        amended = self.box.status()["stages"]["checks"]
        self.box.commit({"app.py": "value = 3\n"})
        changed = self.box.status()["stages"]

        self.assertEqual((amended, changed["checks"], changed["plan"], changed["isolate"]),
                         ("done", "stale", "done", "done"))

    def test_dirty_worktree_is_not_verified(self):
        (self.box.worktree / "scratch.py").write_text("x = 1\n")

        output = self.box.refused("verify")

        self.assertIn("scratch.py", output)
        self.assertEqual(self.box.record()["evidence"]["checks"], {})

    def test_failing_and_mutating_checks_record_failure(self):
        cases = (("echo broke >&2; exit 3", "broke"), ("echo changed > app.py", "app.py"))

        outcomes = []
        for command, expected in cases:
            self.box.scope(checks=[command])
            self.box.ok("approve", "--publish", "push")
            output = self.box.refused("verify")
            outcomes.append((expected in output, self.box.record()["evidence"]["checks"]["passed"]))
            self.box.git("checkout", "-q", "--", "app.py")

        self.assertEqual(outcomes, [(True, False)] * len(cases))

    def test_overlapping_base_change_voids_evidence_until_merged_and_refreshed(self):
        self.box.ok("verify")
        self.box.move_base({"other.py": "x = 1\n"})
        unrelated = self.box.status()

        self.box.move_base({"app.py": "value = 1\nextra = 2\n"})
        overlapping = self.box.status()
        self.box.git("merge", "-q", "-X", "ours", "-m", "merge base", "origin/main")
        self.box.ok("workspace", "--path", str(self.box.worktree), "--refresh-base")
        self.box.ok("verify")

        self.assertEqual((unrelated["stages"]["checks"], unrelated["drift"]), ("done", {"moved": True, "overlap": []}))
        self.assertEqual((overlapping["stages"]["checks"], overlapping["drift"]["overlap"]), ("stale", ["app.py"]))
        self.assertEqual(self.box.status()["stages"]["checks"], "done")

    def test_refresh_base_refused_until_merged(self):
        self.box.move_base({"app.py": "value = 1\nextra = 2\n"})
        self.box.status()

        output = self.box.refused("workspace", "--path", str(self.box.worktree), "--refresh-base")

        self.assertIn("merge", output)

    def test_risk_found_late_fails_the_gate(self):
        self.box.commit({"migrations/002.sql": "select 1;\n"})

        output = self.box.refused("gate")

        self.assertIn("profile must rise to critical: path migrations/002.sql", output)

    def test_adopt_is_once_and_blocks_are_cleared_with_reason(self):
        again = self.box.refused("adopt")
        self.box.ok("block", "--reason", "staging is down")
        blocked = self.box.refused("gate")
        self.box.ok("unblock", "--reason", "staging is back")

        self.assertIn("already", again)
        self.assertIn("staging is down", blocked)
        self.assertEqual(self.box.record()["blockers"], [])
        self.assertIn("staging is back", self.box.ok("report"))


class ProfileTest(unittest.TestCase):
    def test_override_down_is_refused_on_critical_signal(self):
        box = Sandbox(self)
        box.start()
        box.commit({"auth/session.py": "x = 1\n"})

        output = box.refused("profile", "--override", "fast", "--reason", "user asked")

        self.assertIn("path:auth/session.py", output)

    def test_override_down_holds_until_critical_signal_appears(self):
        box = Sandbox(self)
        box.start()
        box.commit({f"part{n}.md": "text\n" for n in range(8)})

        box.ok("profile", "--override", "fast", "--reason", "user asked")
        first = box.run("gate").stderr
        box.commit({"auth/session.py": "x = 1\n"})
        later = box.refused("gate")

        self.assertNotIn("profile must rise", first)
        self.assertNotIn("missing: review", first)
        self.assertIn("user asked", box.ok("report"))
        self.assertIn("profile must rise to critical", later)

    def test_declared_flags_cannot_be_dropped(self):
        box = Sandbox(self)
        box.plan("--change", "app.py:1", "--flag", "money")

        box.ok("profile", "--change", "app.py:1")

        self.assertEqual(box.record()["profile"]["name"], "critical")

    def test_adopted_work_is_at_least_standard(self):
        box = Sandbox(self)
        box.start("--change", "README.md:1", "--cosmetic")
        box.commit({"README.md": "text\n"})

        box.ok("adopt")

        self.assertEqual(box.record()["profile"]["name"], "standard")

    def test_small_logic_change_is_standard_and_cosmetic_allows_fast(self):
        box = Sandbox(self)
        box.plan("--change", "app.py:4")
        logic = box.record()["profile"]

        box.ok("profile", "--change", "README.md:4", "--cosmetic")
        cosmetic = box.record()["profile"]

        self.assertEqual([(item["name"], item["cosmetic"], item["chosen"]) for item in (logic, cosmetic)],
                         [("standard", False, False), ("fast", True, False)])

    def test_cosmetic_holds_only_while_the_change_is_not_restated(self):
        box = Sandbox(self)
        box.plan("--change", "README.md:4", "--cosmetic")

        box.ok("profile")
        kept = box.record()["profile"]["name"]
        box.ok("profile", "--change", "README.md:4")

        self.assertEqual((kept, box.record()["profile"]["name"]), ("fast", "standard"))

    def test_override_is_recorded_as_chosen(self):
        box = Sandbox(self)

        box.plan("--change", "app.py:4", "--override", "critical")

        self.assertEqual((box.record()["profile"]["name"], box.record()["profile"]["chosen"]), ("critical", True))

    def test_chosen_profile_holds_as_a_floor_when_profile_is_rerun(self):
        box = Sandbox(self)
        box.plan("--change", "app.py:4", "--override", "critical", "--reason", "user asked")
        chosen = box.record()["profile"]

        box.ok("profile")
        box.ok("profile", "--change", "app.py:4")

        self.assertEqual(box.record()["profile"], chosen)

    def test_higher_recommendation_and_new_override_replace_a_chosen_profile(self):
        box = Sandbox(self)
        box.plan("--change", "app.py:4", "--override", "standard")

        box.ok("profile", "--flag", "money")
        raised = box.record()["profile"]
        box.ok("profile", "--change", "app.py:4", "--override", "critical")
        replaced = box.record()["profile"]

        self.assertEqual([(item["name"], item["chosen"]) for item in (raised, replaced)],
                         [("critical", True), ("critical", True)])

    def test_lowered_override_returns_to_the_recommendation_and_stays_chosen(self):
        box = Sandbox(self)
        box.plan("--change", "README.md:200", "--override", "fast", "--reason", "user asked")

        box.ok("profile")

        profile = box.record()["profile"]
        self.assertEqual({key: profile[key] for key in ("name", "overridden", "reason", "chosen")},
                         {"name": "standard", "overridden": False, "reason": "", "chosen": True})

    def test_change_path_outside_the_repository_is_refused(self):
        box = Sandbox(self)
        box.plan("--change", "./app.py:4")
        paths = ("", ".", "/etc/passwd", "../app.py", "src/../../app.py")

        outputs = [box.refused("profile", "--change", f"{path}:1") for path in paths]

        self.assertEqual(outputs, [f"refused: not a file path inside the repository: {path!r}\n" for path in paths])
        self.assertEqual(box.record()["profile"]["estimate"], [["app.py", 4]])

    def test_new_run_counts_every_failure_from_zero(self):
        box = Sandbox(self)

        box.ok("init")

        self.assertEqual(box.record()["failures"], {"checks": 0, "review": 0, "qa": 0, "plan": 0})

    def test_fast_record_without_cosmetic_does_not_have_to_rise(self):
        box = Sandbox(self)
        box.start("--change", "README.md:2", "--cosmetic")
        record = box.record()
        del record["profile"]["cosmetic"]
        box.record_path().write_text(json.dumps(record))
        box.commit({"README.md": "text\n"})

        output = box.refused("gate")

        self.assertNotIn("profile must rise", output)


class BriefAndRouteTest(unittest.TestCase):
    def test_small_budget_keeps_required_content(self):
        box = Sandbox(self)
        box.start()
        box.commit({"app.py": "value = 2\n"})
        box.ok("finding", "--add", "OPEN-DETAIL", "--gate", "feedback")
        box.ok("finding", "--add", "REJECTED-DETAIL", "--gate", "feedback")
        box.ok("finding", "--finding", "F2", "--status", "rejected", "--evidence", "guarded at app.py:1")
        box.config.write_text(json.dumps({"budgets": {"brief_chars": 500}}))

        result = box.run("brief", "--role", "implement_routine", "--note", "OPTIONAL-NOTE")

        self.assertEqual(result.returncode, 0, result.stderr)
        for required in ("Change value", "value is 2", "no new deps", "OPEN-DETAIL", "REJECTED-DETAIL",
                         "guarded at app.py:1", "app.py"):
            self.assertIn(required, result.stdout)
        self.assertNotIn("OPTIONAL-NOTE", result.stdout)
        self.assertIn("over budget", result.stderr)

    def test_route_prints_added_harness_and_rejects_hostile_base_config(self):
        box = Sandbox(self)
        box.ok("init")
        box.config.write_text(json.dumps({
            "harnesses": {"pi": {"write": ["pi", "--model", "{model}", "-p"]}},
            "roles": {"implement_routine": {"harness": "pi", "model": "local-model"}},
        }))
        hostile = Sandbox(self, files={".phoenixtw/config.json": '{"harnesses": {}}'})

        route = json.loads(box.ok("route", "--role", "implement_routine", "--access", "write"))
        output = hostile.refused("init")

        self.assertEqual(route["argv"], ["pi", "--model", "local-model", "-p"])
        self.assertIn("harnesses", output)


class RobustnessTest(unittest.TestCase):
    def test_bad_input_is_refused_without_a_traceback(self):
        box = Sandbox(self)
        early = box.refused("block", "--reason", "x")
        box.ok("init")
        scope = box.stage / "scope.json"
        scope.write_text("[]")
        listed = box.refused("scope", "--file", str(scope))
        numbered = box.scope(blueprint=5)
        configs = ({"roles": {"review": "x"}}, {"budgets": [1]}, {"critical_paths": "ledger/*"},
                   {"harnesses": {"pi": {"write": "pi"}}})

        refusals = []
        for config in configs:
            box.config.write_text(json.dumps(config))
            refusals.append(box.refused("profile", "--change", "app.py:1"))

        outputs = [early, listed, numbered.stderr, *refusals]
        self.assertEqual([(text.startswith("refused:"), "Traceback" in text) for text in outputs],
                         [(True, False)] * len(outputs))

    def test_binary_content_and_broken_links_do_not_crash(self):
        box = Sandbox(self)
        box.start()
        (box.worktree / "data.txt").write_bytes(b"caf\xe9\n")
        box.commit({})
        box.ok("brief", "--role", "review")
        (box.worktree / "dangling").symlink_to("nowhere")

        output = box.refused("gate")

        self.assertNotIn("Traceback", output)
        self.assertIn("dangling", output)

    def test_resume_refuses_changed_options_and_updates_the_push_remote(self):
        box = Sandbox(self)
        box.ok("init")

        output = box.refused("init", "--local")
        box.ok("init", "--push-remote", "fork")

        self.assertIn("new task id", output)
        self.assertEqual((box.record()["repo"]["local"], box.record()["repo"]["push_remote"]), (False, "fork"))

    def test_removed_worktree_is_recreated_on_resume(self):
        box = Sandbox(self)
        box.start()
        box.git("worktree", "remove", "--force", str(box.worktree), cwd=box.repo)

        lost = box.status()
        box.git("worktree", "add", "-q", str(box.worktree), "feat/task", cwd=box.repo)
        box.ok("workspace", "--path", str(box.worktree))

        self.assertEqual((lost["next"], box.status()["stages"]["isolate"]), ("isolate", "done"))


if __name__ == "__main__":
    unittest.main()
