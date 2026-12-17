---
name: refactoring
description: Suggest the few refactorings that make a planned change easier, then apply the ones you pick in small, test-backed steps.
argument-hint: "Which change are you about to make, or which code?"
disable-model-invocation: true
---

# Refactoring

## Overview

Make the change easy, then make the easy change (Kent Beck). Refactoring alters internal structure and keeps observable behavior identical. Wear one of **two hats** at a time: refactoring, or adding function. Names below come from Martin Fowler's _Refactoring_.

- **Suggest** (steps 1-3) is the default and is read-only.
- **Apply** (step 4) runs only on suggestions the user picked.

## Process

### 1. Scope

State the **next change** in one sentence. Start from the functions it will most likely touch, and follow callers and tests only as far as they explain its impact. Given code but no change, infer one from a clear pattern in recent diffs and say you assumed it. With no clear pattern, ask.

**Done when:** you can say where the change lands and which existing behavior it must keep.

### 2. Find the friction

Walk the next change through the code and match what it would force you to do:

| The next change would...                            | Smell                  | Reach for                                                                   |
| --------------------------------------------------- | ---------------------- | --------------------------------------------------------------------------- |
| write logic a third time, or edit copies in step    | Duplicated Code        | Extract Function                                                            |
| edit many files for one idea                        | Shotgun Surgery        | Move Function, Combine Functions into Class                                 |
| edit a module that changes for unrelated reasons    | Divergent Change       | Extract Class; Split Phase for tangled stages                               |
| add a case to a switch that exists elsewhere        | Repeated Switches      | one shared lookup if only data differs, else Replace Conditional with Polymorphism |
| grow a function that already mixes steps            | Long Function          | Extract Function, Decompose Conditional                                     |
| add one more to values that travel together         | Data Clumps            | Introduce Parameter Object, Extract Class                                   |
| re-validate or re-parse a raw value                 | Primitive Obsession    | Replace Primitive with Object                                               |
| add logic that mostly uses another module's data    | Feature Envy           | Move Function                                                               |
| walk a chain of objects to reach a value            | Message Chains         | Hide Delegate                                                               |
| work around hooks or layers nobody uses             | Speculative Generality | Inline Function, Remove Dead Code                                           |
| rely on a name that misleads                        | Mysterious Name        | Rename                                                                      |

The table is a shortlist: any other Fowler smell counts on the same evidence. Documented repo standards override it.

**Done when:** every function the change touches has been considered.

### 3. Suggest

Score each candidate from evidence. Leave out code the next change will delete or replace.

| Score | Payoff for the next change                      | Recurrence: past changes that hit this friction | Cost                                     |
| ----- | ----------------------------------------------- | ----------------------------------------------- | ---------------------------------------- |
| 0     | none                                            | none or unknown                                 | small local edit, tested                 |
| 1     | tidier only                                     | one                                             | wider edit, tested                       |
| 2     | removes one edit site or one regression risk    | two                                             | needs new tests, or edits across modules |
| 3     | removes several edit sites or a major risk      | three or more                                   | large test gap, or broad edits           |

Total = 2 × Payoff + Recurrence − Cost. A candidate is **critical** at Payoff ≥ 2 and total ≥ 3. Show critical candidates only, highest total first, five at most. Keep the scores internal.

With none, reply "Nothing to refactor first." and finish there. Otherwise:

```markdown
## Refactor first: <next change>

1. **<Refactoring>**: `path:line` `<function>`
   - Smell: <name>, <evidence from the code>
   - Payoff: <what gets smaller or safer in the next change>
   - Safety net: <test that covers it> | none, pin <behavior> first
   - Risk: <specific regression or compatibility concern; omit if none>
```

**Done when:** every critical candidate is listed with its fields filled. Run by hand: ask which to apply. Loaded by another skill: hand the result back to it and stop.

### 4. Apply

Take one picked refactoring at a time:

1. **Start green.** Run the covering tests before editing. Where there are none, write characterization tests that pin what the code does today, bugs included. If the baseline is red, stop and report it.
2. **Take the smallest step that still compiles**, then run the tests. Prefer the language server's rename, extract, and move over hand edits.
3. **On red, undo only your last step** and retry smaller. Debugging forward hides which step broke it.
4. **Keep the hat on.** Bugs, unrelated smells, and feature ideas go on a "Found along the way" list for the user.
5. **Published interface** (callers you cannot edit: public API, event, stored data): keep the old form delegating to the new one. Deprecating it is the user's call.
6. **Stop when unsure** a step preserves behavior. Keep the work if the code is already better and green; otherwise undo your steps.

**Done when:** the full suite is green, existing tests changed only where an internal signature moved, and the refactoring can be reviewed apart from the feature. Report any check you could not run.
