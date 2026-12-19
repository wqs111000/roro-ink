"""Drive the installed KOReader autosuspend implementation with a simulated PW3 clock."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/".trial/luatest"))
from lupa.luajit21 import LuaRuntime
lua=LuaRuntime()
lua.execute("""
local loaded=package.loaded
local yes=function() return true end
local no=function() return false end
local noop=function() end
local power={level=95,isCharging=no,isCharged=no,getCapacity=function(s) return s.level end,
    resetT1Timeout=function(s) s.resets=s.resets+1 end,resets=0}
local dev={isKindle=yes,canSuspend=yes,canPowerOff=no,hasAuxBattery=no,canStandby=no,
    getPowerDevice=function() return power end}
local ui={now=0,tasks={}}
function ui:scheduleIn(t,f) assert(t>0) self.tasks[f]=self.now+t end
function ui:suspend() self.sleep=self.now end
function ui:getElapsedTimeSinceBoot() return self.now end
function ui:getTopmostVisibleWidget() return self.top end
loaded.device=dev
loaded.pluginshare={}
loaded["ui/uimanager"]=ui
loaded["ui/time"]={to_number=function(t) return t end}
loaded["ui/widget/container/widgetcontainer"]={extend=function(_,t) return t end}
loaded.logger={dbg=noop}
for _,name in ipairs({"optmath","ui/network/manager","datetime","gettext","ffi/util"}) do loaded[name]={} end
G_reader_settings={isTrue=function(s,key) return s[key] end}
function test(auto,clock)
    local desk={owner={ui={autosuspend=auto}},mode="home"}
    ui.top=desk
    auto.task=function() auto:_schedule() end
    auto.kindle_task=function() auto:_schedule_kindle() end
    auto.last_t1_reset_time=0
    local function run(scenario)
        G_reader_settings.roroink_clock_eco=scenario=="eco"
        ui.top=scenario=="reading" and {} or desk
        desk.mode=scenario=="shelf" and "shelf" or "home"
        power.level=scenario=="low" and 19 or 95
        ui.now,ui.sleep,ui.tasks,power.resets=0,nil,{},0
        auto.last_t1_reset_time=0
        auto:onInputEvent()
        auto:_schedule()
        auto:_schedule_kindle()
        for t=1,7200 do
            ui.now=t
            if t%60==0 then clock.pulse(desk) end
            for f,due in pairs(ui.tasks) do
                if due==t then ui.tasks[f]=nil f() end
                if ui.sleep then break end
            end
            if ui.sleep then break end
        end
        if scenario=="clock" then
            assert(not ui.sleep and power.resets==30)
        else assert(ui.sleep==900,scenario) end
    end
    for _,s in ipairs({"eco","reading","shelf","low","clock"}) do run(s) end
    desk.paused=true
    ui.now=7300
    clock.pulse(desk)
    assert(auto.last_action_time==7200)
    desk.paused=false
    dev.screen_saver_mode=true
    clock.pulse(desk)
    assert(auto.last_action_time==7200)
    dev.screen_saver_mode=false
    desk.owner.ui.autosuspend=nil
    clock.pulse(desk)
    clock.pulse(desk)
    assert(power.resets==31)
end
""")
auto=lua.execute((root/"private/installer/PW3-2026.07.1/koreader/plugins/autosuspend.koplugin/main.lua").read_text(encoding="utf8"))
clock=lua.execute((root/"device/roroink.koplugin/roroink_clock.lua").read_text(encoding="utf8"))
lua.globals().test(auto,clock)
print("Simulated two hours using KOReader AutoSuspend: clock awake, eco/reader/shelf/low battery sleep at 900s, manual sleep respected.")
