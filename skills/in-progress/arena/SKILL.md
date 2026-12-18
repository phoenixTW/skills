---
name: arena
description: "Spawn N parallel candidates at the same task, pick a base, graft the strongest parts of the losers into it. Use for /arena, 'arena this', 'throw it in the arena', or when one attempt at a non-trivial artifact would lock in the wrong shape."
disable-model-invocation: true
metadata:
  credits:
    skill: arena
    author: Lauren Tan
    organisation: PStack
    url: "https://github.com/cursor/plugins/blob/67f6abcbeaa4b549c30f7fd7074424b3f747dcab/pstack/skills/arena/SKILL.md"
---

# Arena

Open a task list using the harness if available, otherwise maintain one in the session, with one entry per phase (Frame, Fan out, Cross-judge, Pick, Graft, Verify) before launching anything.

## Phase A: Frame

Every candidate gets the same prompt, so the prompt is the contract.

1. State the artifact each candidate is producing.
2. Derive the rubric, 3-6 concrete gradeable criteria for what success looks like on *this* task. It is the picker's tool in Phase D. Candidates only see the task.
3. Pick at least two independent runners using the caller's requested models, otherwise the available harness models. Prefer distinct model families when the task involves judgment. If only one family is available, run fresh independent agents with the same contract and report that limitation. If independent agents are unavailable, report the blocker rather than presenting one attempt as an arena.
4. Give each candidate its own output location (a git worktree where possible, otherwise an isolated scratch directory). Each runner owns only that location. Preserve the caller's starting revision and work.

## Phase B: Fan out

Launch all N subagents concurrently within the harness's limits, each with the same task, the path to the shared grounding, its own output path, and instructions to produce the artifact and a short rationale naming the alternatives it considered and what it rejected. Do not disclose another candidate's output or the judging rubric.

If a candidate produces no output, proceed with N-1 and note the dropout. If fewer than two outputs remain, stop the synthesis and report the arena as incomplete.

## Phase C: Cross-judge

After all Phase B candidates complete, spawn one fresh read-only judge, preferably from another vendor than the parent. Give the judge the task, rubric and sanitized candidate paths, without model names. If cross-vendor selection is unavailable, use an independent judge and state the limitation. If no judge can run, record the skipped phase. While you read in Phase D, the judge scores each candidate, by path label, on each rubric criterion and recommends a base.

## Phase D: Pick a base

Read every candidate end to end before picking. Score each against the rubric criterion by criterion, not on holistic feel, and compare with the cross-judge when Phase C ran one. Agreement on the base confirms the pick. Disagreement means one of you is biased or the rubric was ambiguous. Read both rationales before deciding.

Pick the base a future maintainer can extend most easily without breaking invariants. When two feel tied, prefer the cleaner boundary or smaller API, with fewer unnecessary layers.

## Phase E: Graft

Walk each losing candidate once more for what is worth porting into the base, usually one or two things per candidate, not most of it. Fold each graft in by hand, so the result has one coherent design. Don't paste mechanically.

If the candidates converge on one shape, that is strong agreement. Note it and ship the consensus shape. No graft is needed. If they wildly diverge, Phase A was under-specified. Reframe and re-run rather than averaging the divergence.

## Phase F: Verify

Verify the synthesized artifact like any other output, by running the relevant checks against the synthesized artifact. If verification finds a problem the arena missed, either Phase A was wrong (re-frame and re-run) or a candidate caught it and you missed the graft (go back to Phase E). Don't paper over it.

## Outputs

One synthesized artifact in the caller’s requested destination, with a short synthesis note alongside naming the base and why, the cross-judge's verdict or that Phase C skipped the judge, each graft with its source candidate, what was rejected and why, any convergence or dropouts, and the verification result.

## Attribution

Adapted from Lauren Tan’s [PStack arena](https://github.com/cursor/plugins/blob/67f6abcbeaa4b549c30f7fd7074424b3f747dcab/pstack/skills/arena/SKILL.md) for multiple agent harnesses. Upstream MIT terms are retained in [LICENSE](LICENSE).
