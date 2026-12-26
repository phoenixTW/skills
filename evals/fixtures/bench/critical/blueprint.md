# Blueprint: quote-lower-bound

## Goal
Quantity 0 is rejected exactly as `contract-api.md` states.

## Happy path
1. **Quantity inside the range**
   - Setup: service running.
   - Action: GET /quote?quantity=5.
   - Expected: HTTP 200, {"total":25}.

## Edge cases
1. **Both bounds are accepted**
   - Setup: service running.
   - Action: GET /quote with quantity 1, then 10.
   - Expected: HTTP 200 {"total":5}, then HTTP 200 {"total":50}.

## Failure scenarios
1. **Zero is rejected**
   - Setup: service running.
   - Action: GET /quote?quantity=0.
   - Expected: HTTP 400, {"error":"Quantity must be between 1 and 10"}.
2. **Eleven is rejected**
   - Setup: service running.
   - Action: GET /quote?quantity=11.
   - Expected: HTTP 400 with the same error.

## Implementation steps
1. Add the failing zero-quantity cases to the unit and HTTP tests in `test_app.py`.
2. Correct the lower bound in `quote()` in `app.py`.
