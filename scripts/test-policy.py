#!/usr/bin/env python3
"""Check task-to-PR profile, override, route, config and escalation rules."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/engineering/phoenixtw-task-to-pr/scripts"))

import policy


def git(repo, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
                          env=env).stdout.strip()


PLACEHOLDERS = {"schema_json": "{}", "schema_path": "s", "qa_dir": "q", "inputs_dir": "i", "skills_dir": "k"}


class PolicyCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="phoenix-policy-")
        self.addCleanup(temporary.cleanup)
        self.stage = Path(temporary.name)
        self.repo = self.stage / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        self.base = self.commit({"README.md": "fixture\n"})
        self.user_config = self.stage / "user.json"
        self.user_config.write_text("{}")
        self.env = {"PHOENIXTW_CONFIG": str(self.user_config)}

    def commit(self, files):
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            git(self.repo, "add", name)
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "fixture")
        return git(self.repo, "rev-parse", "HEAD")

    def load(self, base=None, **user):
        if user:
            self.user_config.write_text(json.dumps(user))
        return policy.load_policy(self.repo, base or self.base, self.env)


class ProfileTest(PolicyCase):
    def test_recommends_by_size_and_risk(self):
        rules = self.load()
        cases = (
            ([("app.py", 4)], [], ("standard", [])),
            ([("a.py", 40), ("b.py", 40), ("c.py", 40), ("d.py", 40), ("e.py", 40)], [], ("standard", [])),
            ([("a.py", 51)], [], ("standard", [])),
            ([("auth/session.py", 2)], [], ("critical", ["path:auth/session.py"])),
            ([("db/migrations/002.sql", 2)], [], ("critical", ["path:db/migrations/002.sql"])),
            ([("docs/auth/notes.md", 2)], [], ("standard", [])),
            ([("app.py", 800)], [], ("critical", ["size"])),
            ([(f"f{n}.py", 1) for n in range(20)], [], ("critical", ["size"])),
            ([("app.py", 1)], ["money"], ("critical", ["flag:money"])),
            ([], [], ("standard", [])),
        )

        results = [policy.recommend_profile(rules, changes, flags) for changes, flags, _ in cases]

        self.assertEqual(results, [expected for _, _, expected in cases])

    def test_fast_needs_cosmetic_small_and_no_signal(self):
        rules = self.load()
        cases = (
            ([("README.md", 4)], [], ("fast", [])),
            ([("docs/auth/notes.md", 2)], [], ("fast", [])),
            ([("app.py", 4)], [], ("standard", ["code:app.py"])),
            ([("README.md", 51)], [], ("standard", [])),
            ([("auth/session.py", 2)], [], ("critical", ["path:auth/session.py"])),
            ([("app.py", 1)], ["money"], ("critical", ["flag:money"])),
        )

        results = [policy.recommend_profile(rules, changes, flags, cosmetic=True) for changes, flags, _ in cases]

        self.assertEqual(results, [expected for _, _, expected in cases])

    def test_rejects_unknown_flag(self):
        rules = self.load()

        with self.assertRaisesRegex(policy.PolicyError, "unknown risk flag"):
            policy.recommend_profile(rules, [], ["paymnts"])

    def test_override_up_is_free_and_down_needs_reason_without_signals(self):
        allowed = (
            (("fast", [], "critical", ""), "critical"),
            (("standard", [], "fast", "user asked"), "fast"),
            (("standard", [], None, ""), "standard"),
        )

        results = [policy.apply_override(*arguments) for arguments, _ in allowed]

        self.assertEqual(results, [expected for _, expected in allowed])
        with self.assertRaisesRegex(policy.PolicyError, "needs a reason"):
            policy.apply_override("standard", [], "fast", "")
        with self.assertRaisesRegex(policy.PolicyError, "path:auth/session.py"):
            policy.apply_override("critical", ["path:auth/session.py"], "fast", "user asked")


class ConfigTest(PolicyCase):
    def test_user_config_lowers_thresholds_and_adds_paths(self):
        rules = self.load(thresholds={"fast_max_lines": 10}, critical_paths=["ledger/*"])

        results = [policy.recommend_profile(rules, [("app.py", 11)], [])[0],
                   policy.recommend_profile(rules, [("ledger/x.py", 1)], [])[0]]

        self.assertEqual(results, ["standard", "critical"])

    def test_rejects_raised_threshold_and_unknown_key(self):
        with self.assertRaisesRegex(policy.PolicyError, "only lower"):
            self.load(thresholds={"fast_max_lines": 500})
        with self.assertRaisesRegex(policy.PolicyError, "gates"):
            self.load(gates={"fast": []})

    def test_missing_explicit_config_fails(self):
        self.user_config.unlink()

        with self.assertRaisesRegex(policy.PolicyError, "user.json"):
            self.load()

    def test_repo_config_comes_from_base_and_only_adds_paths(self):
        base = self.commit({".phoenixtw/config.json": json.dumps({"critical_paths": ["ledger/*"]})})
        (self.repo / ".phoenixtw/config.json").write_text(json.dumps({"harnesses": {}}))

        rules = self.load(base)

        self.assertEqual(policy.recommend_profile(rules, [("ledger/x.py", 1)], [])[0], "critical")

    def test_uncommitted_repo_config_is_ignored(self):
        (self.repo / ".phoenixtw").mkdir()
        (self.repo / ".phoenixtw/config.json").write_text(json.dumps({"harnesses": {}}))

        rules = self.load()

        self.assertIn("claude", rules["harnesses"])

    def test_hostile_base_config_is_rejected(self):
        base = self.commit({".phoenixtw/config.json": json.dumps({"harnesses": {"claude": {}}})})

        with self.assertRaisesRegex(policy.PolicyError, "harnesses"):
            self.load(base)


class RouteTest(PolicyCase):
    def test_default_routes_use_current_models_and_lean_workers(self):
        rules = self.load()

        routes = {role: (rules["roles"][role]["harness"], rules["roles"][role]["model"], rules["roles"][role]["effort"])
                  for role in rules["roles"]}

        self.assertEqual(routes, {
            "plan": ("claude", "claude-opus-5-6", "high"),
            "implement_routine": ("claude", "claude-sonnet-5-6", "medium"),
            "implement_complex": ("claude", "claude-opus-5-6", "high"),
            "review": ("codex", "gpt-6.1-terra", "medium"),
            "review_critical": ("codex", "gpt-6.1-terra", "high"),
            "qa": ("claude", "claude-opus-5-6", "high"),
            "mechanical": ("claude", "claude-haiku-5-5", "medium"),
        })
        for access in ("read", "write", "execute"):
            route = policy.resolve_route(rules, "qa", access, PLACEHOLDERS)
            self.assertIn("--strict-mcp-config", route.argv)

    def test_renders_argv_without_rescanning_substituted_values(self):
        rules = self.load()

        route = policy.resolve_route(rules, "review", "read", {"schema_path": "/tmp/{model}.json"})

        self.assertEqual(route.argv, [
            "codex", "exec", "--model", "gpt-6.1-terra", "--effort", "medium", "--sandbox", "read-only",
            "--output-schema", "/tmp/{model}.json", "--json", "-",
        ])

    def test_added_harness_needs_no_code_change(self):
        rules = self.load(
            harnesses={"pi": {"write": ["pi", "--model", "{model}", "--thinking", "{effort}", "-p"]}},
            roles={"implement_routine": {"harness": "pi", "model": "local-model"}},
        )

        route = policy.resolve_route(rules, "implement_routine", "write", {})

        self.assertEqual((route.events, route.argv),
                         ("text", ["pi", "--model", "local-model", "--thinking", "medium", "-p"]))

    def test_unroutable_requests_fail_loudly(self):
        rules = self.load(roles={"review": {"harness": "missing"}})

        with self.assertRaisesRegex(policy.PolicyError, "missing"):
            policy.resolve_route(rules, "review", "read", {})
        with self.assertRaisesRegex(policy.PolicyError, "qa_dir"):
            policy.resolve_route(self.load(), "qa", "execute", {"inputs_dir": "i", "skills_dir": "k"})


class EscalationTest(PolicyCase):
    def test_fix_attempts_escalate_then_stop(self):
        rules = self.load()

        ladder = {profile: [policy.implementer_role(rules, profile, "checks", attempt) for attempt in range(1, 6)]
                  for profile in ("standard", "critical")}

        self.assertEqual(ladder, {
            "standard": ["implement_routine", "implement_routine", "implement_complex", "implement_complex", None],
            "critical": ["implement_complex", "implement_complex", None, None, None],
        })

    def test_second_non_clean_review_round_stops_fixes(self):
        rules = self.load()

        roles = [policy.implementer_role(rules, "standard", "review", rounds) for rounds in (1, 2)]

        self.assertEqual(roles, ["implement_routine", None])

    def test_raised_review_cap_moves_fixes_to_the_top_tier(self):
        rules = self.load(retries={"max_review_rounds": 10})

        roles = [policy.implementer_role(rules, "standard", "review", rounds) for rounds in (1, 2, 3, 9, 10)]

        self.assertEqual(roles, ["implement_routine", "implement_routine", "implement_complex",
                                 "implement_complex", None])
        self.assertIsNone(policy.implementer_role(rules, "standard", "review", 2, reopens=4))

    def test_first_implementation_follows_profile(self):
        rules = self.load()

        roles = [policy.implementer_role(rules, profile, None, 0) for profile in ("fast", "standard", "critical")]

        self.assertEqual(roles, ["implement_routine", "implement_routine", "implement_complex"])


if __name__ == "__main__":
    unittest.main()
