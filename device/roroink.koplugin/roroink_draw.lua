local BB = require("ffi/blitbuffer")
local FT = require("ffi/freetype")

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

local function shortcuts(state)
    rect(58,319,956,2)
    rect(536,339,2,57,BB.Color8(175))
    rect(58,414,956,2)
    label("继续阅读",70,381,36,true)
    if state.recent then label("›",500,381,42,true,true) end
    label("我的书",568,381,36,true)
    label("›",1002,381,42,true,true)
end
local function header(state)
rect(0,0,W,310,white)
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
label(string.format("%02d:%02d",now.hour,now.min),52,283,152,true)
label(now.month.." 月 "..now.day.." 日  ·  星期"..week,1010,204,38,true,true)
label(state.weather,1010,263,29,false,true,false,516)

end
return function(state,clockOnly)
    canvas=state.canvas or BB.new(W,H,BB.TYPE_BB8)
    if not state.canvas then canvas:fill(white) end
    state.canvas=canvas
    if clockOnly then header(state) return end
    canvas:fill(white)
    if state.mode=="home" then
        header(state)
        shortcuts(state)
        label("技术观察",58,492,43,true)
        label("3D & Robotics Insights",273,489,27,false)
        rect(758,441,256,70)
        label(state.issue and (state.issue.number.." 期 · "..#state.articles.." 篇 ›") or "待同步",781,486,31,true,false,true)
        for i,item in ipairs(state.articles) do
            if i>4 then break end
            local name,desc=item.title:match("^(.-)：(.+)$")
            local y=578+(i-1)*126
            label(string.format("%02d",i),60,y,28,true)
            label(name or item.title,134,y,39,true,false,false,854)
            label(desc or item.body:match("[^\n]+") or "",135,y+43,31,false,false,false,850)
            rect(59,y+76,954,2)
        end
        if #state.articles==0 then label("暂无期刊，连接 Wi-Fi 后点下方同步",60,780,40) end
        label("深度报告",59,1098,40,true)
        label("全部 "..#state.reports.." 份  ›",1010,1098,32,false,true)
        for i=1,2 do
            local r=state.reports[i]
            if r then
                local y=1187+(i-1)*98
                label(r.ready and r.number or "待同步",60,y,29,true)
                label(r.title,188,y,33,false,false,false,826)
            end
        end
        if #state.reports==0 then label("联网同步后可离线阅读",60,1220,32) end
        rect(59,1321,954,2)
        label("往期 · "..#state.issues.." 期",60,1400,34,true)
        label(state.owner.syncing and "同步中…" or "联网同步",440,1400,34,true)
        label("退出桌面",1010,1400,34,true,true)
    else
        local shelf=state.mode=="shelf"
        label("‹ 返回",58,100,40,true)
        local reports=state.mode=="reports"
        local media=state.mode=="books" and "我的书"
        label(media or reports and "深度报告" or shelf and "技术观察 · 书架" or ("第 "..state.issue.number.." 期"),1010,100,48,true,true)
        rect(58,146,956,4)
        local rows=media and state.files or reports and state.reports or shelf and state.issues or state.articles
        if #rows==0 then
            label(media and "还没有本地书籍" or "请先联网同步",60,355,44,true)
            if media then
                label("把 EPUB 或 PDF 放入 Kindle 的",60,450,36)
                label("RoroInk/Books/",60,522,40,true)
            end
        end
        for i=1,8 do
            local idx=(state.page-1)*8+i
            local row=rows[idx]
            if not row then break end
            local y=150+(i-1)*145
            label(reports and not row.ready and "待" or row.number or string.format("%02d",idx),60,y+86,media and 28 or 36,true)
            local lines={"",""}
            local width=0
            for c in row.title:gmatch("[\1-\127\194-\244][\128-\191]*") do
                width=width+(#c==1 and 0.63 or 1)
                local k=width<=21 and 1 or 2
                lines[k]=lines[k]..c
            end
            label(lines[1],190,y+(lines[2]=="" and 86 or 60),36,true,false,false,822)
            if lines[2]~="" then label(lines[2],190,y+112,34,false,false,false,822) end
            rect(58,y+143,956,2)
        end
        label("上一页",58,1400,36,true)
        label(state.page.." / "..math.max(1,math.ceil(#rows/8)),536,1400,36,false,true)
        label("下一页",1010,1400,36,true,true)
    end
end
