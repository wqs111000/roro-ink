import json
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

import home_feed


ENV = {
    "RORO_INK_HA_URL": "https://ha.example.invalid:8123/",
    "RORO_INK_HA_TOKEN": "example.token",
    "RORO_INK_HA_TEMPERATURE": "sensor.allowed_temperature",
    "RORO_INK_HA_HUMIDITY": "sensor.allowed_humidity",
}


def response(status, payload):
    result = Mock(status=status)
    result.read.return_value = json.dumps(payload).encode("utf-8")
    return result


def sensor(entity_id, state, device_class, unit):
    return {
        "entity_id": entity_id, "state": state,
        "attributes": {"device_class": device_class, "unit_of_measurement": unit},
        "last_changed": "2026-12-12T02:34:56Z",
    }


class HomeFeedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "private" / "home.json"
        route = patch.object(home_feed, "SNAPSHOT_PATH", self.path)
        route.start()
        self.addCleanup(route.stop)
        self.config = home_feed.load_config(ENV)

    def test_missing_and_corrupt_snapshot_are_empty(self):
        self.assertEqual(home_feed.read_home(), [])
        self.path.parent.mkdir()
        self.path.write_text("[invalid", encoding="utf-8")
        self.assertEqual(home_feed.read_home(), [])

    def test_rejects_unsafe_config(self):
        for key, value in (
            ("RORO_INK_HA_URL", "file:///etc/passwd"),
            ("RORO_INK_HA_URL", "http://login:password@ha.example.invalid"),
            ("RORO_INK_HA_URL", "http://ha.example.invalid/?token=secret"),
            ("RORO_INK_HA_URL", "http://ha.example.invalid/other"),
            ("RORO_INK_HA_URL", "http://ha.example.invalid\r\n" "/"),
            ("RORO_INK_HA_TEMPERATURE", "switch.lamp"),
            ("RORO_INK_HA_HUMIDITY", "sensor.allowed_temperature"),
            ("RORO_INK_HA_TOKEN", "a\r\nOther: value"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(home_feed.ConfigError):
                home_feed.load_config(ENV | {key: value})

    @patch("home_feed.http.client.HTTPSConnection")
    def test_collects_two_allowed_gets_and_persists_only_sanitized_data(self, connection_type):
        connection = connection_type.return_value
        connection.getresponse.return_value.__enter__.side_effect = [
            response(200, sensor("sensor.allowed_temperature", "23.6", "temperature", "°C")),
            response(200, sensor("sensor.allowed_humidity", "52", "humidity", "%")),
        ]
        self.assertTrue(home_feed.collect(self.config, self.path))
        self.assertEqual(connection_type.call_count, 2)
        self.assertEqual(connection_type.call_args.args, ("ha.example.invalid", 8123))
        calls = connection.request.call_args_list
        self.assertEqual([call.args for call in calls], [
            ("GET", "/api/states/sensor.allowed_temperature"),
            ("GET", "/api/states/sensor.allowed_humidity"),
        ])
        self.assertEqual(calls[0].kwargs["headers"]["Authorization"], "Bearer example.token")
        raw = self.path.read_text(encoding="utf-8")
        for private_data in ("example.token", "ha.example.invalid", "sensor.allowed_temperature"):
            self.assertNotIn(private_data, raw)
        stored = json.loads(raw)["temperature"]
        self.assertEqual(stored["last_changed"], "2026-12-12T02:34:56+00:00")
        with patch.dict("os.environ", {}, clear=True):
            temperature, humidity = home_feed.read_home()
        self.assertEqual(temperature, {
            "label": "温度", "value": "23.6 °C", "updated": stored["updated"], "status": "ok",
        })
        self.assertEqual((humidity["value"], humidity["status"]), ("52 %", "ok"))
        self.assertNotEqual(temperature["updated"], stored["last_changed"])

    @patch("home_feed.http.client.HTTPSConnection")
    def test_redirect_is_not_followed_and_wrong_type_is_rejected(self, connection_type):
        connection = connection_type.return_value
        landing_page = response(302, {})
        landing_page.headers = {"Location": "https://other.example.invalid"}
        connection.getresponse.return_value.__enter__.side_effect = [
            landing_page,
            response(200, sensor("sensor.allowed_humidity", "52", "temperature", "°C")),
        ]
        self.assertFalse(home_feed.collect(self.config, self.path))
        self.assertEqual(connection.request.call_count, 2)
        self.assertEqual(connection_type.call_count, 2)
        self.assertEqual([row["status"] for row in home_feed.read_home()], ["unknown", "unknown"])

    @patch("home_feed.fetch_sensor")
    def test_failure_count_recovery_explicit_unavailable_and_stopped_collector(self, fetch):
        config = home_feed.load_config(ENV | {"RORO_INK_HA_HUMIDITY": ""})
        fetch.return_value = ("23.6 °C", None)
        self.assertTrue(home_feed.collect(config, self.path))
        latest = home_feed.read_home()[0]
        fetch.side_effect = TimeoutError
        self.assertFalse(home_feed.collect(config, self.path))
        self.assertEqual(home_feed.read_home()[0], latest)
        self.assertFalse(home_feed.collect(config, self.path))
        self.assertEqual(home_feed.read_home()[0], latest | {"status": "stale"})

        fetch.side_effect = None
        fetch.return_value = ("22 °C", None)
        self.assertTrue(home_feed.collect(config, self.path))
        self.assertEqual(home_feed.read_home()[0]["status"], "ok")
        snapshot = home_feed.load_snapshot(self.path)
        snapshot["temperature"]["updated"] = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
        home_feed.write_snapshot(self.path, snapshot)
        self.assertEqual(home_feed.read_home()[0]["status"], "stale")

        fetch.return_value = ("", None)
        self.assertTrue(home_feed.collect(config, self.path))
        self.assertEqual(home_feed.read_home()[0], {
            "label": "温度", "value": "", "updated": "", "status": "unknown",
        })

    @patch("home_feed.fetch_sensor")
    def test_changed_allowlist_does_not_reuse_previous_sensor_value(self, fetch):
        first = home_feed.load_config(ENV | {"RORO_INK_HA_HUMIDITY": ""})
        second = home_feed.load_config(ENV | {"RORO_INK_HA_TEMPERATURE": "sensor.replacement_temperature"})
        fetch.return_value = ("23.6 °C", None)
        self.assertTrue(home_feed.collect(first, self.path))
        fetch.side_effect = TimeoutError
        self.assertFalse(home_feed.collect(second, self.path))
        self.assertEqual([row["value"] for row in home_feed.read_home()], ["", ""])

    @patch("home_feed.collect")
    def test_cli_missing_config_has_no_network_or_snapshot_write(self, collect):
        with patch.dict("os.environ", {}, clear=True), redirect_stderr(StringIO()):
            self.assertEqual(home_feed.main([]), 2)
        collect.assert_not_called()
        self.assertFalse(self.path.exists())

    @patch("home_feed.time.sleep", side_effect=KeyboardInterrupt)
    @patch("home_feed.collect", return_value=True)
    @patch("home_feed.time.monotonic", side_effect=[1000.0, 1003.0])
    def test_watch_starts_immediately_then_waits_until_five_minute_deadline(self, _, collect, sleep):
        with patch.dict("os.environ", ENV, clear=True):
            self.assertEqual(home_feed.main(["--watch"]), 130)
        collect.assert_called_once_with(self.config, self.path)
        sleep.assert_called_once_with(297.0)


if __name__ == "__main__":
    unittest.main()
