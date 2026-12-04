"""Тесты сетевого слоя: keep-alive, прогресс, SHA-1, повторы, отмена."""
import hashlib
import http.server
import os
import shutil
import socketserver
import tempfile
import threading
import time
import unittest

from m3mc.core import download as dl

BLOB = os.urandom(300_000)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    connections = []
    requests = []
    fail_next = {"count": 0}
    slow = {"delay": 0.0}

    def log_message(self, *args):  # noqa: D401
        pass

    def setup(self):
        super().setup()
        Handler.connections.append(self.client_address)

    def do_GET(self):  # noqa: N802
        Handler.requests.append(self.path)
        if self.path.startswith("/missing"):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/corrupt"):
            body = b"x" * 1000
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/flaky"):
            if Handler.fail_next["count"] > 0:
                Handler.fail_next["count"] -= 1
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        self.send_response(200)
        self.send_header("Content-Length", str(len(BLOB)))
        self.end_headers()
        step = 60_000
        for offset in range(0, len(BLOB), step):
            chunk = BLOB[offset:offset + step]
            self.wfile.write(chunk)
            if Handler.slow["delay"]:
                time.sleep(Handler.slow["delay"])


class Server:
    def __enter__(self):
        Handler.connections = []
        Handler.requests = []
        self.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        dl.reset_cancel()
        Handler.fail_next["count"] = 0
        Handler.slow["delay"] = 0.0

    def tearDown(self):
        dl.reset_cancel()
        dl.close_sessions()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_download_ok_and_sha1(self):
        with Server() as srv:
            dest = os.path.join(self.tmp, "a.bin")
            got = dl.download(f"http://127.0.0.1:{srv.port}/file", dest,
                              sha1=hashlib.sha1(BLOB).hexdigest(), size=len(BLOB))
            self.assertTrue(got)
            with open(dest, "rb") as fh:
                self.assertEqual(fh.read(), BLOB)
            self.assertFalse(os.path.exists(dest + ".part"))

    def test_skip_existing_file(self):
        with Server() as srv:
            dest = os.path.join(self.tmp, "b.bin")
            sha = hashlib.sha1(BLOB).hexdigest()
            self.assertTrue(dl.download(f"http://127.0.0.1:{srv.port}/file", dest, sha1=sha, size=len(BLOB)))
            self.assertFalse(dl.download(f"http://127.0.0.1:{srv.port}/file", dest, sha1=sha, size=len(BLOB)))

    def test_checksum_mismatch_raises(self):
        with Server() as srv:
            with self.assertRaises(IOError):
                dl.download(f"http://127.0.0.1:{srv.port}/corrupt", os.path.join(self.tmp, "c.bin"),
                            sha1="0" * 40, size=1000, retries=1)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "c.bin")))
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "c.bin.part")))

    def test_retry_on_503(self):
        Handler.fail_next["count"] = 2
        with Server() as srv:
            dest = os.path.join(self.tmp, "d.bin")
            self.assertTrue(dl.download(f"http://127.0.0.1:{srv.port}/flaky", dest, retries=3))
            self.assertTrue(os.path.isfile(dest))

    def test_cancel_aborts(self):
        Handler.slow["delay"] = 0.25
        with Server() as srv:
            dest = os.path.join(self.tmp, "e.bin")
            # отмена должна прийти, пока сервер ещё отдаёт чанки
            timer = threading.Timer(0.15, dl.request_cancel)
            timer.start()
            try:
                start = time.time()
                with self.assertRaises(dl.DownloadCancelled):
                    dl.download(f"http://127.0.0.1:{srv.port}/file", dest, retries=1)
                self.assertLess(time.time() - start, 2.0)
            finally:
                timer.cancel()
                dl.reset_cancel()
            self.assertFalse(os.path.exists(dest))
            self.assertFalse(os.path.exists(dest + ".part"))

    def test_keepalive_reuses_connection(self):
        Handler.slow["delay"] = 0.0
        with Server() as srv:
            for i in range(6):
                dl.download(f"http://127.0.0.1:{srv.port}/f{i}", os.path.join(self.tmp, f"k{i}.bin"))
            self.assertEqual(len(Handler.requests), 6)
            self.assertEqual(len(Handler.connections), 1,
                             f"ожидали одно переиспользуемое соединение, было {len(Handler.connections)}")

    def test_parallel_faster_than_serial(self):
        Handler.slow["delay"] = 0.05
        with Server() as srv:
            def make(i: int):
                return lambda: dl.download(f"http://127.0.0.1:{srv.port}/p{i}",
                                           os.path.join(self.tmp, f"p{i}.bin"))

            start = time.time()
            dl.parallel([make(i) for i in range(1)], workers=1)
            serial = time.time() - start

            start = time.time()
            dl.parallel([make(i) for i in range(1, 9)], workers=8)
            parallel = time.time() - start
            self.assertLess(parallel, serial * 4, (serial, parallel))


class ProgressTests(unittest.TestCase):
    def test_progress_throttled(self):
        calls = []
        progress = dl.Progress(lambda done, label: calls.append(done), 1000, "x", interval=10.0)
        for _ in range(50):
            progress.add(10)
        self.assertEqual(len(calls), 1, calls)

    def test_progress_emits_after_interval(self):
        calls = []
        progress = dl.Progress(lambda done, label: calls.append(done), 100, "x", interval=0.0)
        progress.add(30)
        progress.add(30)
        self.assertEqual(calls, [30, 60])

    def test_totalizer_sums_stages(self):
        seen = []
        totalizer = dl.Totalizer(lambda done, total, label: seen.append((done, total, label)), 300,
                                 interval=0.0)
        a = totalizer.register("a")
        b = totalizer.register("b")
        a.set(100)
        b.set(150)
        self.assertEqual(seen[-1][:2], (250, 300))
        totalizer.emit("done")
        self.assertEqual(seen[-1][:2], (250, 300))

    def test_totalizer_clamped(self):
        seen = []
        totalizer = dl.Totalizer(lambda done, total, label: seen.append(done), 100, interval=0.0)
        stage = totalizer.register("a")
        stage.set(500)
        self.assertEqual(seen[-1], 100)

    def test_stage_skip_counts_existing(self):
        seen = []
        totalizer = dl.Totalizer(lambda done, total, label: seen.append(done), 100, interval=0.0)
        stage = totalizer.register("a")
        stage.skip(40)
        self.assertEqual(seen[-1], 40)
        stage.progress().add(10)
        self.assertEqual(seen[-1], 50)


if __name__ == "__main__":
    unittest.main()
