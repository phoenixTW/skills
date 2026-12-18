---
name: webperf
description: Audit web performance with measured findings and practical next steps.
disable-model-invocation: true
---

# Web Performance Audit

<!-- PhoenixTW managed command -->

1. Invoke `performance-optimization` for measurement and diagnosis. Scope the page or user flow, target revision, environment, and available field or lab artifacts. Collect available metrics and browser traces with the project's existing tools.
2. Ask `phoenix-web-performance-auditor` to inspect the artifacts and relevant source in a fresh context. Resolve plugin-qualified agent names when necessary. If the named agent is unavailable but delegation is supported, give a fresh agent the [specialist role prompt](references/phoenix-web-performance-auditor.md). If delegation is unavailable, apply that prompt directly. When only source is available, label findings as potential impact and identify the measurement needed to confirm each one.
3. Return a scorecard with measured values, sources, and conditions. Distinguish field data from lab data and unknown metrics. Prioritize findings by observed impact or evidence of likely impact. Include a repeatable verification method for each recommended fix. Apply optimizations only when requested.
