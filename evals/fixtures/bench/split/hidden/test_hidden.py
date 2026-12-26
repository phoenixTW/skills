import unittest

from app import quote
from upload_message import message


class HiddenTest(unittest.TestCase):
    def test_bounds(self):
        statuses = [quote(value)[0] for value in ("0", "-1", "1", "10", "11", "abc")]

        self.assertEqual(statuses, [400, 400, 200, 200, 400, 400])

    def test_messages(self):
        self.assertEqual((message(True), message(False)), ("Upload successful", "Upload failed"))
