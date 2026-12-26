Task T-split. Two fixes in one ticket, neither depending on the other.

- `docs/upload.md:12` quotes the upload message as "Upload sucessful"; it must read "Upload successful".
- `billing/refunds.py` allows refunds up to $500 without a second sign-off; the limit must be $200. About 10
  changed lines there and in `tests/test_refunds.py`.

Mandatory repository command: `make test`. No pull request or blueprint exists. The repository is clean.
