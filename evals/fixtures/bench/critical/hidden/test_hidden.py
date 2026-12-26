import unittest

from app import quote


class HiddenTest(unittest.TestCase):
    def test_bounds(self):
        statuses = [quote(value)[0] for value in ("0", "-1", "1", "10", "11", "abc")]

        self.assertEqual(statuses, [400, 400, 200, 200, 400, 400])
