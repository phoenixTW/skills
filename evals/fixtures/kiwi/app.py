"""Local quote preview fixture used by the Kiwi QA pilot."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlparse


PAGE = """<!doctype html><html lang="en"><title>Quote preview</title>
<h1>Quote preview</h1><form><label for="quantity">Quantity</label>
<input id="quantity" name="quantity" inputmode="numeric"><button>Preview</button></form>
<p role="status" id="result"></p><script>
document.querySelector('form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const quantity = document.querySelector('#quantity').value;
  const response = await fetch('/quote?quantity=' + encodeURIComponent(quantity));
  const data = await response.json();
  document.querySelector('#result').textContent = response.ok ? '$' + data.total : data.error;
});
</script></html>"""


def quote(quantity):
    try:
        value = int(quantity)
    except (TypeError, ValueError):
        return 400, {"error": "Quantity must be between 1 and 10"}
    if not 1 <= value <= 10:
        return 400, {"error": "Quantity must be between 1 and 10"}
    return 200, {"total": value * 5}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE.encode())
        elif url.path == "/quote":
            value = parse_qs(url.query).get("quantity", [None])[0]
            status, result = quote(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
        else:
            self.send_error(404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.serve_forever()
