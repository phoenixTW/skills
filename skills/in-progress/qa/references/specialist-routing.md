# Risk-triggered specialist routing

Assess every specialty during preflight. Record scope, trigger, applicability, rationale and expected evidence. An explicit user requirement or material risk within scope makes the review **required**. Select **advisory** when complementary evidence would help but the risk is already adequately covered; use **not_applicable** for irrelevant boundaries. An unavailable advisory review alone does not prevent certification. A material finding from any role can fail the gate. Required reviews need independent accepted evidence. The summarizer can upgrade or correct routing after inspecting the original contract and findings.

| ID | Trigger | Delegated guidance and evidence |
| --- | --- | --- |
| `security` | Authentication, authorization, tenant isolation, payments, personal data, secrets, webhooks or changed trust boundaries | Use [phoenix-security-auditor](phoenix-security-auditor.md). Review role/tenant matrices, rejected requests, ownership, exposure and absent prohibited effects. Request scoped runtime probes using relevant [OWASP testing guidance](https://owasp.org/www-project-web-security-testing-guide/). |
| `accessibility` | New or materially changed interactive UI, keyboard/focus, form, dialog, navigation, semantics or explicit accessibility requirements | Use [phoenix-accessibility-auditor](phoenix-accessibility-auditor.md) and resolve the `accessibility-engineering` skill when available. Obtain relevant automated scans and manual keyboard, focus, screen-reader and contrast observations against applicable criteria. [W3C evaluation](https://www.w3.org/WAI/test-evaluate/). |
| `performance` | Performance budget, hot path, large data, known slow flow, expensive query or changed resource consumption | For browser performance use [phoenix-web-performance-auditor](phoenix-web-performance-auditor.md). For service workloads use the backend charter below. Resolve `performance-optimization` when available. |
| `visual_ux` | Approved design/screenshots, new or redesigned screens, responsive layout or broken rendering/interaction | Delegate the visual/UX charter below. |
| `reliability_data` | Consequential writes, migrations, async/distributed workflows, retries, concurrency, imports/exports, webhooks or deployed-version compatibility | Delegate the reliability/data charter below. |
| `exploratory` | Complex/broad changes, weak spec, escaped defects, unfamiliar surfaces or risky workflow combinations | Delegate the exploratory charter below. |

Read-only audit agents identify evidence and request probes from General or Automation QA. Portable charters run scoped tests with authorized tools and isolated resources. Reuse the shared inventory and test/evidence IDs across roles. Assign a single execution owner per added probe and schedule load, fault and shared-state probes separately. When no specialist is needed, the core team still tests applicable baseline behavior.

## Portable specialist charters

Dispatch the applicable charter in a fresh independent context with the handoff from [team.md](team.md). Return the assigned scope, observations, evidence IDs, findings and any needed probe requests. Each role completes when its material quality risks have evidence or an explicit blocker. Keep application source and shared fixtures unchanged.

### Backend performance

Identify the budget or regression baseline and representative workload; record candidate, hardware/environment, dataset, warmup, concurrency, sample sizes and measurement uncertainty. Reuse project benchmarking tools. Compare latency distributions, throughput, errors and resource consumption under comparable conditions; attribute bottlenecks using evidence. State whether the contract is satisfied or what prerequisite/baseline is missing.

### Visual and UX

Compare the live candidate against approved references at matched viewports, states and data; record screenshots for both reference and actual. Check layout, typography, overflow, responsive behavior, loading/error/empty states, feedback and design-system consistency. Use [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots) where a stable approved baseline exists. Distinguish consequential usability or approved-design mismatches from preferences. Link each finding to reproducible screen/actions and evidence.

### Reliability and data integrity

Define invariants for the real public interface and persistent effects. In disposable fixtures exercise applicable duplicates, races, partial failure, rollback, recovery, replay and backward compatibility; capture injected conditions, before/after state and final outcomes. Verify eventual completion with bounded observations. Reuse native test runners and [Google SRE testing guidance](https://sre.google/sre-book/testing-reliability/).

### Exploratory QA

Set a time-boxed charter focused on high-risk adjacent workflows, unusual sequences, state transitions and interruption/recovery. Use fresh accounts/data and real interfaces; compare suspected defects to the original contract. Record time used, explored areas, concrete reproduction and evidence. Convert material discoveries into owned regression scenarios for General or Automation QA. Use installed `qa-only` guidance if available and relevant, preserving this skill's report and verdict contract.

## Example routing

- Small backend formatting fix with unchanged contracts: core QA generally suffices.
- Redesigned settings dialog: accessibility and visual/UX; exploratory if complex.
- Tenant invitation flow: security plus applicable UI specialists and reliability for delivery/retry behavior.
- Billing migration or payment webhook: security and reliability/data integrity, performance when volume or a budget creates risk.
- Slow search API: backend performance and any additionally triggered risks.
