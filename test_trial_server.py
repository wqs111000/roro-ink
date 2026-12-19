import base64
from datetime import datetime, timezone
from http.client import HTTPResponse
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import trial_server


PNG_SAMPLE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j/qkAAAAASUVORK5CYII="
)


class TrialServerTest(unittest.TestCase):
    def test_trace_keeps_only_coarse_client_category(self):
        kind = trial_server.request_kind
        self.assertEqual(kind("192.0.2.1", "192.0.2.1", "Kindle"), "local")
        self.assertEqual(kind("192.0.2.2", "192.0.2.1", "Mozilla Kindle/3.0"), "kindle-hint")
        self.assertEqual(kind("192.0.2.3", "192.0.2.1", "private"), "lan")

    @classmethod
    def setUpClass(cls):
        fixture = TemporaryDirectory()
        cls.addClassCleanup(fixture.cleanup)
        cls.asset_directory = Path(fixture.name)
        for number in (1, 2, 3):
            (cls.asset_directory / f"page-{number}.png").write_bytes(PNG_SAMPLE)

    def request(self, path, method="GET", live=False):
        request_bytes = f"{method} {path} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode("ascii")
        incoming = BytesIO(request_bytes)
        outgoing = BytesIO()
        assets = self.asset_directory

        class InMemoryHandler(trial_server.TrialHandler):
            asset_directory = assets

            def setup(self):
                self.rfile = incoming
                self.wfile = outgoing

            def finish(self):
                pass

        InMemoryHandler(None, ("127.0.0.1", 0), type("Server", (), {"live": live})())

        class ResponseStream:
            def makefile(self, mode):
                return outgoing

        outgoing.seek(0)
        with HTTPResponse(ResponseStream(), method=method) as response:
            response.begin()
            return response.status, response.headers, response.read()

    def test_chinese_pages_with_manual_controls_by_default(self):
        for path, title, sample in (
            ("/", "今日", "整理一份亲子阅读清单"),
            ("/1", "今日", "上周整理的绘本已归档"),
            ("/2", "工作台", "安装包签名校验失败"),
            ("/3", "家庭", "玄关门窗传感器 · <strong>不可用</strong>"),
        ):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                content = body.decode("utf-8")
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
                self.assertIn("no-store", headers["Cache-Control"])
                self.assertIn(f"<h1>{title}</h1>", content)
                for value in (sample, "演示数据", "本次响应：", "上一页", "下一页", ">刷新</a>"):
                    self.assertIn(value, content)
                self.assertNotIn("<script", content)
                self.assertNotIn('http-equiv="refresh"', content)
                self.assertIn("font: 36px", content)

    def test_image_and_refresh_controls_keep_selected_options(self):
        status, _, body = self.request("/2?view=png&refresh=60&size=44")
        content = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn('<meta http-equiv="refresh" content="60">', content)
        self.assertIn('<img src="/page-2.png"', content)
        self.assertIn('/1?view=png&amp;refresh=60&amp;size=44">Prev', content)
        self.assertIn('/3?view=png&amp;refresh=60&amp;size=44">Next', content)
        self.assertIn('/2?view=png&amp;refresh=60&amp;size=44">Refresh', content)
        self.assertIn('/2?refresh=60&amp;size=44">HTML', content)
        self.assertIn('/2?view=png&amp;size=44">Stop auto', content)
        status, _, body = self.request("/2?size=44")
        self.assertEqual(status, 200)
        self.assertIn(b"font: 44px", body)

    def test_refresh_returns_updated_response_time(self):
        with patch.object(trial_server, "datetime") as clock:
            clock.now.side_effect = (
                datetime(2026, 12, 12, 0, 0, 1, tzinfo=timezone.utc),
                datetime(2026, 12, 12, 0, 0, 2, tzinfo=timezone.utc),
            )
            _, _, first = self.request("/1")
            _, _, second = self.request("/1")
        self.assertRegex(first, rb"\d{2}:\d{2}:01 [-+]\d{4}")
        self.assertRegex(second, rb"\d{2}:\d{2}:02 [-+]\d{4}")

    def test_png_delivery_and_head(self):
        for number in (1, 2, 3):
            path = f"/page-{number}.png"
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], "image/png")
                self.assertEqual(body, PNG_SAMPLE)
                status, headers, body = self.request(path, "HEAD")
                self.assertEqual(status, 200)
                self.assertEqual(int(headers["Content-Length"]), len(PNG_SAMPLE))
                self.assertEqual(body, b"")

    def test_public_reader_and_local_snapshot(self):
        folder = self.asset_directory / "ink"
        folder.mkdir(exist_ok=True)
        (folder / "Insights-010.mobi").write_bytes(b"test-book")
        code, headers, data = self.request("/ink/Insights-010.mobi", live=True)
        self.assertEqual((code, headers["Content-Type"], data), (200, "application/x-mobipocket-ebook", b"test-book"))
        self.assertEqual(self.request("/ink/Insights-010.mobi?bad", live=True)[0], 404)
        (folder / "index.html").write_text('<nav><a href="../reports/">reports</a></nav>', encoding="utf8")
        (self.asset_directory / "Insights-010.pdf").write_bytes(b"%PDF")
        html = self.request("/", live=True)[2].decode()
        self.assertIn(trial_server.SITE + "ink/", html)
        self.assertIn('href="/Insights-010.pdf"', html)
        self.assertIn(trial_server.SITE+"reports/", self.request("/ink/", live=True)[2].decode())
        self.assertEqual(self.request("/Insights-010.pdf", live=True)[1]["Content-Type"], "application/pdf")
        for path in ["/ink/../private/task.json", "/ink/%2e%2e/brief.json", "/ink/none.html", "/private/home.json"]:
            self.assertEqual(self.request(path, live=True)[0], 404)
        self.assertEqual(self.request("/ink/")[0], 404)

    def test_other_paths_and_options_are_rejected(self):
        for path in (
            "/4", "//1", "/%31", "/README.md", "/outputs/page-1.png", "/../page-1.png", "/page-1.png?q=1"
        ):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        for query in ("size=20", "refresh", "refresh=3", "view=html", "view=png&view=png", "x=1"):
            with self.subTest(query=query):
                self.assertEqual(self.request(f"/1?{query}")[0], 400)


if __name__ == "__main__":
    unittest.main()
