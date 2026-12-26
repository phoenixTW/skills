import unittest
from pathlib import Path

from parcels.labels import label
from parcels.manifest import summarize
from parcels.rules import classify


class HiddenTest(unittest.TestCase):
    def test_limits_are_exclusive(self):
        results = [classify(5000, 120), classify(5000, 121), classify(30000, 80), classify(30001, 80),
                   classify(50, 121)]

        self.assertEqual(results, ["large", "oversize", "large", "oversize", "oversize"])

    def test_label_and_summary(self):
        self.assertEqual(label("oversize"), "OVERSIZE - two person lift")
        self.assertEqual(summarize([]), {"letter": 0, "small": 0, "large": 0, "oversize": 0})

    def test_readme(self):
        readme = Path("README.md").read_text()

        self.assertTrue("oversize" in readme and "120" in readme)
