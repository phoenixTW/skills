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

        for content in ('{"schema_version": 1', '{"schema_version": 9}'):
            path.write_text(content)

            output = box.refused("status")

            self.assertIn(str(path), output)
            self.assertEqual(path.read_text(), content)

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
                                            "checks": "done", "review": "pending", "publish": "pending"})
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

        for command, expected in cases:
            self.box.scope(checks=[command])
            self.box.ok("approve", "--publish", "push")

            output = self.box.refused("verify")

            self.assertIn(expected, output)
            self.assertFalse(self.box.record()["evidence"]["checks"]["passed"])
            self.box.git("checkout", "-q", "--", "app.py")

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
        box.commit({f"part{n}.py": "x = 1\n" for n in range(8)})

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
        box.start("--change", "app.py:1")
        box.commit({"app.py": "value = 2\n"})

        box.ok("adopt")

        self.assertEqual(box.record()["profile"]["name"], "standard")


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


if __name__ == "__main__":
    unittest.main()
