#!/usr/bin/env python3
"""Exercise incident intake through the packaged command with fictional data."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills/in-progress/incident-response"


class IncidentIntakeTest(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((SKILL / "references/config.example.json").read_text())
        self.event = json.loads((SKILL / "references/event.example.json").read_text())
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_intake(self, event=None, config=None):
        event_path = self.root / "event.json"
        config_path = self.root / "config.json"
        event_path.write_text(json.dumps(self.event if event is None else event))
        config_path.write_text(json.dumps(self.config if config is None else config))
        return subprocess.run([sys.executable, str(SKILL / "scripts/prepare.py"),
                               "--event", str(event_path), "--config", str(config_path)],
                              text=True, capture_output=True)

    def plan(self, **kwargs):
        result = self.run_intake(**kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_retry_and_status_change_reuse_destinations(self):
        initial = self.plan()
        self.assertEqual(initial, self.plan())
        event = {**self.event, "status": "resolved", "title": "Updated evidence"}
        resolved = self.plan(event=event)
        for field in ("incident_key", "product", "wiki", "publication"):
            self.assertEqual(initial[field], resolved[field])
        self.assertEqual(resolved["incident"]["status"], "resolved")
        self.assertNotEqual(initial["incident_key"], self.plan(event={**self.event, "incident_id": "other"})["incident_key"])

    def test_event_cannot_override_routing_or_permissions(self):
        event = {**self.event, "incident_id": "../../$(bad)", "publication": "draft-pr",
                 "product": {"repository": "unexpected"}, "wiki": {"directory": "../../unexpected"}}
        plan = self.plan(event=event)
        self.assertEqual(plan["publication"], "local")
        self.assertEqual(plan["product"]["repository"], "example-org/example-service")
        self.assertRegex(plan["product"]["branch"], r"^incident/[0-9a-f]{64}$")
        self.assertRegex(plan["wiki"]["path"], r"^postmortems/[0-9a-f]{64}\.md$")

    def test_bad_route_or_status_produces_no_plan(self):
        for change in ({"service": "unknown"}, {"source": "unknown"},
                       {"status": "unknown"}, {"schema_version": True}, {"incident_id": "\n"}):
            with self.subTest(change=change):
                result = self.run_intake(event={**self.event, **change})
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_unsafe_wiki_paths_rejected(self):
        for path in ("../outside", "/absolute", "C:/outside", "nested\\outside", ".git/hooks", ".GIT/hooks", "."):
            with self.subTest(path=path):
                config = copy.deepcopy(self.config)
                config["services"]["example-service"]["wiki"]["directory"] = path
                result = self.run_intake(config=config)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_draft_mode_requires_trusted_configuration(self):
        config = copy.deepcopy(self.config)
        config["services"]["example-service"]["publication"] = "draft-pr"
        self.assertEqual(self.plan(config=config)["publication"], "draft-pr")


if __name__ == "__main__":
    unittest.main()
