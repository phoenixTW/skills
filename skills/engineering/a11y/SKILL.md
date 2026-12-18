---
name: a11y
description: Audit accessibility for a web interface and report evidence and remediation.
disable-model-invocation: true
---

# Accessibility Audit

<!-- PhoenixTW managed command -->

1. Invoke `accessibility-engineering` and establish the revision, routes, states, browser, and applicable criteria. Gather available automated audit artifacts and manual keyboard or assistive-technology evidence in the current session.
2. Ask `phoenix-accessibility-auditor` to review the scoped source and collected evidence in a fresh context. Resolve plugin-qualified agent names when necessary. If the named agent is unavailable but delegation is supported, give a fresh agent the [specialist role prompt](references/phoenix-accessibility-auditor.md). If delegation is unavailable, apply that prompt directly. With only source available, report potential violations and the manual checks still needed.
3. Return the audit scope, findings ranked by user impact, evidence and applicable WCAG criteria, recommended fixes, and untested checks. Audit source remains read-only by default. Apply fixes only when the user requests remediation, then repeat the affected checks.
