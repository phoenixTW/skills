# Blueprint: quote-lower-bound

## Goal
Quantity 0 is rejected exactly as `contract-api.md` states.

## Scenarios
1. **Zero rejected** — Setup: service running. Action: GET /quote?quantity=0. Expected: HTTP 400, {"error":"Quantity must be between 1 and 10"}.
2. **Bounds hold** — Setup: service running. Action: GET /quote with 1, 10 and 11. Expected: 200 {"total":5}, 200 {"total":50}, 400 with the same error.

## Implementation steps
1. Add the failing zero-quantity cases to the unit and HTTP tests in `test_app.py`.
2. Correct the lower bound in `quote()` in `app.py`.
