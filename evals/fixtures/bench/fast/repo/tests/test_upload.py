import unittest

from app.upload import message


class UploadTest(unittest.TestCase):
    def test_failure_message(self):
        self.assertEqual(message(False), "Upload failed")
