#!/usr/bin/env python3
"""Check Kiwi's portable validator with retained QA report and trace fixtures."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = runpy.run_path(str(ROOT / "skills/in-progress/qa/scripts/validate.py"))
validate_report = VALIDATOR["validate_report"]
finalize_report = VALIDATOR["finalize_report"]
digest = VALIDATOR["digest"]
read_json = VALIDATOR["load"]
indexed = VALIDATOR["indexed"]
QAValidationError = VALIDATOR["QAValidationError"]
SCENARIO = {"id": "S1", "category": "happy", "setup": "File exists", "action": "Read file", "expected": "new value"}


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


class QAValidationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.repo = self.directory / "repo"
        self.repo.mkdir()
        (self.repo / "app.txt").write_text("new value\n")
        (self.directory / "BLUEPRINT.md").write_text("Read the new file value")
        self.qa = self.directory / "qa"
        self.qa.mkdir()
        self.required_specialist = False
        self.prepare_report()

    def prepare_report(self):
        self.events = [{"type": "thread.started", "thread_id": "thread-qa"}]
        report = self.qa_report(self.repo)
        self.add_qa_review(report, self.events)
        write_json(self.qa / "qa-report.json", report)

    def verify_qa(self):
        self.assertEqual(validate_report(self.qa, self.events), "CERTIFIED")

    def qa_report(self, cwd):
        qa = self.directory / "qa"
        log = qa / "check.log"
        log.write_text((cwd / "app.txt").read_text())
        (qa / "qa-plan.md").write_text("Read file")
        (qa / "qa-report.md").write_text("Observed new value")
        revision = "a" * 40
        not_applicable = {"applicable": False, "status": "not_applicable", "rationale": "Text-only change", "test_refs": [], "check_ids": [], "finding_ids": []}
        covered = {"applicable": True, "status": "covered", "rationale": "Actual read", "test_refs": ["app.txt"], "check_ids": ["C1"], "finding_ids": []}
        return {"schema_version": 1, "blueprint": {"path": str(self.directory / "BLUEPRINT.md"), "sha256": digest(self.directory / "BLUEPRINT.md")},
                "repositories": [{"id": "repo", "path": str(cwd), "candidate_revision": revision, "observed_revision": revision,
                                  "source_state_before": "clean", "source_state_after": "clean", "source_unchanged": True}],
                "environment": "test", "fixtures": [], "required_scenario_ids": ["S1"],
                "scenarios": [{**SCENARIO, "required": True, "observed": "new value", "status": "passed", "check_ids": ["C1"], "evidence_ids": ["E1"],
                               "coverage": {"unit": not_applicable, "integration": not_applicable, "acceptance": covered}}],
                "checks": [{"id": "C1", "level": "acceptance", "required": True, "command": "cat app.txt", "cwd": str(cwd),
                            "started_at": "2026-12-19T00:00:00Z", "ended_at": "2026-12-19T00:00:01Z", "executed": True,
                            "exit_status": 0, "status": "passed", "test_refs": ["app.txt"], "evidence_ids": ["E1"], "reason": ""}],
                "artifacts": [{"id": "E1", "path": "check.log", "sha256": digest(log), "kind": "command_log"},
                              {"id": "plan", "path": "qa-plan.md", "sha256": digest(qa / "qa-plan.md"), "kind": "qa_plan"}],
                "findings": [], "exploration": {"limit_seconds": 0, "used_seconds": 0, "summary": "No exploration"},
                "limitations": [], "recommendation": "ready"}

    def add_qa_review(self, report, events):
        qa = self.directory / "qa"

        def artifact(key, content):
            path = qa / (key + ".json")
            write_json(path, content)
            report["artifacts"].append({"id": key, "path": path.name, "sha256": digest(path), "kind": "other"})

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
        artifact("qa-review", {"schema_version": 1, "reviewed_snapshot_sha256": digest(qa / "qa-review-input.json"),
            "verdict": "CERTIFIED", "core": {"general": accepted("general-output"), "automation": accepted("automation-output")},
            "scenarios": {"S1": accepted("E1")}, "checks": {"C1": accepted("E1")}, "findings": {},
            "specialists": {name: {**accepted(), "applicability": "not_applicable", "scope": "Plain file read"}
                            for name in ("security", "accessibility", "performance", "visual_ux", "reliability_data", "exploratory")}})
        artifact("qa-team", {"schema_version": 1, "roles": roles, "rework": []})
        if self.required_specialist:
            path = qa / "qa-review.json"
            review = read_json(path)
            review["specialists"]["security"] = {**accepted("security-output", "E1"), "applicability": "required", "scope": "Explicit security signoff"}
            write_json(path, review)
            next(item for item in report["artifacts"] if item["id"] == "qa-review")["sha256"] = digest(path)

    def update_qa_artifact(self, name, change):
        path = self.directory / "qa" / (name + ".json")
        value = read_json(path)
        change(value)
        write_json(path, value)
        report_path = self.directory / "qa/qa-report.json"
        report = read_json(report_path)
        next(artifact for artifact in report["artifacts"] if artifact["id"] == name)["sha256"] = digest(path)
        write_json(report_path, report)

    def test_qa_review_verdict_and_role_gates(self):
        self.verify_qa()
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
                with self.assertRaisesRegex(QAValidationError, error):
                    self.verify_qa()
                path.write_bytes(original)
                report_path.write_bytes(original_report)
        self.verify_qa()

    def test_qa_missing_review_and_changed_reviewed_report(self):
        path = self.directory / "qa/qa-report.json"
        report = read_json(path)
        report["scenarios"][0]["observed"] = "different observation"
        write_json(path, report)
        with self.assertRaisesRegex(QAValidationError, "changed after independent review"):
            self.verify_qa()
        report["artifacts"] = [row for row in report["artifacts"] if row["id"] != "qa-review"]
        write_json(path, report)
        with self.assertRaisesRegex(QAValidationError, "review artifacts are missing"):
            self.verify_qa()

    def test_qa_advisory_unavailable_is_allowed(self):
        self.update_qa_artifact("qa-review", lambda value: value["specialists"]["exploratory"].update(
            applicability="advisory", disposition="unverified", reason="Optional exploration unavailable"))
        self.verify_qa()

    def test_required_specialist_accepted_then_rejected(self):
        self.required_specialist = True
        self.prepare_report()
        self.verify_qa()
        self.update_qa_artifact("qa-review", lambda value: value["specialists"]["security"].update(disposition="rework"))
        with self.assertRaisesRegex(QAValidationError, "did not accept security"):
            self.verify_qa()

    def test_standalone_candidate_identity_and_nonready(self):
        qa = self.directory / "qa"
        report_path = qa / "qa-report.json"
        report = read_json(report_path)
        report.update(schema_version=2, repositories=[], standalone={"kind": "deployment", "location": "http://localhost:1234",
                      "candidate_identity": "build-42", "observed_identity_before": "build-42", "observed_identity_after": "build-42"})
        review_ids = {"qa-review-input", "qa-review", "qa-team"}
        draft = {**report, "artifacts": [item for item in report["artifacts"] if item["id"] not in review_ids]}
        write_json(qa / "qa-review-input.json", draft)
        snapshot_sha = digest(qa / "qa-review-input.json")
        review = read_json(qa / "qa-review.json")
        review["reviewed_snapshot_sha256"] = snapshot_sha
        write_json(qa / "qa-review.json", review)
        for item in report["artifacts"]:
            if item["id"] in review_ids:
                item["sha256"] = digest(qa / item["path"])
        write_json(report_path, report)
        self.assertEqual(validate_report(qa, self.events), "CERTIFIED")
        report["standalone"]["observed_identity_after"] = "build-43"
        write_json(report_path, report)
        with self.assertRaisesRegex(ValueError, "standalone candidate identity changed"):
            validate_report(qa, self.events)
        report["standalone"]["observed_identity_after"] = None
        report.update(recommendation="not_ready", artifacts=draft["artifacts"], limitations=["Unknown build identity"])
        report["scenarios"][0].update(status="unproven")
        write_json(report_path, report)
        self.assertEqual(validate_report(qa, self.events), "BLOCKED")

    def test_required_skip_and_tampered_artifacts_are_rejected(self):
        qa = self.directory / "qa"
        path = qa / "qa-report.json"
        report = read_json(path)
        report["checks"][0].update(status="skipped", reason="Skipped required case")
        write_json(path, report)
        with self.assertRaisesRegex(QAValidationError, "Invalid qa-report.schema.json|did not execute successfully"):
            self.verify_qa()
        report["checks"][0].update(status="passed", reason="")
        write_json(path, report)
        (qa / "check.log").write_text("tampered")
        with self.assertRaisesRegex(QAValidationError, "evidence is missing, external or changed"):
            self.verify_qa()

    def test_finalize_assembles_reviewed_report_without_rewriting_evidence(self):
        qa = self.directory / "qa"
        original = read_json(qa / "qa-report.json")
        review_sha = digest(qa / "qa-review.json")
        (qa / "qa-report.json").unlink()
        (qa / "qa-report.md").unlink()
        self.assertEqual(finalize_report(qa, self.events), "CERTIFIED")
        final = read_json(qa / "qa-report.json")
        self.assertEqual(indexed(final.pop("artifacts")), indexed(original.pop("artifacts")))
        self.assertEqual(final, original)
        self.assertEqual(digest(qa / "qa-review.json"), review_sha)
        self.assertIn("CERTIFIED", (qa / "qa-report.md").read_text())
        self.assertEqual(validate_report(qa, self.events), "CERTIFIED")


if __name__ == "__main__":
    unittest.main()
