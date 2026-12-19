local BB = require("ffi/blitbuffer")
local FT = require("ffi/freetype")
local ffi = require("ffi")
local W,H=1072,1448
local canvas
local black,white=BB.Color8(0),BB.Color8(255)

local function rect(x,y,w,h,c)
    canvas:paintRect(x,y,w,h,c or black)
end
local function read(path)
    local f=io.open(path,"r")
    if not f then return "" end
    local s=f:read("*a")
    f:close()
    return s
end
local fonts={}
local function label(s,x,y,size,bold,right,reverse,limit)
    local glyphs,width={},0
    for c in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
        local a,b,d,e=c:byte(1,4)
        local cp=e and (a%8*262144+b%64*4096+d%64*64+e%64)
            or d and (a%16*4096+b%64*64+d%64) or b and (a%32*64+b%64) or a
        local latin=cp<128
        local face=latin and (bold and "fonts/noto/NotoSans-Bold.ttf" or "fonts/noto/NotoSans-Regular.ttf")
            or "fonts/noto/NotoSansCJKsc-Regular.otf"
        local key=face..size
        fonts[key]=fonts[key] or FT.newFaceSize(face,size)
        local g=fonts[key]:renderGlyph(cp,bold and not latin)
        if limit and width+g.ax>limit-size then
            local dots=FT.newFaceSize("fonts/noto/NotoSansCJKsc-Regular.otf",size)
            glyphs[#glyphs+1]=dots:renderGlyph(8230,false)
            break
        end
        glyphs[#glyphs+1]=g
        width=width+g.ax
    end
    if right then x=x-width end
    for _,g in ipairs(glyphs) do
        if g.bb:getWidth()>0 then
            canvas:colorblitFrom(g.bb,x+g.l,y-g.t,0,0,g.bb:getWidth(),g.bb:getHeight(),reverse and white or black)
        end
        x=x+g.ax
    end
end

local function landscape()
-- Layered ink mountains, a halftone sun and pine silhouettes.
local pix=ffi.cast("uint8_t*",canvas.data)
local stride=tonumber(canvas.stride)
local function dot(x,y,c) pix[y*stride+x]=c end
local sin,floor=math.sin,math.floor
local function ridge(x,p)
    return 8*sin(x/68+p)+5*sin(x/26+p*3)+2*sin(x/7+p)+sin(x/2+p)
end
for x=0,W-1 do
    local far=floor(459-30*math.exp(-((x-252)/115)^2)+ridge(x,1))
    local mid=floor(483-27*math.exp(-((x-862)/182)^2)+ridge(x,3))
    local near=floor(494-22*math.exp(-((x-100)/190)^2)+ridge(x,4)*.6)
    for y=410,504 do
        local v=255
        if (x-730)^2+(y-441)^2<27^2 then v=0 end
        if y>=far then v=math.min(255,116+(y-far)*4) end
        if y>=mid then v=math.min(220,42+(y-mid)*5) end
        if y>=near then v=0 end
        if v<255 then dot(x,y,((x*13+y*7+floor(x/3)*3)%23)*11<v and 255 or 0) end
    end
end

end
local function header(state)
rect(0,0,W,355,white)
local batt=tonumber(read("/sys/class/power_supply/battery/capacity")) or
    tonumber(read("/sys/class/power_supply/max77696-battery/capacity"))
local online=read("/sys/class/net/wlan0/carrier"):match("1")
local now=os.date("*t")
local week=({"日","一","二","三","四","五","六"})[now.wday]
-- Header and mark
for i=0,2 do rect(60+i*16,68-i*10,11,14+i*10) end
label("RORO INK",126,83,39,true)
if state.clockMode then label(state.clockMode,535,80,30,true,true) end
label(online and "Wi-Fi" or "离线",824,80,30,true,true)
if batt then
    label(batt.."%",931,80,30,false,true)
    rect(948,54,56,29) rect(1004,63,5,11)
    rect(951,57,50,23,white) rect(954,60,math.floor(batt*.44),17)
end
rect(58,111,956,3)
label(string.format("%02d:%02d",now.hour,now.min),47,338,211,true)
label(now.year.." 年",1010,207,34,false,true)
label(now.month.." 月 "..now.day.." 日",1010,275,48,true,true)
label("星期"..week,1010,336,39,false,true)

end
return function(state,clockOnly)
    canvas=state.canvas or BB.new(W,H,BB.TYPE_BB8)
    if not state.canvas then canvas:fill(white) end
    state.canvas=canvas
    if clockOnly then header(state) return end
    canvas:fill(white)
    if state.mode=="home" then
        landscape()
        header(state)
        rect(48,354,970,55,white)
        label(state.weather,60,394,32,false,false,false,948)
        label("3D & Robotics Insights",58,584,53,true)
        rect(777,522,236,74)
        label(state.issue and ("第 "..state.issue.number.." 期") or "待同步",805,574,35,true,false,true)
        for i,item in ipairs(state.articles) do
            if i>3 then break end
            local name,desc=item.title:match("^(.-)：(.+)$")
            local y=670+(i-1)*150
            label(string.format("%02d",i),61,y,31,true)
            label(name or item.title,154,y,44,true,false,false,854)
            label(desc or item.body:match("[^\n]+") or "",155,y+52,32,false,false,false,850)
            rect(59,y+93,954,2)
        end
        if #state.articles==0 then label("暂无期刊，连接 Wi-Fi 后点下方同步",60,780,40) end
        if state.issues[2] then
            label("往期回顾",59,1123,36,true)
            label("全部期刊  ›",1010,1122,31,false,true)
            for i=2,3 do
                local prior=state.issues[i]
                if prior then
                    local y=1200+(i-2)*90
                    label("第 "..prior.number.." 期",60,y,30,true)
                    label(prior.title,246,y,33,false,false,false,768)
                end
            end
        end
        rect(59,1321,954,2)
        label("书架 · "..#state.issues.." 期",60,1400,34,true)
        label(state.owner.syncing and "同步中…" or "联网同步",440,1400,34,true)
        label("退出桌面",1010,1400,34,true,true)
    else
        local shelf=state.mode=="shelf"
        label("‹ 返回",58,100,40,true)
        label(shelf and "本地书架" or ("第 "..state.issue.number.." 期"),1010,100,48,true,true)
        rect(58,146,956,4)
        local rows=shelf and state.issues or state.articles
        for i=1,8 do
            local idx=(state.page-1)*8+i
            local row=rows[idx]
            if not row then break end
            local y=150+(i-1)*145
            label(row.number or string.format("%02d",idx),60,y+86,36,true)
            label(row.title,190,y+86,39,true,false,false,822)
            rect(58,y+143,956,2)
        end
        label("上一页",58,1400,36,true)
        label(state.page.." / "..math.max(1,math.ceil(#rows/8)),480,1400,36)
        label("下一页",1010,1400,36,true,true)
    end
end
