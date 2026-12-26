import unittest

from upload_message import message


class UploadTest(unittest.TestCase):
    def test_failure_message(self):
        self.assertEqual(message(False), "Upload failed")
