---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

Use /tdd where possible, at pre-agreed seams.

When a change depends on version-sensitive library or platform behavior, confirm the installed version and applicable official documentation. Cite the source for consequential choices in the handoff and flag behavior you could not confirm.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, use /code-review to review the work.

Commit your work to the current branch.

As you implement this feature, note every taste and design choice you make that I didn’t specify in the prompt. At the end, list them one by one, along with the alternatives you considered.
