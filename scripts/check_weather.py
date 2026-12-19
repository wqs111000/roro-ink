"""Exercise the weather module with KOReader's JSON library and a simulated curl transport."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import east_asian_width

from lupa.luajit21 import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "device/roroink.koplugin/roroink_weather.lua"
KOReader = ROOT / "private/installer/PW3-2026.07.1/koreader"
MODEL_TIME = 1797043200
GEOCODING = {"results": [{"name": "香港", "latitude": 22.2783, "longitude": 114.1747}]}


def sample(temperature=25.6, code=2, observed_at=MODEL_TIME):
    return {"current": {"temperature_2m": temperature, "weather_code": code, "time": observed_at}}


def check(koreader):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().package.path = f"{(koreader / 'common').as_posix()}/?.lua;" + lua.globals().package.path
    if os.name == "nt":
        # Kindle's POSIX rename replaces the destination atomically.
        lua.globals().os.rename = lambda source, target: os.replace(source, target) is None

    lua.execute("""
local responses = {}
commands = {}
function enqueue(body, success)
    responses[#responses+1] = success and (body .. "\\nROROINK_WEATHER_OK") or body
end
io.popen = function(command, mode)
    assert(mode == "r" and #responses > 0, "unexpected network request")
    commands[#commands+1] = command
    local body = table.remove(responses, 1)
    return {
        read = function(_, limit) return body:sub(1, limit) end,
        close = function() return true end,
    }
end
os.time = function() return now end
""")
    lua.globals().now = MODEL_TIME + 12
    enqueue = lua.globals().enqueue
    commands = lua.globals().commands
    weather = lua.execute(MODULE.read_text(encoding="utf-8"))

    def respond(payload):
        enqueue(json.dumps(payload, ensure_ascii=False), True)

    with TemporaryDirectory(dir=ROOT) as directory:
        cache = Path(directory) / "weather.json"
        for empty in (None, "", " \t "):
            assert weather.fetch(directory, empty) == (None, "city")
            assert weather.label(directory, empty) == "天气 请设置城市"
        assert weather.label(directory, "香港") == "天气 暂无数据"
        assert len(commands) == 0 and not cache.exists()

        respond({"results": []})
        assert weather.fetch(directory, "查不到的城市") == (None, "geocoding")
        assert not cache.exists()

        respond(GEOCODING)
        respond(sample())
        assert weather.fetch(directory, "  香港  ") is True
        assert "&name=%E9%A6%99%E6%B8%AF'" in commands[2]
        assert "&latitude=22.278300&longitude=114.174700'" in commands[3]
        assert "--connect-timeout 4 --max-time 8" in commands[3]
        assert weather.label(directory, "香港") == "天气 多云 26°C"
        assert weather.label(directory, "London") == "天气 暂无数据"

        before = cache.read_bytes()
        enqueue(json.dumps(sample()), False)
        assert weather.fetch(directory, "香港") == (None, "forecast")
        assert len(commands) == 4 and cache.read_bytes() == before

        for malformed in (
            json.dumps(sample()) + " {}",
            " " * 17000,
            json.dumps(sample(temperature=None)),
            json.dumps(sample(code=2.5)),
            json.dumps(sample(observed_at=MODEL_TIME - 900)),
            json.dumps(sample(observed_at=MODEL_TIME + 7200)),
        ):
            enqueue(malformed, True)
            assert weather.fetch(directory, "香港") == (None, "forecast")
            assert cache.read_bytes() == before

        respond(sample(-99.6, 99))
        rename = lua.globals().os.rename
        lua.globals().os.rename = lambda *_: None
        try:
            assert weather.fetch(directory, "香港") == (None, "cache")
            assert cache.read_bytes() == before
            assert list(Path(directory).glob("*.tmp")) == []
        finally:
            lua.globals().os.rename = rename
        respond(sample(-99.6, 99))
        assert weather.fetch(directory, "香港") is True
        assert weather.label(directory, "香港") == "天气 雷雨冰雹 -100°C"
        lua.globals().now = MODEL_TIME + 7201
        stale = weather.label(directory, "香港")
        assert stale == "天气 雷雨冰雹 -100°C（过期）"
        assert sum(2 if east_asian_width(c) in "AFW" else 1 for c in stale) <= 30
        assert cache.exists()

        respond(GEOCODING)
        respond(sample(8.2, 100))
        assert weather.fetch(directory, "London") is True
        assert "&name=London'" in commands[len(commands) - 1]
        assert weather.label(directory, "London") == "天气 未知 8°C（过期）"
        assert weather.label(directory, "香港") == "天气 暂无数据"

        respond({})
        assert weather.fetch(directory, "a';$(sample)&name=b") == (None, "geocoding")
        assert "&name=a%27%3B%24%28sample%29%26name%3Db'" in commands[len(commands)]
        cache.write_text("{bad cache", encoding="utf-8")
        assert weather.label(directory, "London") == "天气 暂无数据"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--koreader-dir", type=Path, default=KOReader)
    args = parser.parse_args()
    check(args.koreader_dir.resolve())
    print("Weather checks passed (KOReader dkjson, LuaJIT, simulated curl and cache replacement)")
