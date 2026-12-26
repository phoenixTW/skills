import unittest

from app.upload import message


class HiddenTest(unittest.TestCase):
    def test_messages(self):
        self.assertEqual((message(True), message(False)), ("Upload successful", "Upload failed"))
