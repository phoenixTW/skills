#!/usr/bin/env python3
"""Check audit command installation and conflict handling in temporary destinations."""

import os
import subprocess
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
        custom_option = 1 + sum((home / name).is_dir() for name in (".claude", ".pi", ".cursor"))
        custom_option += int((home / ".codex").is_dir() or (home / ".agents").is_dir())
        destination = self.stage / host
        env = dict(os.environ, PATH=f"{self.stage}:{os.environ['PATH']}", PHOENIX_TEST_SELECTION=selection)
        result = subprocess.run(
            ["bash", "install.sh"], cwd=ROOT, env=env,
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


if __name__ == "__main__":
    unittest.main()
