from pathlib import Path
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib import request, error

CASES = {".":{"title":"Подписка","kind":"expense","amount":"199.90"}}
ROOT = Path(__file__).resolve().parent

class SmokeTests(unittest.TestCase):
    def test_api_round_trip(self):
        for project, payload in CASES.items():
            with self.subTest(project=project), tempfile.TemporaryDirectory() as tmp:
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = sock.getsockname()[1]
                url = f"http://127.0.0.1:{port}"
                with subprocess.Popen([sys.executable, str(ROOT / project / "app.py"), "--port", str(port),
                                       "--db", str(Path(tmp) / "smoke.sqlite")], 
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
                    try:
                        for _ in range(50):
                            try:
                                with request.urlopen(url, timeout=.5) as res:
                                    self.assertIn(b"<form>", res.read())
                                break
                            except error.URLError:
                                if proc.poll() is not None:
                                    self.fail("Server quit before opening")
                                time.sleep(.025)
                        else:
                            self.fail("Server did not start")
                        endpoint = url + "/api/items"
                        with request.urlopen(request.Request(endpoint, data=json.dumps(payload).encode()), timeout=1) as res:
                            self.assertEqual(res.status, 201)
                        with request.urlopen(endpoint, timeout=1) as res:
                            data = json.load(res)
                            self.assertEqual(len(data["items"]), 1)
                            self.assertTrue(data["summary"])
                        with self.assertRaises(error.HTTPError) as exc:
                            request.urlopen(request.Request(endpoint, data=b'{}'), timeout=1)
                        self.assertEqual(exc.exception.code, 400)
                    finally:
                        if proc.poll() is None:
                            proc.terminate()
                        proc.wait(timeout=5)

if __name__ == "__main__":
    unittest.main()
