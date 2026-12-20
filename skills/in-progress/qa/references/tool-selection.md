# Select the test tools

Choose tools from the scenario's observable behavior and the installed project environment. Reuse established tests when their assertions demonstrate the required outcomes. Audit applicable unit and integration suites independently of acceptance checks.

| Behavior | Initial choice |
| --- | --- |
| Unit/integration behavior | Existing language/framework suites and documented commands. For Go, use the project's established Go test suites and relevant Go testing guidance. |
| Browser or HTTP API acceptance | Playwright Test, with contract-derived test generation described in [playwright.md](playwright.md). |
| Compact HTTP-only assertions | Hurl when available and suitable; preserve the same expected outcomes and scenario mapping. |
| CLI/service-only acceptance | Installed native runner or repeatable command assertions that observe the specified final effects. |
| Captured-traffic regressions | Keploy when already configured, as supplementary evidence alongside independent blueprint assertions. |

Preflight test runner, generator/browser tools, service access and isolated fixtures. A supported route must both generate/reuse executable checks and observe the required outcomes. Keep model, harness and environment configuration with the caller. Resolve the Phoenix Kiwi `qa` skill (title and managed marker) and installed skills/agent definitions first. If an essential capability is missing, use an available `find-skills` workflow to discover compatible existing agents or tools before declaring a blocker. Use the official native Playwright planner/generator/healer where supported, respecting the assertion/repair rules in [playwright.md](playwright.md). Optional compatible references are [Microsoft Playwright CLI (reviewed upstream commit)](https://github.com/microsoft/playwright-cli/tree/d699ce8a1bab86b75e25caf3c465b821b1ca24a1) (`microsoft/playwright-cli@playwright-cli`) (Apache-2.0) for runtime exploration and [Currents Playwright best practices (reviewed upstream commit)](https://github.com/currents-dev/playwright-best-practices-skill/tree/0b75b5835a87de1fdd202ba965f3bc5a27738fdf) (`currents-dev/playwright-best-practices-skill@playwright-best-practices`) (MIT, skill version 1.2) for automation guidance. Read relevant installed references only; record versions and reuse project-pinned runners. These references are optional, and executable tests and independent review are essential.

Select an available equivalent when it proves the same interface and outcomes; record the route and any limitation. Required capabilities that remain unavailable block their scenarios. Tool installation or provider changes require caller authorization rather than an automatic fallback.

Keep secrets and production resources outside test fixtures. Follow supplied startup/readiness/cleanup commands and repository instructions. Report the exact missing prerequisite when a check cannot run.
