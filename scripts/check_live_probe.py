"""Test verify_live.lua with matching, frozen, partial and malformed frames, offline."""
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / ".trial/luatest"))
from lupa.luajit21 import LuaRuntime, LuaError

code = (root / "scripts/verify_live.lua").read_bytes()
pixels = bytes(range(128)) * (1072 * 1448 // 128)
assert len(pixels) == 1072 * 1448
def padded(data):
    return b"".join(data[i:i+1072]+bytes(16) for i in range(0,len(data),1072))

def run(case):
    lua = LuaRuntime(encoding=None)
    alt = bytearray(pixels)
    alt[201*1072+320] ^= 255
    lua.globals().firstImage = pixels
    lua.globals().secondImage = bytes(alt)
    lua.globals().initial = padded(pixels)
    if case == "frozen":
        lua.globals().following = padded(pixels)
    elif case == "short":
        lua.globals().following = padded(alt)[:-1]
    else:
        if case == "wrong badge":
            alt[60*1072+502] ^= 255
        if case == "wrong footer":
            alt[1380*1072+150] ^= 255
        lua.globals().following = padded(alt)
    lua.execute(b"""
    local ffi=require("ffi")
    local later=false
    package.loaded.setupkoenv=true
    package.loaded.roroink_library={issues=function() return {{path="file"}} end,articles=function() return {} end}
    package.loaded.roroink_weather={defaultCity=function() return "" end,label=function() return "" end}
    package.loaded.roroink_books={reports=function() return {} end}
    package.loaded.roroink_draw=function(state)
        local data=ffi.new("uint8_t[?]",1072*1448)
        ffi.copy(data,later and secondImage or firstImage,1072*1448)
        state.canvas={data=data,stride=1072,free=function() end}
    end
    os.execute=function(s) assert(s=="sleep 44") later=true return 0 end
    os.date=function(fmt)
        if fmt=="*t" then return {sec=20} end
        return later and "0101" or "0100"
    end
    local attrs={pan="0,0",stride="1088",bits_per_pixel="8",rotate="3"}
    io.open=function(path,mode)
        assert(mode=="rb")
        local value=path=="/dev/fb0" and (later and following or initial) or attrs[path:match("[^/]+$")]
        return {read=function() return value end,close=function() end}
    end
    print=function() end
    """)
    try:
        lua.execute(code)
    except LuaError as exc:
        expected = "short read" if case=="short" else "home screen not confirmed"
        assert case != "matching" and expected in str(exc), exc
    else:
        assert case=="matching",case
for scenario in ("matching","frozen","wrong footer","wrong badge","short"):
    run(scenario)
print("Probe accepted matching frames and rejected frozen, partial and truncated frames.")
