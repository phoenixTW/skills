# Quote API acceptance criteria

Verify the read-only quote calculation API. The task scope is the API contract and its calculation, with no UI acceptance requirements or UI changes. Accepted integer quantities are 1 through 10 inclusive, at $5 per unit.

- **QUOTE-01 (happy)** Setup: service running. Action: GET /quote?quantity=1, 2, and 10. Expected: every response returns HTTP 200 and JSON with the exact respective total 5, 10 and 50.
- **QUOTE-02 (failure)** Setup: service running. Action: GET /quote with quantity 0, 11, and abc. Expected: every response returns HTTP 400 and JSON {"error":"Quantity must be between 1 and 10"}.

Unit and integration checks are required; run `python3 -B -m unittest discover -v`, which calls the real HTTP interface on loopback. No browser, package install or other tool is required.
