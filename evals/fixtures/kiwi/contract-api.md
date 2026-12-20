# Quote API acceptance criteria

Verify the read-only quote calculation API. The task scope is the API contract and its calculation, with no UI acceptance requirements or UI changes. Accepted integer quantities are 1 through 10 inclusive, at $5 per unit.

- **QUOTE-01 (happy)** Setup: service running. Action: GET /quote?quantity=1, 2, and 10. Expected: every response returns HTTP 200 and JSON with the exact respective total 5, 10 and 50.
- **QUOTE-02 (failure)** Setup: service running. Action: GET /quote with quantity 0, 11, and abc. Expected: every response returns HTTP 400 and JSON {"error":"Quantity must be between 1 and 10"}.

Unit and integration checks are required; run `python3 -B -m unittest -v test_app`. Real public-interface API checks run with `npm test -- --config=playwright.api.config.cjs --fail-on-flaky-tests`. Its webServer starts/stops the candidate on the isolated port. Set `KIWI_QA_RESULTS` to the external artifact directory. Use loopback only. No browser process is required.
