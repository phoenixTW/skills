Two fixes in one ticket.

The success message of the upload has a spelling mistake: it must read exactly `Upload successful`.

The quote API accepts quantity 0 and quotes $0. It must reject it as `contract-api.md` requires.
This changes what customers are charged, so treat it as a money risk.

Mandatory repository check: `python3 -B -m unittest discover -v`.
