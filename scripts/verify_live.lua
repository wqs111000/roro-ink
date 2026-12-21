-- PW3 portrait only. Compare locally on Kindle and never export framebuffer bytes.
require("setupkoenv")
package.path="plugins/roroink.koplugin/?.lua;"..package.path
local ffi=require("ffi")
local library=require("roroink_library")
local weather=require("roroink_weather")
local books=require("roroink_books")
local draw=require("roroink_draw")
local dir="/mnt/us/RoroInk"
local function read(path,n)
    local file=assert(io.open(path,"rb"))
    local data=file:read(n or "*l")
    file:close()
    return data
end
local function measure()
    local fb="/sys/class/graphics/fb0/"
    assert(read(fb.."stride")=="1088" and read(fb.."bits_per_pixel")=="8"
        and read(fb.."pan")=="0,0" and read(fb.."rotate")=="3","unsupported screen mode")
    local issues=library.issues(dir)
    local issue=assert(issues[1],"no cached issue")
    local city=weather.defaultCity(dir)
    local state={mode="home",issues=issues,issue=issue,articles=library.articles(issue.path),reports=books.reports(dir),
        clockMode="桌钟",owner={},weather=(city~="" and city.."  ·  " or "")..weather.label(dir,city)}
    local t=os.date("%Y%m%d%H%M")
    draw(state)
    local raw=read("/dev/fb0",1088*1448)
    assert(#raw==1088*1448,"short read")
    local pixels=ffi.cast("uint8_t*",state.canvas.data)
    local function same(y1,y2,left,width)
        left,width=left or 0,width or 1072
        for y=y1,y2 do
            if raw:sub(y*1088+1+left,y*1088+left+width)~=ffi.string(pixels+y*state.canvas.stride+left,width) then
                return false
            end
        end
        return true
    end
    local footer,clock,forecast,headlines=same(1340,1419),same(145,305,40,450),same(235,288,545,470),same(420,1319)
    local badge=same(42,91,410,140)
    state.canvas:free()
    print(t,"clockMode",badge,"footer",footer,"clock",clock,"weather",forecast,"headlines",headlines)
    io.stdout:flush()
    assert(badge and footer and clock and headlines,"home screen not confirmed")
    assert(t==os.date("%Y%m%d%H%M"),"minute boundary; retry")
    return t
end
local first=measure()
assert(os.execute("sleep "..(64-os.date("*t").sec))==0)
local second=measure()
assert(first~=second,"clock did not advance")
print("PW3 home and clock matched on two different minutes")
