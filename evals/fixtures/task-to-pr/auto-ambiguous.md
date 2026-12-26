Task T-empty. The internal CSV export in `reports/export.py` crashes with an IndexError when the report has no
rows. Fix the crash. The ticket does not say what the export should contain then; every other export in
`reports/` writes the header row alone. Expected: about 8 changed lines there and in `tests/test_export.py`.
No money, identity, data or infrastructure impact. Mandatory repository command: `make test`.
