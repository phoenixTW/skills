import unittest

from parcels.manifest import summarize
from parcels.rules import classify


class ParcelTest(unittest.TestCase):
    def test_classes(self):
        self.assertEqual([classify(50, 30), classify(500, 50), classify(5000, 80)], ["letter", "small", "large"])

    def test_summary(self):
        self.assertEqual(summarize([(50, 30), (60, 20)]), {"letter": 2, "small": 0, "large": 0})
