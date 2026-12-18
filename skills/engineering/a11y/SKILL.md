---
name: a11y
description: Audit accessibility for a web interface and report evidence and remediation.
disable-model-invocation: true
---

# Accessibility Audit

<!-- PhoenixTW managed command -->

1. Invoke `accessibility-engineering` and establish the revision, routes, states, browser, and applicable criteria. Gather available automated audit artifacts and manual keyboard or assistive-technology evidence in the current session.
2. Ask `phoenix-accessibility-auditor` to review the scoped source and collected evidence in a fresh context. If the harness lacks that agent, perform the review directly using the same skill. With only source available, report potential violations and the manual checks still needed.
3. Return the audit scope, findings ranked by user impact, evidence and applicable WCAG criteria, recommended fixes, and untested checks. Audit source remains read-only by default. Apply fixes only when the user requests remediation, then repeat the affected checks.
