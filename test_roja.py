import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import roja


class PlaylistTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.source = self.directory / "private.txt"
        self.rows = json.loads(Path(__file__).with_name("sample.json").read_text(encoding="utf-8"))
        self.log = io.StringIO()

    def generate(self):
        headers = "HTTP/1.1 200 OK\r\nX-List: [example]\r\n\r\n"
        self.source.write_bytes((headers + json.dumps(self.rows)).encode())
        with redirect_stdout(self.log):
            roja.generate(self.source, self.directory)

    def read(self, index):
        return (self.directory / roja.FILES[index]).read_text(encoding="utf-8").splitlines()

    def test_mapping_and_filters(self):
        url = "https://example.invalid/play.php?x=%2f+%20&x=1&e=1"
        self.rows[0]["stream_url"] = url
        self.rows.append(dict(self.rows[1], id=3, category="Tamil"))
        self.generate()
        lines = self.read(0)
        self.assertEqual(lines[:3], ["#EXTM3U", '#EXTINF:-1 tvg-id="001" tvg-name="தமிழ் Demo" group-title="TAMIL",தமிழ் Demo', url])
        self.assertEqual(lines[2::2], [row["stream_url"] for row in self.rows])
        self.assertEqual(self.read(1), lines[:3] + lines[5:])
        self.assertEqual(self.read(2), lines[:3])
        self.assertIn("WARNING: expired 1970-01-01 05:30:01 IST", self.log.getvalue())

    def test_invalid_updates_preserve_previous_files(self):
        self.generate()
        original = self.read(0)
        for change in ({"id": "001"}, {"stream_url": None}, {"name": "x\n#EXTINF"},
                       {"stream_url": "https://example.invalid/\rfoo"}):
            with self.subTest(change=change), patch.dict(self.rows[1], change):
                with self.assertRaises(ValueError):
                    self.generate()
                self.assertEqual(original, self.read(0))

    def test_plain_array_and_validation(self):
        self.source.write_text(json.dumps(self.rows), encoding="utf-8")
        with redirect_stdout(self.log):
            rows = roja.catalogue(self.source)
        for broken in ("#EXTM3U\n", roja.render(rows).replace("tvg-id", "id")):
            with self.assertRaises(ValueError):
                roja.validate(broken, rows)

    def test_http_allowlist(self):
        self.generate()
        with patch.object(roja, "OUTPUT", self.directory), roja.ThreadingHTTPServer(
            ("127.0.0.1", 0), roja.PlaylistHandler
        ) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}/"
            try:
                for name in roja.FILES:
                    with urlopen(base + name) as response:
                        self.assertEqual(response.read(), (self.directory / name).read_bytes())
                    with urlopen(Request(base + name, method="HEAD")) as response:
                        self.assertEqual(response.read(), b"")
                for name in ("", "private.txt", "../private.txt", "%2e%2e/private.txt"):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(base + name)
                    self.assertEqual(error.exception.code, 404)
            finally:
                server.shutdown()
                thread.join()
