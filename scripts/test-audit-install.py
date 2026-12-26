#!/usr/bin/env python3
"""Check audit command installation and conflict handling in temporary destinations."""

import os
import subprocess
import shutil
import sys
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AuditInstallTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="phoenix-audit-install-")
        self.addCleanup(self.temporary.cleanup)
        self.stage = Path(self.temporary.name)
        fzf = self.stage / "fzf"
        fzf.write_text(
            '#!/usr/bin/env bash\n'
            'awk -F: -v wanted="$PHOENIX_TEST_SELECTION" '
            "'index(\",\" wanted \",\", \",\" $2 \",\") {print}'\n",
            encoding="utf-8",
        )
        fzf.chmod(0o755)

    def install(self, host, selection):
        home = Path.home()
        custom_option = 1 + sum((home / name).is_dir() for name in (".claude", ".pi", ".cursor", ".grok", ".qwen"))
        custom_option += int((home / ".codex").is_dir() or (home / ".agents").is_dir())
        destination = self.stage / host
        env = dict(os.environ, PATH=f"{self.stage}:{os.environ['PATH']}", PHOENIX_TEST_SELECTION=selection)
        result = subprocess.run(
            ["bash", "install.sh", "--interactive"], cwd=ROOT, env=env,
            input=f"{custom_option}\n{destination}\n1\n", text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return destination

    def test_claude_ship(self):
        destination = self.install(".claude", "ship")
        self.assertEqual({p.name for p in (destination / "skills").iterdir()}, {"ship", "shipping-and-launch"})
        self.assertEqual({p.stem for p in (destination / "agents").glob("*.md")}, {
            "phoenix-code-reviewer", "phoenix-security-auditor", "phoenix-test-engineer",
        })

    def test_codex_audits(self):
        destination = self.install(".agents", "a11y,webperf")
        self.assertEqual({p.name for p in (destination / "skills").iterdir()}, {
            "a11y", "webperf", "accessibility-engineering", "performance-optimization",
        })
        self.assertEqual({p.stem for p in (self.stage / ".codex/agents").glob("*.toml")}, {
            "phoenix-accessibility-auditor", "phoenix-web-performance-auditor",
        })

    def test_preserves_custom_files(self):
        destination = self.stage / ".claude"
        command = destination / "skills/ship/SKILL.md"
        dependency = destination / "skills/shipping-and-launch/SKILL.md"
        agent = destination / "agents/phoenix-code-reviewer.md"
        for path in (command, dependency, agent):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("custom content\n", encoding="utf-8")
        self.install(".claude", "ship")
        result = subprocess.run(
            ["bash", "scripts/install-agents.sh", "claude", str(agent.parent), "copy", agent.stem],
            cwd=ROOT, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        for path in (command, dependency, agent):
            self.assertEqual(path.read_text(encoding="utf-8"), "custom content\n")


    def run_cli(self, *args, command=None, selection=None):
        home = self.stage / "home"
        home.mkdir(exist_ok=True)
        pi = self.stage / "pi"
        pi.write_text(
            '#!/usr/bin/env bash\n'
            'if [[ "$1" == list ]]; then\n'
            '  if [[ -f "$HOME/pi-installed" ]]; then echo "  npm:pi-subagents"; fi\n'
            'elif [[ "$1 $2" == "install npm:pi-subagents" ]]; then\n'
            '  echo installed >> "$HOME/pi-installed"\n'
            'else exit 1; fi\n',
            encoding="utf-8",
        )
        pi.chmod(0o755)
        env = dict(os.environ, HOME=str(home), CODEX_HOME=str(home / ".codex"),
                   CLAUDE_CONFIG_DIR=str(home / ".claude"),
                   PI_CODING_AGENT_DIR=str(home / ".pi/agent"),
                   PATH=f"{self.stage}:{os.environ['PATH']}")
        result = subprocess.run(
            [*(command or ["bash", str(ROOT / "install.sh")]), *args],
            cwd=self.stage, env=env, capture_output=True, text=True, input=selection if selection is not None else "",
        )
        return home, result

    def assert_all_harnesses(self, home):
        expected = {
            path.parent.name
            for category in ("engineering", "productivity", "in-progress")
            for path in (ROOT / "skills" / category).glob("*/SKILL.md")
        }
        for directory in (".claude", ".agents", ".grok", ".qwen", ".pi/agent"):
            self.assertEqual({p.name for p in (home / directory / "skills").iterdir()}, expected)
            self.assertTrue((home / directory / "skills/ship/references/phoenix-code-reviewer.md").is_file())
        agents = {p.stem for p in (ROOT / "agents").glob("phoenix-*.md")}
        for directory, extension, source in (
            (".claude", "md", ROOT / "agents"),
            (".codex", "toml", ROOT / "agents/codex"),
            (".grok", "md", ROOT / "agents/grok"),
            (".qwen", "md", ROOT / "agents/qwen"),
            (".pi/agent", "md", ROOT / "agents/pi"),
        ):
            target = home / directory / "agents"
            self.assertEqual({p.stem for p in target.glob(f"*.{extension}")}, agents)
            for path in target.glob(f"*.{extension}"):
                self.assertEqual(path.read_bytes(), (source / path.name).read_bytes())
        self.assertEqual((home / "pi-installed").read_text(), "installed\n")

    def test_multi_harness_install(self):
        args = ("--all", "--agent", "claude-code", "--agent", "codex",
                "--agent", "grokbuild", "--agent", "qwen-code", "--agent", "pi")
        home, result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_all_harnesses(home)
        _, result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_all_harnesses(home)

    def test_selected_skills_and_invalid_arguments(self):
        home, result = self.run_cli("--skill", "ship", "--agent", "grok-build", "--agent", "qwen-code")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for host in (".grok", ".qwen"):
            self.assertEqual({p.name for p in (home / host / "skills").iterdir()}, {"ship", "shipping-and-launch"})
            self.assertEqual(len(list((home / host / "agents").glob("*.md"))), 3)
        _, result = self.run_cli("--all", "--agent", "unknown")
        self.assertNotEqual(result.returncode, 0)

    def test_incident_command_installs_workflow(self):
        home, result = self.run_cli("--skill", "incident-response", "--agent", "codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        skills = home / ".agents/skills"
        self.assertEqual({p.name for p in skills.iterdir()}, {
            "incident-response", "triage", "diagnosing-bugs", "tdd", "codebase-design",
            "coding-standards", "code-review", "blast-radius", "correct", "pr",
            "show-me-your-work", "unslop",
        })
        self.assertTrue((skills / "incident-response/scripts/prepare.py").is_file())
        self.assertTrue((skills / "incident-response/references/postmortem-template.md").is_file())
        self.assertTrue((skills / "show-me-your-work/scripts/log.sh").is_file())

    def test_task_to_pr_installs_workflow_and_companion_skills(self):
        home, result = self.run_cli("--skill", "phoenixtw-task-to-pr", "--agent", "claude-code")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        skills = home / ".claude/skills"
        self.assertEqual({p.name for p in skills.iterdir()}, {
            "phoenixtw-task-to-pr", "create-worktree", "blueprint", "context-engineering", "coding-standards",
            "refactoring", "tdd", "codebase-design", "code-simplification", "code-review", "critique",
            "github-review", "qa", "pr", "accessibility-engineering", "performance-optimization",
        })
        workflow = skills / "phoenixtw-task-to-pr"
        for reference in ("dispatch.md", "execution-contract.md", "github-loop.md", "review.schema.json",
                          "routing.json"):
            self.assertTrue((workflow / "references" / reference).is_file())
        for script in ("brief.py", "dispatch.py", "gates.py", "harness.py", "policy.py", "store.py", "task_state.py"):
            self.assertTrue((workflow / "scripts" / script).is_file())
        installed = subprocess.run([sys.executable, "-B", str(workflow / "scripts/task_state.py"), "--help"],
                                   env=dict(os.environ, HOME=str(home)), capture_output=True, text=True)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertTrue((skills / "critique/references/assessment.md").is_file())
        self.assertTrue((skills / "qa/assets/qa-report.schema.json").is_file())
        self.assertTrue((skills / "qa/assets/qa-review.schema.json").is_file())
        self.assertTrue((home / ".claude/agents/phoenix-qa-general.md").is_file())

    def test_selected_qa_installs_roles_and_portable_prompts(self):
        home, result = self.run_cli("--skill", "qa", "--agent", "claude-code", "--agent", "codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        expected_roles = {"phoenix-qa-general", "phoenix-qa-automation", "phoenix-qa-summarizer",
                          "phoenix-security-auditor", "phoenix-accessibility-auditor", "phoenix-web-performance-auditor"}
        for skill_root, agent_root, extension in ((".claude", ".claude", "md"), (".agents", ".codex", "toml")):
            skills = home / skill_root / "skills"
            self.assertEqual({p.name for p in skills.iterdir()}, {"qa", "accessibility-engineering", "performance-optimization"})
            self.assertEqual({p.stem for p in (home / agent_root / "agents").glob(f"*.{extension}")}, expected_roles)
            for role in expected_roles:
                self.assertTrue((skills / "qa/references" / (role + ".md")).is_file())
        self.assertIn("Bash", (home / ".claude/agents/phoenix-qa-automation.md").read_text())
        self.assertNotIn("Bash", (home / ".claude/agents/phoenix-security-auditor.md").read_text().split("\n---\n")[0])

    def test_qa_collision_is_preserved_and_legacy_upgrade_works(self):
        home, result = self.run_cli("--skill", "qa", "--agent", "codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        path = home / ".agents/skills/qa/SKILL.md"
        path.write_text("# Another QA workflow\n")
        _, result = self.run_cli("--skill", "qa", "--agent", "codex")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(path.read_text(), "# Another QA workflow\n")
        _, result = self.run_cli("--skill", "phoenixtw-task-to-pr", "--agent", "codex")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(path.read_text(), "# Another QA workflow\n")
        path.write_text("# QA from a blueprint\n")
        _, result = self.run_cli("--skill", "qa", "--agent", "codex")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Kiwi — QA certification", path.read_text())

    def test_interactive_harness_selection(self):
        home, result = self.run_cli("--skill", "ship", selection="1,9\n1,2,1\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Select your agent(s)", result.stderr)
        self.assertIn("Invalid selection", result.stderr)
        for directory in (".claude", ".agents"):
            self.assertEqual({p.name for p in (home / directory / "skills").iterdir()},
                             {"ship", "shipping-and-launch"})
        self.assertEqual(len(list((home / ".claude/agents").glob("*.md"))), 3)
        self.assertEqual(len(list((home / ".codex/agents").glob("*.toml"))), 3)
        self.assertEqual(result.stdout.count("Installing for claude"), 1)
        for directory in (".grok", ".qwen", ".pi"):
            self.assertFalse((home / directory).exists())

    def test_interactive_all_harnesses(self):
        home, result = self.run_cli("--all", selection="a\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_all_harnesses(home)

    def test_interactive_cancel_and_eof(self):
        home, result = self.run_cli(selection="q\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(home.iterdir()), [])
        _, result = self.run_cli("--all")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Pass --agent HOST", result.stderr)
        self.assertEqual(list(home.iterdir()), [])


    def test_marketplace_manifests_match_catalog(self):
        load = lambda path: json.loads((ROOT / path).read_text())
        package = load("package.json")
        self.assertEqual(package["name"], "@phoenixtw/skills")
        self.assertEqual(package["publishConfig"]["registry"], "https://npm.pkg.github.com")
        claude = load(".claude-plugin/plugin.json")
        codex = load(".codex-plugin/plugin.json")
        roots = ["./skills/engineering", "./skills/productivity", "./skills/in-progress"]
        self.assertEqual(claude["skills"], roots)
        self.assertEqual(codex["skills"], roots)
        self.assertEqual(claude["version"], package["version"])
        self.assertEqual(codex["version"], package["version"])
        self.assertEqual(set(claude["agents"]), {"./" + str(path.relative_to(ROOT))
                         for path in (ROOT / "agents").glob("phoenix-*.md")})
        for path, manifest in ((".claude-plugin/marketplace.json", claude),
                               (".agents/plugins/marketplace.json", codex)):
            marketplace = load(path)
            self.assertEqual(marketplace["name"], "phoenix-skills")
            self.assertEqual(marketplace["plugins"][0]["name"], manifest["name"])

    @unittest.skipUnless(shutil.which("npm") and shutil.which("npx"), "npm unavailable")
    def test_npx_packaged_install(self):
        packed = subprocess.run(
            ["npm", "pack", "--json", "--pack-destination", str(self.stage)],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        archive = self.stage / json.loads(packed.stdout)[0]["filename"]
        home, result = self.run_cli(
            selection="a\n",
            command=["npx", "--yes", "--offline", "--package", str(archive), "--", "phoenixtw-skills"],
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Select your agent(s)", result.stderr)
        self.assert_all_harnesses(home)


if __name__ == "__main__":
    unittest.main()
