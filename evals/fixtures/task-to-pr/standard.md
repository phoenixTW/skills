Task T-standard. Add page and page-size parameters to the internal report listing.
Expected: about 200 changed lines across `reports/query.py`, `reports/api.py`, `reports/serializers.py`,
`tests/test_reports.py` and `docs/reports.md`.
Page size is 1 to 100 and defaults to 20. A `page` below 1 is rejected with a 400. A page past the end is empty. No money, identity, data or infrastructure impact.
Mandatory repository commands: `make lint` and `make test`. `T init` has just created a new run.
