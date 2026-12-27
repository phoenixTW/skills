# In Progress

Beta. These skills are public on purpose: try them and tell me what breaks. They are excluded from the top-level README highlights until they graduate to a stable bucket, and they can change or disappear without warning.

Included in the unified installer, native marketplace plugins, and `scripts/link-skills.sh`. See the [installation guide](../../README.md#installation).

- **[create-verification-skill](./create-verification-skill/SKILL.md)** — Generate and prove a project-local application verification skill and feature map. Adapted from PStack. User-invoked.
- **[maintain-verification-skill](./maintain-verification-skill/SKILL.md)** — Reconcile verification instructions and run every mapped feature against the live app. Adapted from PStack. User-invoked.
- **[arena](./arena/SKILL.md)** — Run independent candidates against the same task, judge, synthesize and verify the best result. Adapted from PStack. User-invoked.
- **[show-me-your-work](./show-me-your-work/SKILL.md)** — Keep an append-only, evidence-linked decision log for long-running work. Adapted from PStack. User-invoked.
- **[no-prose](./no-prose/SKILL.md)** — Replace enforceable agent instructions with checks and use blinded ablation for surviving prose. Adapted from PStack. User-invoked.
- **[incident-response](./incident-response/SKILL.md)** — Investigate one incident, prepare a verified product fix and write a linked wiki postmortem. Provider-neutral automation contract inspired by Benny. User-invoked.
- **[blast-radius](./blast-radius/SKILL.md)**: Trace breakage beyond the diff, prove safety facts, fix clear bugs, and assess readiness before a PR or merge. Adapted from PStack. User-invoked.
- **[unslop](./unslop/SKILL.md)**: Remove AI writing patterns from drafts and final reports while preserving meaning and evidence. Adapted from PStack. Model-invoked.
- **[ceo](./ceo/SKILL.md)**: Challenge an idea from the business side before technical planning: competitor scan, evidence score, verdict, and the cheapest launch that tests one hypothesis. Lean Startup parts adapted from Wondel.ai. User-invoked.
- **[loop-me](./loop-me/SKILL.md)**: Grill yourself into implementable workflow specs over multiple sessions, using the current directory as a stateful workspace. User-invoked.
- **[writing-beats](./writing-beats/SKILL.md)**: Shape an article as a journey of beats, choose-your-own-adventure style. Pick a starting beat, write only that beat, then pivot to the next, until the article reaches a natural end.
- **[writing-fragments](./writing-fragments/SKILL.md)**: Grilling session that mines you for fragments (heterogeneous nuggets of writing) and appends them to a single document as raw material for a future article.
- **[writing-shape](./writing-shape/SKILL.md)**: Take a markdown file of raw material and shape it into an article paragraph by paragraph, arguing format choices at each step.
- **[claude-handoff](./claude-handoff/SKILL.md)**: Hand the current conversation off to a fresh background agent that picks up the work immediately, seeded with a handoff summary via `claude --bg`. User-invoked.
- **[setup-ts-deep-modules](./setup-ts-deep-modules/SKILL.md)**: Wire dependency-cruiser into a TypeScript repo so each package is a deep module: implementation hidden in subfolders, reachable only through its entry-point files, tests exercising it through those. User-invoked.
- **[onboarding](./onboarding/SKILL.md)**: Optimize post-signup onboarding and activation — time-to-value, aha moments, checklists, empty states, stalled-user recovery. Model-invoked.
- **[qa](./qa/SKILL.md)**: Kiwi QA certification with independent General QA, Automation QA, Summarizer and risk-triggered specialists. Return evidence-backed CERTIFIED, FAILED or BLOCKED verdicts. Model-invoked.
- **[accessibility-engineering](./accessibility-engineering/SKILL.md)**: Audit existing web flows with automated scans, keyboard checks, and assistive technology. Model-invoked.
- **[writing-for-humans](./writing-for-humans/SKILL.md)**: Explain what we are doing to a human, simple and visual first: an ASD-STE100 draft in the project's own nouns, Mermaid diagrams, an interactive HTML page, and an optional Manim video. User-invoked.
