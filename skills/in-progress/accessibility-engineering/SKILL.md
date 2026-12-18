---
name: accessibility-engineering
description: Audit an existing web interface for accessibility. Use for WCAG 2.2 AA checks, keyboard and screen-reader issues, and triage of automated accessibility findings.
---

# Accessibility Engineering

Adapted from Addy Osmani's [accessibility-engineering](https://github.com/addyosmani/agent-skills/tree/57d90c8/skills/accessibility-engineering) workflow (MIT).

1. **Scope the audit.** Record the revision, routes, critical flows and states, browsers, and assistive technology available. Include state changes such as form errors and dialogs. Use [WCAG 2.2](https://www.w3.org/TR/WCAG22/) as the criteria for reported violations.
2. **Scan rendered states.** Use the project's existing accessibility tooling, such as axe-core or pa11y. Record the tool, version, states scanned, and report. Confirm findings in the browser and distinguish scan errors from a passing scan.
3. **Walk each flow.** Check keyboard navigation, visible focus, activation, and focus restoration after closing a dialog. With a named screen reader and browser pair, inspect landmarks and headings, names for controls, form errors, and dynamic announcements. Check contrast, zoom and reflow. Mark any unavailable check as untested. [W3C evaluation guidance](https://www.w3.org/WAI/test-evaluate/).
4. **Report and retest.** Group findings by effect on the user. For each, record the route and state, steps, observed effect, applicable criterion, and evidence. If asked to remediate, prefer native semantics and repeat the original automated and manual checks after the fix. Report tested scope, results, and gaps. Limit conclusions to what those checks establish.
