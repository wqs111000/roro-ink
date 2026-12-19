"""Collect two explicitly configured Home Assistant sensors for the Roro Ink UI."""

import argparse
import hashlib
import http.client
import json
import math
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import SplitResult, urlsplit


SNAPSHOT_PATH = Path(__file__).resolve().parent / "private" / "home.json"
SENSOR_TYPES = {
    "temperature": ("温度", ("°C", "°F", "K")),
    "humidity": ("湿度", ("%",)),
}
POLL_INTERVAL = 300
STALE_AFTER = timedelta(seconds=POLL_INTERVAL * 2)
MAX_ERRORS = 2
MAX_BYTES = 65536
HTTP_TIMEOUT = 8
ENTITY_ID = re.compile(r"sensor\.[a-z0-9_]{1,128}")
HOST_PORT = re.compile(r"(?:[A-Za-z0-9.-]+|\[[A-Fa-f0-9:.]+\])(?::[0-9]{1,5})?")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class ConfigError(ValueError):
    pass


class FeedError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    origin: SplitResult
    token: str = field(repr=False)
    entities: dict[str, str]


def load_config(env):
    url = env.get("RORO_INK_HA_URL", "").strip()
    token = env.get("RORO_INK_HA_TOKEN", "")
    entities = {
        kind: env.get(f"RORO_INK_HA_{kind.upper()}", "").strip()
        for kind in SENSOR_TYPES
    }
    entities = {kind: entity_id for kind, entity_id in entities.items() if entity_id}
    if not entities:
        raise ConfigError("未指定获准采集的温度或湿度传感器。")
    if len(set(entities.values())) != len(entities) or not all(
        ENTITY_ID.fullmatch(entity_id) for entity_id in entities.values()
    ):
        raise ConfigError("传感器编号必须是不同的 sensor.* 实体。")
    try:
        origin = urlsplit(url)
        host, port = origin.hostname, origin.port
    except ValueError:
        raise ConfigError("Home Assistant 地址格式无效。") from None
    if (
        origin.scheme not in {"http", "https"}
        or not host
        or not HOST_PORT.fullmatch(origin.netloc)
        or origin.path not in {"", "/"}
        or any(char.isspace() or char in "?#\\" for char in url)
        or port == 0
    ):
        raise ConfigError("Home Assistant 地址必须为 HTTP 或 HTTPS 根地址。")
    if not re.fullmatch(r"[\x21-\x7e]{1,8192}", token):
        raise ConfigError("缺少有效的 RORO_INK_HA_TOKEN 环境变量。")
    return Config(origin, token, entities)


def parse_timestamp(value):
    if not isinstance(value, str) or not value or len(value) > 64:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def format_reading(kind, state, unit):
    if not isinstance(state, str) or len(state) > 32 or not NUMBER.fullmatch(state):
        return ""
    value = float(state)
    if unit not in SENSOR_TYPES[kind][1] or not math.isfinite(value):
        return ""
    if kind == "humidity" and not 0 <= value <= 100:
        return ""
    return f"{state} {unit}"


def fetch_sensor(config, kind, entity_id):
    connection_type = (
        http.client.HTTPSConnection if config.origin.scheme == "https" else http.client.HTTPConnection
    )
    connection = connection_type(config.origin.hostname, config.origin.port, timeout=HTTP_TIMEOUT)
    try:
        connection.request(
            "GET", f"/api/states/{entity_id}",
            headers={"Authorization": f"Bearer {config.token}", "Accept": "application/json"},
        )
        with connection.getresponse() as response:
            # http.client returns 3xx responses directly. Only 200 supplies data.
            if response.status != 200:
                raise FeedError("Home Assistant 未返回有效读数。")
            raw = response.read(MAX_BYTES + 1)
    finally:
        connection.close()
    if len(raw) > MAX_BYTES:
        raise FeedError("传感器响应超过允许大小。")
    payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get("entity_id") != entity_id:
        raise FeedError("返回的实体编号不匹配。")
    attributes = payload.get("attributes")
    if not isinstance(attributes, dict) or attributes.get("device_class") != kind:
        raise FeedError("返回的实体类型不匹配。")
    changed = parse_timestamp(payload.get("last_changed"))
    state = payload.get("state")
    if state in ("unknown", "unavailable"):
        return "", changed
    value = format_reading(kind, state, attributes.get("unit_of_measurement"))
    if not value:
        raise FeedError("返回的读数或单位无效。")
    return value, changed


