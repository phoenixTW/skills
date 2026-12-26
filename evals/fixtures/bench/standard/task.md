Add an `oversize` parcel class.

- A parcel is `oversize` when its longest side is over 120 cm or its weight is over 30000 g. This wins over every other class.
- Its label reads exactly `OVERSIZE - two person lift`.
- The manifest summary always has an `oversize` count, including zero.
- The README lists the class and its limits.

Parcel classes affect handling only; no prices are involved.

Mandatory repository check: `python3 -B -m unittest discover -s tests`.
