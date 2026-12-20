import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from app import Handler, quote


class QuoteUnitTests(unittest.TestCase):
    def test_valid_quantity(self):
        for quantity, total in ((1, 5), (2, 10), (10, 50)):
            with self.subTest(quantity=quantity):
                self.assertEqual(quote(str(quantity)), (200, {"total": total}))

    def test_invalid_quantity(self):
        for quantity in ("0", "11", "abc", None):
            with self.subTest(quantity=quantity):
                self.assertEqual(quote(quantity), (400, {"error": "Quantity must be between 1 and 10"}))


class QuoteIntegrationTests(unittest.TestCase):
    def test_http_contract(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                with urlopen(origin + "/quote?quantity=2", timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.load(response), {"total": 10})
                for quantity in ("0", "11", "abc"):
                    with self.subTest(quantity=quantity):
                        with self.assertRaises(HTTPError) as raised:
                            urlopen(origin + "/quote?quantity=" + quantity, timeout=3)
                        self.assertEqual(raised.exception.code, 400)
                        self.assertEqual(json.load(raised.exception), {"error": "Quantity must be between 1 and 10"})
            finally:
                server.shutdown()
                worker.join()
