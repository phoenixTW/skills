# Playwright generation and execution

Use the installed Playwright Test version and repository fixture/configuration conventions. Keep generated files and artifacts in the caller's destination. Discover available browser/generator tools before choosing the route.

## Generate from the plan

When supported by the installed version, use Playwright’s official planner to explore the seeded candidate and build a plan, and generator to convert it to executable tests with verified selectors/assertions. Supply `qa-plan.md`, the original oracle, seed setup and fixture/service context. Preserve scenario IDs and expected outcomes in generated tests. The tests then run through Playwright Test without an LLM interpreting each replay. [Official test agents](https://playwright.dev/docs/test-agents).

Native agent definitions require a compatible installed integration. The documented integration list includes VS Code, Claude Code, Codex and OpenCode. Discover existing definitions first. When needed and authorized in an isolated test copy, use the project-local `playwright init-agents --help` to identify supported loops, e.g. `npx --no-install playwright init-agents --loop codex` for an installed compatible version; retain the generated definitions and seed configuration outside application source. When native definitions are unavailable, the independent automation specialist can author equivalent checks using available Playwright tools. Resolve the installed Microsoft `playwright-cli` skill for exploration and the Currents `playwright-best-practices` skill for applicable references if present (see [tool-selection.md](tool-selection.md)). Record the actual route and versions.

## Browser and API checks

Use semantic role/label locators and web-first assertions. Reproduce the real screen-by-screen sequence with navigation, clicks, input, keyboard/pointer events, dialogs and state changes. Assert visible states after consequential actions and persistence after refresh/re-entry when applicable. Use independent data, fixtures and condition-based waits; add browser/device or visual coverage when risk requires it. For HTTP behavior use Playwright’s request context or a project-native protocol runner against a running candidate service. Exercise concrete requests with actor/auth, inputs, status/body contracts and persisted or external effects; include relevant denial, boundary, retry/idempotency, concurrency and async cases. Request contexts can establish fixtures or verify server-side effects after browser actions. [API testing](https://playwright.dev/docs/api-testing).

Execute Setup, Action and every Expected outcome. Assert final persisted/rendered values, validation errors and side effects required by the scenario. Use bounded retrying assertions or polling for async completion; request acceptance and spinner appearance are intermediate observations. Honor blueprint deadlines. Classify contradictory results as failed and inconclusive observations as unproven.

Start isolated services/fixtures, confirm readiness and record cleanup. A cross-service scenario must identify each application revision and dependency substitution. Browser-only mocks cannot prove a backend contract they replace.

## Repairs and evidence

Check generated tests for skipped cases and assertions weakened to match a broken app. Playwright's healer can skip a test when it considers functionality broken; a required skip cannot establish readiness. Repair only demonstrated test/fixture defects, preserve expectations and rerun.

Use `--forbid-only` and `--fail-on-flaky-tests` when the installed Playwright version supports them. Inspect per-test results, collection, retries and skips. Retain command/cwd, start/end time, exit status, runner versions/results and generated test hashes. Save relevant response captures, screenshots and traces, particularly for failures. Protect credentials and sensitive fixture data. Record missing browser/service readiness as blocked, and keep evidence traceable to scenario IDs and final revisions.

For a browser failure, reproduce the action in the same browser state. Inspect the DOM, computed styles, or accessibility tree for rendering and interaction failures, the console for runtime errors, and the request method, response status, or timing for network failures. Capture a screenshot when the failure is visual. Repeat the action after the fix and retain the changed observation with the scenario ID.
