#!/usr/bin/env python3
"""Exercise the real factory state machine and git worktree with fake provider CLIs."""

import errno
import importlib.util
import json
import runpy
from pathlib import Path
import tempfile
import time
import unittest
import sys
sys.dont_write_bytecode = True
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("factory", ROOT / "skills/engineering/factory/scripts/factory.py")
factory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(factory)
SCENARIO = {"id": "S1", "category": "happy", "setup": "File exists", "action": "Read file", "expected": "new value"}
FINDING = {"id": "R1", "severity": "high", "location": "app.txt:1", "detail": "Missing final value"}


class FactoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.cleanup_temporary_repository)
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        factory.git(self.repo, "init", "-b", "main")
        factory.git(self.repo, "config", "user.name", "Factory Test")
        factory.git(self.repo, "config", "user.email", "factory@example.invalid")
        factory.git(self.repo, "config", "core.hooksPath", "/dev/null")
        factory.git(self.repo, "config", "gc.auto", "0")
        factory.git(self.repo, "config", "maintenance.auto", "false")
        (self.repo / "app.txt").write_text("old value\n")
        factory.git(self.repo, "add", "app.txt")
        factory.git(self.repo, "commit", "-m", "base")
        self.base = factory.git(self.repo, "rev-parse", "HEAD")
        self.directory = self.root / "run"
        self.directory.mkdir()
        input_artifacts = factory.snapshot_skills(self.directory)
        factory.git(self.repo, "worktree", "add", "-b", "factory/test", str(self.directory / "worktree"), self.base)
        (self.directory / "request.md").write_text("Change app.txt")
        input_artifacts["request.md"] = factory.digest(self.directory / "request.md")
        factory.write_json(self.directory / "state.json", {
            "version": 1, "repo": str(self.repo), "github_repo": None, "base_branch": "main", "base_sha": self.base,
            "candidate": self.base, "branch": "factory/test", "config": factory.load_config(self.repo), "local": True,
            "status": "pending", "stage": None, "completed": {}, "pr_url": None, "input_artifacts": input_artifacts,
        })
        self.run = factory.Run(self.directory)
        self.calls = []
        self.sandbox_calls = []
        self.fail_qa = False
        self.fail_review = False
        self.fail_pr = False
        self.missing_execution = False
        self.wrapped_execution = False
        self.required_specialist = False
        self.real_command = factory.command
        self.addCleanup(patch.stopall)
        patch.object(factory, "command", side_effect=self.fake_command).start()

    def cleanup_temporary_repository(self):
        # Local Git background tooling can briefly write repository metadata
        # during teardown. Retry only the transient directory-not-empty error.
        for attempt in range(3):
            try:
                self.tmp.cleanup()
                return
            except OSError as error:
                if error.errno != errno.ENOTEMPTY or attempt == 2:
                    raise
                time.sleep(0.2)

    def fake_command(self, args, cwd, *, prompt=None, timeout=300, log=None):
        if args[:2] == ["codex", "sandbox"]:
            self.sandbox_calls.append(args.copy())
            self.assertEqual(args[2:4], ["--permission-profile", ":workspace"])
            return self.real_command(args[args.index("--") + 1:], cwd, prompt=prompt, timeout=timeout, log=log)
        if args[0] not in {"claude", "codex"}:
            return self.real_command(args, cwd, prompt=prompt, timeout=timeout, log=log)
        stage = log.stem
        self.calls.append((stage, args.copy(), prompt))
        if args[0] == "claude":
            session = args[args.index("--resume" if "--resume" in args else "--session-id") + 1]
            result = {"type": "result", "subtype": "success", "session_id": session, "is_error": False}
            if stage == "compact":
                response = "\n".join(json.dumps(event) for event in [{"type": "system", "subtype": "compact_boundary"}, result])
            else:
                if stage == "blueprint":
                    value = {"status": "ready", "plan": "Change app.txt; test the public read seam.", "scenarios": [SCENARIO]}
                elif stage == "implementation":
                    (cwd / "app.txt").write_text("almost new value\n")
                    value = {"status": "ready", "summary": "Implemented", "checks": ["cat app.txt"]}
                else:
                    (cwd / "app.txt").write_text("new value\n")
                    value = {"status": "ready", "summary": "Fixed", "checks": ["cat app.txt"], "resolutions": [
                        {"id": "R1", "status": "unresolved" if self.fail_review else "fixed", "evidence": "Read app.txt"}]}
                response = json.dumps({**result, "structured_output": value})
        else:
            events = [{"type": "thread.started", "thread_id": "thread-" + stage}]
            if stage == "review":
                value = {"status": "complete", "summary": "One finding", "findings": [FINDING]}
            elif stage == "qa":
                report = self.qa_report(cwd)
                if (self.directory / "skills/qa/assets/qa-review.schema.json").exists():
                    self.add_qa_review(report, events)
                if not self.missing_execution:
                    events.append({"type": "item.completed", "item": {"type": "command_execution", "command": "python3 wrapper.py" if self.wrapped_execution else "cat app.txt", "exit_code": 0}})
                factory.write_json(self.directory / "qa/qa-report.json", report)
                value = {"status": "blocked" if self.fail_qa else "ready", "summary": "QA result"}
            else:
                value = {"status": "blocked" if self.fail_pr else "ready", "title": "Change app file", "body": "Verified new value"}
            factory.write_json(Path(args[args.index("-o") + 1]), value)
            response = "\n".join(json.dumps(event) for event in [*events, {"type": "turn.completed"}])
        log.write_text(response)
        return response

    def qa_report(self, cwd):
        qa = self.directory / "qa"
        log = qa / "check.log"
        log.write_text((cwd / "app.txt").read_text())
        (qa / "qa-plan.md").write_text("Read file")
        (qa / "qa-report.md").write_text("Observed new value")
        revision = factory.git(cwd, "rev-parse", "HEAD")
        not_applicable = {"applicable": False, "status": "not_applicable", "rationale": "Text-only change", "test_refs": [], "check_ids": [], "finding_ids": []}
        covered = {"applicable": True, "status": "covered", "rationale": "Actual read", "test_refs": ["app.txt"], "check_ids": ["C1"], "finding_ids": []}
        return {"schema_version": 1, "blueprint": {"path": str(self.directory / "BLUEPRINT.md"), "sha256": factory.digest(self.directory / "BLUEPRINT.md")},
                "repositories": [{"id": "repo", "path": str(cwd), "candidate_revision": revision, "observed_revision": revision,
                                  "source_state_before": "clean", "source_state_after": "clean", "source_unchanged": True}],
                "environment": "test", "fixtures": [], "required_scenario_ids": ["S1"],
                "scenarios": [{**SCENARIO, "required": True, "observed": "new value", "status": "passed", "check_ids": ["C1"], "evidence_ids": ["E1"],
                               "coverage": {"unit": not_applicable, "integration": not_applicable, "acceptance": covered}}],
                "checks": [{"id": "C1", "level": "acceptance", "required": True, "command": "cat app.txt", "cwd": str(cwd),
                            "started_at": "2026-12-19T00:00:00Z", "ended_at": "2026-12-19T00:00:01Z", "executed": True,
                            "exit_status": 0, "status": "passed", "test_refs": ["app.txt"], "evidence_ids": ["E1"], "reason": ""}],
                "artifacts": [{"id": "E1", "path": "check.log", "sha256": factory.digest(log), "kind": "command_log"},
                              {"id": "plan", "path": "qa-plan.md", "sha256": factory.digest(qa / "qa-plan.md"), "kind": "qa_plan"}],
                "findings": [], "exploration": {"limit_seconds": 0, "used_seconds": 0, "summary": "No exploration"},
                "limitations": [], "recommendation": "ready"}

    def add_qa_review(self, report, events):
        qa = self.directory / "qa"

        def artifact(key, content):
            path = qa / (key + ".json")
            factory.write_json(path, content)
            report["artifacts"].append({"id": key, "path": path.name, "sha256": factory.digest(path), "kind": "other"})

        roles = []
        role_names = ["general", "automation", *(["security"] if self.required_specialist else []), "summarizer"]
        for role in role_names:
            session = "thread-" + role
            output = "qa-review" if role == "summarizer" else role + "-output"
            if role != "summarizer":
                artifact(output, {"role": role, "observed": "new value"})
            roles.append({"role": role, "session_id": session, "trace_ref": session, "output_id": output})
            events.append({"type": "item.completed", "item": {"type": "collab_tool_call", "tool": "spawn_agent", "id": "spawn-" + role,
                        "sender_thread_id": "thread-qa", "receiver_thread_ids": [session], "status": "completed"}})
            events.append({"type": "item.completed", "item": {"type": "sub_agent_activity", "kind": "completed"}})
            events.append({"type": "item.completed", "item": {"type": "collab_tool_call", "tool": "wait", "sender_thread_id": "thread-qa", "status": "completed"}})
        draft = json.loads(json.dumps(report))
        artifact("qa-review-input", draft)
        def accepted(*evidence):
            return {"disposition": "accepted", "reason": "Inspected scope and actual evidence", "evidence_ids": list(evidence)}
        artifact("qa-review", {"schema_version": 1, "reviewed_snapshot_sha256": factory.digest(qa / "qa-review-input.json"),
            "verdict": "CERTIFIED", "core": {"general": accepted("general-output"), "automation": accepted("automation-output")},
            "scenarios": {"S1": accepted("E1")}, "checks": {"C1": accepted("E1")}, "findings": {},
            "specialists": {name: {**accepted(), "applicability": "not_applicable", "scope": "Plain file read"}
                            for name in ("security", "accessibility", "performance", "visual_ux", "reliability_data", "exploratory")}})
        artifact("qa-team", {"schema_version": 1, "roles": roles, "rework": []})
        if self.required_specialist:
            path = qa / "qa-review.json"
            review = factory.read_json(path)
            review["specialists"]["security"] = {**accepted("security-output", "E1"), "applicability": "required", "scope": "Explicit security signoff"}
            factory.write_json(path, review)
            next(item for item in report["artifacts"] if item["id"] == "qa-review")["sha256"] = factory.digest(path)

    def update_qa_artifact(self, name, change):
        path = self.directory / "qa" / (name + ".json")
        value = factory.read_json(path)
        change(value)
        factory.write_json(path, value)
        report_path = self.directory / "qa/qa-report.json"
        report = factory.read_json(report_path)
        next(artifact for artifact in report["artifacts"] if artifact["id"] == name)["sha256"] = factory.digest(path)
        factory.write_json(report_path, report)

    def test_qa_review_verdict_and_role_gates(self):
        self.run.execute()
        self.run.verify_qa()
        cases = [
            ("qa-review", lambda value: value.update(verdict="FAILED"), "did not certify"),
            ("qa-review", lambda value: value["core"]["automation"].update(disposition="unverified"), "did not accept automation"),
            ("qa-review", lambda value: value.update(checks={}), "every checks entry"),
            ("qa-review", lambda value: value["specialists"]["security"].update(applicability="required"), "role is missing"),
            ("qa-review", lambda value: value.update(reviewed_snapshot_sha256="0" * 64), "snapshot hash mismatch"),
            ("qa-team", lambda value: value["roles"].pop(), "role is missing"),
            ("qa-team", lambda value: value["roles"][0].update(session_id="unobserved"), "missing from the actual Codex transcript"),
            ("qa-team", lambda value: value["roles"][0].update(session_id=value["roles"][1]["session_id"]), "distinct independent sessions"),
            ("qa-team", lambda value: value["rework"].append({"role": "general", "request": "Missing case", "completion_criterion": "Run case",
                "status": "blocked", "resolution": "Unavailable", "prior_output_ids": ["general-output"]}), "rework is unresolved"),
        ]
        report_path = self.directory / "qa/qa-report.json"
        original_report = report_path.read_bytes()
        for name, change, error in cases:
            with self.subTest(error=error):
                path = self.directory / "qa" / (name + ".json")
                original = path.read_bytes()
                self.update_qa_artifact(name, change)
                with self.assertRaisesRegex(factory.FactoryError, error):
                    self.run.verify_qa()
                path.write_bytes(original)
                report_path.write_bytes(original_report)
        self.run.verify_qa()

    def test_qa_missing_review_and_changed_reviewed_report(self):
        self.run.execute()
        path = self.directory / "qa/qa-report.json"
        report = factory.read_json(path)
        report["scenarios"][0]["observed"] = "different observation"
        factory.write_json(path, report)
        with self.assertRaisesRegex(factory.FactoryError, "changed after independent review"):
            self.run.verify_qa()
        report["artifacts"] = [row for row in report["artifacts"] if row["id"] != "qa-review"]
        factory.write_json(path, report)
        with self.assertRaisesRegex(factory.FactoryError, "review artifacts are missing"):
            self.run.verify_qa()

    def test_qa_advisory_unavailable_is_allowed(self):
        self.run.execute()
        self.update_qa_artifact("qa-review", lambda value: value["specialists"]["exploratory"].update(
            applicability="advisory", disposition="unverified", reason="Optional exploration unavailable"))
        self.run.verify_qa()

    def test_required_specialist_accepted_then_rejected(self):
        self.required_specialist = True
        self.run.execute()
        self.run.verify_qa()
        self.update_qa_artifact("qa-review", lambda value: value["specialists"]["security"].update(disposition="rework"))
        with self.assertRaisesRegex(factory.FactoryError, "did not accept security"):
            self.run.verify_qa()

    def test_standalone_candidate_identity_and_nonready(self):
        self.run.execute()
        qa = self.directory / "qa"
        report_path = qa / "qa-report.json"
        validator = runpy.run_path(str(self.directory / "skills/qa/scripts/validate.py"))["validate_report"]
        report = factory.read_json(report_path)
        report.update(schema_version=2, repositories=[], standalone={"kind": "deployment", "location": "http://localhost:1234",
                      "candidate_identity": "build-42", "observed_identity_before": "build-42", "observed_identity_after": "build-42"})
        review_ids = {"qa-review-input", "qa-review", "qa-team"}
        draft = {**report, "artifacts": [item for item in report["artifacts"] if item["id"] not in review_ids]}
        factory.write_json(qa / "qa-review-input.json", draft)
        snapshot_sha = factory.digest(qa / "qa-review-input.json")
        review = factory.read_json(qa / "qa-review.json")
        review["reviewed_snapshot_sha256"] = snapshot_sha
        factory.write_json(qa / "qa-review.json", review)
        for item in report["artifacts"]:
            if item["id"] in review_ids:
                item["sha256"] = factory.digest(qa / item["path"])
        factory.write_json(report_path, report)
        self.assertEqual(validator(qa), "CERTIFIED")
        report["standalone"]["observed_identity_after"] = "build-43"
        factory.write_json(report_path, report)
        with self.assertRaisesRegex(ValueError, "standalone candidate identity changed"):
            validator(qa)
        report["standalone"]["observed_identity_after"] = None
        report.update(recommendation="not_ready", artifacts=draft["artifacts"], limitations=["Unknown build identity"])
        report["scenarios"][0].update(status="unproven")
        factory.write_json(report_path, report)
        self.assertEqual(validator(qa), "BLOCKED")

    def test_required_skip_and_tampered_artifacts_are_rejected(self):
        self.run.execute()
        qa = self.directory / "qa"
        path = qa / "qa-report.json"
        report = factory.read_json(path)
        report["checks"][0].update(status="skipped", reason="Skipped required case")
        factory.write_json(path, report)
        with self.assertRaisesRegex(factory.FactoryError, "Invalid structured output"):
            self.run.verify_qa()
        report["checks"][0].update(status="passed", reason="")
        factory.write_json(path, report)
        (qa / "check.log").write_text("tampered")
        with self.assertRaisesRegex(factory.FactoryError, "evidence is missing, external or changed"):
            self.run.verify_qa()

    def test_finalize_assembles_reviewed_report_without_rewriting_evidence(self):
        self.run.execute()
        qa = self.directory / "qa"
        original = factory.read_json(qa / "qa-report.json")
        review_sha = factory.digest(qa / "qa-review.json")
        (qa / "qa-report.json").unlink()
        (qa / "qa-report.md").unlink()
        verifier = runpy.run_path(str(self.directory / "skills/qa/scripts/validate.py"))
        events = [json.loads(line) for line in (self.directory / "qa.stdout").read_text().splitlines()]
        self.assertEqual(verifier["finalize_report"](qa, events), "CERTIFIED")
        final = factory.read_json(qa / "qa-report.json")
        self.assertEqual(factory.indexed(final.pop("artifacts")), factory.indexed(original.pop("artifacts")))
        self.assertEqual(final, original)
        self.assertEqual(factory.digest(qa / "qa-review.json"), review_sha)
        self.assertIn("CERTIFIED", (qa / "qa-report.md").read_text())
        self.assertEqual(verifier["validate_report"](qa, events), "CERTIFIED")

    def test_legacy_qa_snapshot_keeps_original_gate(self):
        for name in ("qa-review.schema.json", "qa-team.schema.json"):
            path = self.directory / "skills/qa/assets" / name
            self.run.state["input_artifacts"].pop(str(path.relative_to(self.directory)))
            path.unlink()
        self.run.save()
        self.run.execute()
        self.run.verify_qa()

    def test_stages_models_and_session_continuity(self):
        self.run.execute()
        self.assertEqual([call[0] for call in self.calls], ["blueprint", "implementation", "review", "compact", "fixes", "qa", "pr"])
        sessions = self.run.state["completed"]
        self.assertEqual(sessions["implementation"]["session"], sessions["fixes"]["session"])
        self.assertNotEqual(sessions["blueprint"]["session"], sessions["implementation"]["session"])
        for stage, args, _ in self.calls:
            model_key = "implementation" if stage in {"compact", "fixes"} else stage
            self.assertEqual(args[args.index("--model") + 1], factory.DEFAULT_MODELS[model_key][0])
        self.assertEqual(self.run.state["status"], "complete")
        self.assertEqual((self.repo / "app.txt").read_text(), "old value\n")
        self.assertEqual((self.run.worktree / "app.txt").read_text(), "new value\n")
        self.run.execute()
        self.assertEqual(len(self.calls), 7)

    def test_unresolved_review_blocks_qa_and_retry(self):
        self.fail_review = True
        with self.assertRaisesRegex(factory.FactoryError, "Blocking or unresolved"):
            self.run.execute()
        self.assertEqual(self.run.state["stage"], "fixes")
        self.assertNotIn("qa", [call[0] for call in self.calls])
        self.fail_review = False
        self.run.execute()
        self.assertEqual(self.run.state["status"], "complete")
        self.assertEqual([call[0] for call in self.calls].count("compact"), 1)

    def test_qa_requires_real_execution_and_retries_fresh(self):
        self.missing_execution = True
        with self.assertRaisesRegex(factory.FactoryError, "no executed commands"):
            self.run.execute()
        self.assertEqual(self.run.state["stage"], "qa")
        self.assertNotIn("pr", [call[0] for call in self.calls])
        self.missing_execution = False
        self.run.execute()
        self.assertEqual(self.run.state["status"], "complete")
        self.assertEqual([call[0] for call in self.calls].count("qa"), 2)

    def test_blocked_pr_draft_does_not_publish(self):
        self.fail_pr = True
        with patch.object(self.run, "publish") as publish:
            with self.assertRaisesRegex(factory.FactoryError, "pr reported a blocker"):
                self.run.execute()
            publish.assert_not_called()
        self.assertEqual(self.run.state["stage"], "pr")
        self.assertNotIn("pr", self.run.state["completed"])

    def test_wrapper_execution_is_replayed_and_pinned(self):
        self.wrapped_execution = True
        self.run.execute()
        replay = factory.read_json(self.directory / "qa-replay/factory-replays.json")["checks"]["C1"]
        self.assertEqual(replay["command"], "cat app.txt")
        self.assertTrue(replay["artifacts"])
        self.assertEqual(len(self.sandbox_calls), 1)
        self.run.verify_qa()

    def test_qa_defect_repair_reuses_implementation(self):
        self.fail_qa = True
        with self.assertRaisesRegex(factory.FactoryError, "reported a blocker"):
            self.run.execute()
        self.fail_qa = False
        self.run.execute(repair_qa=True)
        self.assertEqual(self.run.state["status"], "complete")
        self.assertEqual([call[0] for call in self.calls][-4:], ["compact", "fixes", "qa", "pr"])
        self.assertIn("Also resolve QA defects", self.calls[-3][2])

    def test_tampered_blueprint_blocks_resume(self):
        self.fail_review = True
        with self.assertRaises(factory.FactoryError):
            self.run.execute()
        (self.directory / "BLUEPRINT.md").write_text("tampered")
        with self.assertRaisesRegex(factory.FactoryError, "Previous handoff changed"):
            self.run.execute()

    def test_pending_commit_recovers_after_process_death(self):
        entry = {"session": "sonnet", "candidate": self.base, "artifacts": {}}
        (self.run.worktree / "app.txt").write_text("new value\n")
        with patch.object(self.run, "finish_commit", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run.commit("implementation", entry)
        # Simulate a successful git commit followed by process termination before saving state.
        factory.git(self.run.worktree, "commit", "-m", "factory: implementation")
        recovered = factory.Run(self.directory)
        recovered.finish_commit()
        self.assertEqual(recovered.state["candidate"], factory.git(self.run.worktree, "rev-parse", "HEAD"))
        self.assertIn("implementation", recovered.state["completed"])
        self.assertNotIn("pending_commit", recovered.state)

    def test_publication_only_after_qa_and_reuses_matching_pr(self):
        self.run.execute()
        self.run.state.update(local=False, github_repo="owner/repo")
        candidate = self.run.state["candidate"]
        publication = []
        def remote(args, cwd, **kwargs):
            if args[:2] == ["git", "push"]:
                publication.append(args)
                return ""
            if args[:3] == ["gh", "pr", "list"]:
                publication.append(args)
                return json.dumps([{"url": "https://github.com/owner/repo/pull/1", "headRefOid": candidate, "state": "OPEN"}] if len(publication) > 3 else [])
            if args[:3] == ["gh", "pr", "create"]:
                publication.append(args)
                return "https://github.com/owner/repo/pull/1"
            if args[:3] == ["gh", "pr", "view"]:
                publication.append(args)
                return json.dumps({"url": "https://github.com/owner/repo/pull/1", "headRefOid": candidate, "state": "OPEN"})
            return self.real_command(args, cwd, **kwargs)
        with patch.object(factory, "github_repo", return_value="owner/repo"), patch.object(factory, "command", side_effect=remote):
            draft = self.run.output("pr")
            self.assertEqual(self.run.publish(draft), "https://github.com/owner/repo/pull/1")
            self.assertEqual(self.run.publish(draft), "https://github.com/owner/repo/pull/1")
            self.assertEqual(sum(args[:2] == ["git", "push"] for args in publication), 1)
            self.assertEqual(sum(args[:3] == ["gh", "pr", "create"] for args in publication), 1)
            (self.directory / "qa/check.log").write_text("tampered")
            with self.assertRaisesRegex(factory.FactoryError, "QA evidence is missing"):
                self.run.publish(draft)
            self.assertEqual(len(publication), 5)

    def test_execution_correlation_requires_exact_invocation(self):
        item = {"type": "command_execution", "command": "/bin/zsh -lc 'python3 -m unittest -v'", "exit_code": 0}
        self.assertTrue(factory.matches_execution(item, "python3 -m unittest -v"))
        self.assertFalse(factory.matches_execution(item, "unittest"))
        self.assertFalse(factory.matches_execution({**item, "command": "echo python3 -m unittest -v"}, "python3 -m unittest -v"))
        self.assertFalse(factory.matches_execution({**item, "exit_code": 1}, "python3 -m unittest -v"))

    def test_single_argument_check(self):
        self.assertEqual(self.real_command(["true"], self.repo), "")


if __name__ == "__main__":
    unittest.main()
