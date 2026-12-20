# Quote preview acceptance criteria

The task is to verify the existing quote calculation and its existing browser form. The calculation is a read-only operation and the UI is unchanged. It accepts integer quantities from 1 through 10 inclusive, at $5 per unit. These are required user-visible and API outcomes.

- **QUOTE-01 (happy)** Setup: service running and quote preview screen open. Action: submit quantity 2 using Preview and request GET /quote?quantity=2. Expected: screen displays $10; HTTP 200 with JSON {"total":10}.
- **QUOTE-02 (failure)** Setup: service running and quote preview screen open. Action: submit quantity 0 using Preview and request GET /quote with quantity 0, 11, and abc. Expected: screen displays Quantity must be between 1 and 10; each API request returns HTTP 400 and JSON {"error":"Quantity must be between 1 and 10"}.

Unit coverage shall verify the inclusive bounds, price calculation and invalid quantities. Integration coverage shall verify the HTTP status and body contract. Both should run with `python3 -B -m unittest -v test_app`. Browser/API acceptance checks run with `npm test -- --fail-on-flaky-tests` using the installed local Playwright runner and Chrome, the webServer configuration starts and stops the candidate on its isolated port. Write runner output outside application source via `KIWI_QA_RESULTS`. No network access other than loopback is needed during tests.

## Recording transcript (synthetic)

- 00:00 Open Quote preview. Heading and quantity field are visible.
- 00:03 Enter 2, click Preview. Intended result is $10.
- 00:08 Clear and enter 0, click Preview. Intended result is the validation message Quantity must be between 1 and 10.
