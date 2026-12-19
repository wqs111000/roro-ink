from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dashboard
from trial_server import render_page


class DashboardTest(unittest.TestCase):
    def test_dates_and_escaping(self):
        now = datetime.now().astimezone()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "brief.json"
            self.assertIn("暂无简报", dashboard.today(path, now.date())[1])
            path.write_text(json.dumps(dict(generated=now.isoformat(), source="A&B",
                                            summary="<b>新闻", priorities=["第一项"])), encoding="utf8")
            source, text = dashboard.today(path, now.date())
            self.assertIn("A&amp;B", source)
            self.assertIn("&lt;b&gt;", text)
            self.assertIn("第一项", text)
            old = dashboard.today(path, now.date()+timedelta(days=1))[1]
            self.assertIn("往期", old)
            self.assertNotIn("第一项", old)

    def test_live_vs_sample(self):
        with patch("dashboard.content", return_value=("源", "真实内容")) as feed:
            html = render_page(2, {"refresh":"60"}, live=True).decode()
            self.assertIn("真实内容", html)
            self.assertNotIn("演示数据", html)
            self.assertNotIn("签名校验", html)
            self.assertIn('content="60"', html)
            self.assertIn("演示数据", render_page(2, {"view":"png"}, live=True).decode())
            feed.assert_called_once_with(2)

    def test_family_missing_and_expired(self):
        self.assertIn("未接入", dashboard.home([])[0])
        row = dict(status="stale", label="温度", value="21°C", updated="10:00")
        self.assertIn("已过期", dashboard.home([row])[1])
        row["status"] = "unknown"
        self.assertNotIn("21°C", dashboard.home([row])[1])

    def test_interrupted_is_not_success(self):
        text = dashboard.work(dict(status="stale", id="abcd", updated="10:00", summary="中断"))[1]
        self.assertIn("上报中断", text)
        self.assertNotIn("通过", text)