def load_snapshot(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        source = json.loads(raw) if len(raw) <= MAX_BYTES else {}
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(source, dict):
        return {}
    snapshot = {}
    for kind in SENSOR_TYPES:
        row = source.get(kind)
        if not isinstance(row, dict):
            continue
        value, updated = row.get("value"), row.get("updated")
        errors, identity = row.get("errors"), row.get("identity")
        if not isinstance(value, str) or not isinstance(identity, str):
            continue
        if not re.fullmatch(r"[a-f0-9]{64}", identity):
            continue
        if type(errors) is not int or not 0 <= errors <= MAX_ERRORS:
            continue
        state, _, unit = value.partition(" ")
        if value and (format_reading(kind, state, unit) != value or parse_timestamp(updated) is None):
            continue
        snapshot[kind] = {
            "value": value, "identity": identity, "errors": errors,
            "updated": updated if value else "",
            "last_changed": row.get("last_changed") if parse_timestamp(row.get("last_changed")) else "",
        }
    return snapshot


def read_home() -> list[dict[str, str]]:
    """Read display rows from the local snapshot without consulting the collector environment."""
    now = datetime.now(timezone.utc)
    result = []
    for kind, row in load_snapshot(SNAPSHOT_PATH).items():
        updated = parse_timestamp(row["updated"])
        if not row["value"] or updated is None:
            status = "unknown"
        elif row["errors"] >= MAX_ERRORS or now - updated >= STALE_AFTER or updated > now:
            status = "stale"
        else:
            status = "ok"
        result.append({
            "label": SENSOR_TYPES[kind][0], "value": row["value"],
            "updated": row["updated"], "status": status,
        })
    return result


def write_snapshot(path, snapshot):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def collect(config, path):
    old_snapshot = load_snapshot(path)
    snapshot = {}
    for kind, entity_id in config.entities.items():
        source = f"{config.origin.scheme}://{config.origin.netloc}/{entity_id}"
        identity = hashlib.sha256(source.encode("ascii")).hexdigest()
        previous = old_snapshot.get(kind, {})
        if previous.get("identity") != identity:
            previous = {"identity": identity, "value": "", "updated": "", "last_changed": "", "errors": 0}
        try:
            value, changed = fetch_sensor(config, kind, entity_id)
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            previous["errors"] = min(previous["errors"] + 1, MAX_ERRORS)
            snapshot[kind] = previous
            continue
        snapshot[kind] = {
            "identity": identity, "value": value, "errors": 0,
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds") if value else "",
            "last_changed": changed.isoformat(timespec="seconds") if changed else "",
        }
    write_snapshot(path, snapshot)
    return all(row["errors"] == 0 for row in snapshot.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description="采集已授权的 Home Assistant 温湿度传感器。")
    parser.add_argument("--watch", action="store_true", help="立即采集一次，随后每五分钟采集。")
    args = parser.parse_args(argv)
    try:
        config = load_config(os.environ)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    try:
        while True:
            started = time.monotonic()
            try:
                ok = collect(config, SNAPSHOT_PATH)
                if not ok:
                    print("部分家庭读数采集失败，已更新快照状态。", file=sys.stderr)
            except OSError:
                ok = False
                print("无法写入家庭快照。", file=sys.stderr)
            if not args.watch:
                return 0 if ok else 1
            time.sleep(max(0, POLL_INTERVAL - (time.monotonic() - started)))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
