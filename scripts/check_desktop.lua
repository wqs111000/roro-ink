-- Run in the KOReader directory. No framebuffer writes or input device access.
require("setupkoenv")
local stage=assert(arg[1])
package.path=stage.."/roroink.koplugin/?.lua;"..package.path
local ui={scheduleIn=function(self,t,fn) self.timer=fn end,unschedule=function(self) self.timer=nil end,
    setDirty=function() end,show=function(self,item) self.item=item end,close=function(self,w) w:onCloseWidget() end}
package.loaded["ui/uimanager"]=ui
local power={getCapacity=function() return 90 end}
package.loaded.device={screen={},getPowerDevice=function() return power end}
package.loaded.pluginshare={}
G_reader_settings={isTrue=function(self,k) return self[k]==true end,saveSetting=function(self,k,v) self[k]=v end}
package.loaded["ui/widget/textviewer"]={new=function(_,t) return t end}
local weather=require("roroink_weather")
local city=weather.defaultCity(stage)
if city~="" then
    print(weather.fetch(stage,city))
    print(weather.label(stage,city))
end
local owner={city=function() return city end, status=function(self) self.statusOpened=true end, manual=function(self) self.called=true end}
function owner:lastReading() return self.last end
function owner:openBook(path,_,title)
    self.last={path=path,title=title}
    self.path=path
end
local beats=0
owner.ui={autosuspend={onInputEvent=function() beats=beats+1 end,kindle_task=function() end,auto_suspend_timeout_seconds=900}}
local desk=require("roroink_desktop"):new{dir=stage,owner=owner}
local Geom=require("ui/geometry")
local function tap(x,y)
    assert(desk:onGesture{ges="tap",pos=Geom:new{x=x,y=y,w=1,h=1}})
end
ui.getTopmostVisibleWidget=function() return desk end
desk:onShow()
assert(beats==1)
tap(290,200)
assert(desk.clockMode=="省电")
ui.timer()
assert(beats==1)
tap(290,200)
assert(desk.clockMode=="桌钟" and beats==2)
print(#desk.issues,#desk.articles)
desk.weather=city.."  ·  "..weather.label(stage,city)
require("roroink_draw")(desk)
desk.canvas:writePNG(stage.."/home.png")
ui.timer()
desk.bookDir=stage.."/documents"
assert(os.execute("mkdir -p "..stage.."/Books")==0)
local f=assert(io.open(stage.."/Books/example.txt","w"))
f:write("test")
f:close()
tap(850,350)
assert(desk.mode=="books" and #desk.files==1)
tap(350,200)
assert(owner.path==stage.."/Books/example.txt" and owner.last.title=="example")
tap(60,100)
assert(desk.recent==owner.last)
owner.path=nil
tap(390,355)
assert(owner.path==stage.."/Books/example.txt")
tap(400,80)
assert(owner.statusOpened)
for i=1,4 do
    tap(206,578+(i-1)*126)
    assert(owner.path==stage.."/Note-"..desk.issue.number.."-"..i..".html")
end
assert(#desk.reports>=9,"Expected enough reports to test pagination, got "..#desk.reports)
for i=1,2 do
    tap(426,1187+(i-1)*98)
    assert(owner.path==desk.reports[i].path)
end
tap(912,1110)
assert(desk.mode=="reports")
desk.canvas:writePNG(stage.."/reports.png")
tap(970,1390)
assert(desk.page==2)
tap(350,200)
assert(owner.path==desk.reports[9].path)
tap(60,100)
desk:restore{mode="reports",page=2}
assert(desk.page==2 and desk.mode=="reports")
tap(60,100)
tap(910,479)
assert(desk.mode=="contents" and desk.issue==desk.issues[1])
desk.canvas:writePNG(stage.."/contents.png")
tap(60,100)
tap(180,1390)
assert(desk.mode=="shelf")
desk.canvas:writePNG(stage.."/shelf.png")
tap(970,1390)
assert(desk.page==2)
tap(400,195)
assert(desk.mode=="contents" and desk.issue==desk.issues[9])
tap(60,100)
assert(desk.page==2 and desk.mode=="shelf")
tap(60,100)
assert(desk.mode=="home")
tap(510,1380)
assert(owner.called)
desk:onSuspend()
assert(not ui.timer)
desk:onResume()
assert(ui.timer)
tap(932,1380)
assert(desk.closed and not ui.timer)
print("desktop routes OK")


-- Isolate the network test from the live plugin and its settings.
assert(stage=="/tmp/ri050")
local source=assert(io.open(stage.."/roroink.koplugin/main.lua","r"))
local code=source:read("*a")
source:close()
local replaced,n=code:gsub('local dir = "/mnt/us/RoroInk"','local dir = "'..stage..'"')
assert(n==1)
package.loaded["ui/widget/infomessage"]={new=function(_,item) return item end}
package.loaded["ui/network/manager"]={isConnected=function() return true end}
G_reader_settings={readSetting=function() end,isTrue=function() return false end}
local plugin=assert(loadstring(replaced))():new{ui={document=true,menu={registerToMainMenu=function() end}}}
os.remove(stage.."/checked")
os.remove(stage.."/weather.json")
assert(ui.timer)
ui.timer()
for i=1,180 do
    if not plugin.syncing then break end
    os.execute("sleep 1")
    ui.timer()
end
assert(not plugin.syncing)
plugin:status()
print(ui.item.text)
assert(ui.item.text:find("启动") and ui.item.text:find("期刊成功") and ui.item.text:find("天气成功"))
assert(ui.item.text:find("本期全文 4 篇") and not ui.item.text:find("待重试"))
print("staged network sync OK")
