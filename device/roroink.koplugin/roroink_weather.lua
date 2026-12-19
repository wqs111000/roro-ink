local json = require("dkjson")
local ffi = require("ffi")

local M = {}
local stale_after = 2 * 60 * 60
local clock_tolerance = 15 * 60
local response_limit = 16384
local curl_success = "\nROROINK_WEATHER_OK"
local geocoding = "https://geocoding-api.open-meteo.com/v1/search?count=1&language=zh&format=json&name="
local forecast = "https://api.open-meteo.com/v1/forecast?current=temperature_2m,weather_code&temperature_unit=celsius&timeformat=unixtime"

if ffi.os == "Windows" then
    ffi.cdef("int _getpid(void);")
else
    ffi.cdef("int getpid(void);")
end

local conditions = {
    [0] = "晴", [1] = "少云", [2] = "多云", [3] = "阴",
    [45] = "雾", [48] = "雾",
    [51] = "毛毛雨", [53] = "毛毛雨", [55] = "毛毛雨",
    [56] = "冻雨", [57] = "冻雨",
    [61] = "小雨", [63] = "中雨", [65] = "大雨", [66] = "冻雨", [67] = "冻雨",
    [71] = "小雪", [73] = "中雪", [75] = "大雪", [77] = "雪粒",
    [80] = "阵雨", [81] = "阵雨", [82] = "强阵雨", [85] = "阵雪", [86] = "阵雪",
    [95] = "雷雨", [96] = "雷雨冰雹", [99] = "雷雨冰雹",
}

local function city_name(city)
    if type(city) ~= "string" then return nil end
    city = city:match("^%s*(.-)%s*$")
    if city ~= "" and #city <= 160 and not city:find("%c") then return city end
end

local function url_encode(value)
    return (value:gsub("[^A-Za-z0-9_.~-]", function(byte)
        return string.format("%%%02X", byte:byte())
    end))
end

local function in_range(value, minimum, maximum)
    return type(value) == "number" and value >= minimum and value <= maximum
end

local function coordinates(value)
    return type(value) == "table"
        and in_range(value.latitude, -90, 90) and in_range(value.longitude, -180, 180)
end

local function valid_sample(temperature, code, observed_at)
    return in_range(temperature, -100, 100) and in_range(code, 0, 999) and code % 1 == 0
        and in_range(observed_at, 1, 9999999999) and observed_at % 1 == 0
end

local function decode(body)
    if type(body) ~= "string" or #body > response_limit then return nil end
    local ok, value, next_byte = pcall(json.decode, body, 1)
    if ok and type(value) == "table" and next_byte and not body:sub(next_byte):find("%S") then
        return value
    end
end

local function query(url)
    -- URL pieces are literals, percent-encoded city bytes, or validated numeric coordinates.
    -- The suffix is written by the shell only after a successful curl exit.
    local command = "curl -q -fs --connect-timeout 4 --max-time 8 --max-filesize " .. response_limit
        .. " '" .. url .. "' 2>/dev/null && printf '\\nROROINK_WEATHER_OK'"
    local pipe = io.popen(command, "r")
    if not pipe then return nil end
    local body = pipe:read(response_limit + #curl_success + 1)
    pipe:close()
    if body and body:sub(-#curl_success) == curl_success then
        return decode(body:sub(1, -#curl_success - 1))
    end
end

local function read_cache(path, city)
    local file = io.open(path, "rb")
    if not file then return nil end
    local body = file:read(response_limit + 1)
    file:close()
    local record = decode(body)
    if record and record.city == city and coordinates(record)
        and valid_sample(record.temperature, record.code, record.observed_at) then
        return record
    end
end

local function write_cache(path, record)
    local pid = ffi.os == "Windows" and ffi.C._getpid() or ffi.C.getpid()
    local temporary = path .. "." .. pid .. ".tmp"
    local body = json.encode(record)
    local file = io.open(temporary, "wb")
    if not file then return nil end
    local written = file:write(body)
    local closed = file:close()
    if written and closed and os.rename(temporary, path) then return true end
    os.remove(temporary)
end

local function decimal(value)
    return (string.format("%.6f", value):gsub(",", "."))
end

-- Optional local pin avoids ambiguous place names. Never included in the plugin archive.
local function pin(dir)
    local f=io.open(dir.."/location.txt","r")
    if not f then return end
    local name,lat,lon=f:read("*l","*l","*l")
    f:close()
    local p={city=city_name(name),latitude=tonumber(lat),longitude=tonumber(lon)}
    if p.city and coordinates(p) then return p end
end

function M.defaultCity(dir)
    local p=pin(dir)
    return p and p.city or ""
end

function M.fetch(dir, city)
    city = city_name(city)
    if not city then return nil, "city" end
    if type(dir) ~= "string" or dir == "" then return nil, "cache" end

    local path = dir .. "/weather.json"
    local cached = read_cache(path, city)
    local preset=pin(dir)
    local location = preset and preset.city==city and preset or cached
    if not location then
        local response = query(geocoding .. url_encode(city))
        location = response and type(response.results) == "table" and response.results[1]
        if not coordinates(location) then return nil, "geocoding" end
    end

    local data = query(forecast .. "&latitude=" .. decimal(location.latitude) .. "&longitude=" .. decimal(location.longitude))
    local sample = data and data.current
    if type(sample) ~= "table" or not valid_sample(sample.temperature_2m, sample.weather_code, sample.time)
        or sample.time > os.time() + clock_tolerance or (cached and sample.time < cached.observed_at) then
        return nil, "forecast"
    end

    if not write_cache(path, {
        city = city, latitude = location.latitude, longitude = location.longitude,
        temperature = sample.temperature_2m, code = sample.weather_code, observed_at = sample.time,
    }) then
        return nil, "cache"
    end
    return true
end

function M.label(dir, city)
    city = city_name(city)
    if not city then return "天气 请设置城市" end
    local record = type(dir) == "string" and dir ~= "" and read_cache(dir .. "/weather.json", city)
    if not record then return "天气 暂无数据" end

    local value = record.temperature
    local rounded = value < 0 and math.ceil(value - 0.5) or math.floor(value + 0.5)
    local age = os.time() - record.observed_at
    local stale = age > stale_after or age < -clock_tolerance
    return string.format("天气 %s %d°C%s", conditions[record.code] or "未知", rounded, stale and "（过期）" or "")
end

return M
