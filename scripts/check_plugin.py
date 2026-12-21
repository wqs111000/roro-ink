"""Run the actual Lua sync module under LuaJIT. Requires lupa."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import os
from lupa.luajit21 import LuaRuntime, LuaError

ROOT = Path(__file__).resolve().parents[1]
plugin = ROOT / "device/roroink.koplugin"
lua = LuaRuntime(unpack_returned_tuples=True)
if os.name == "nt":
    # Emulate Linux rename(2) replacement semantics on the Windows test host.
    lua.globals().os.rename = lambda a, b: os.replace(a,b) is None
for path in plugin.glob("*.lua"):
    lua.compile(path.read_text(encoding="utf8"))
module = lua.execute((plugin / "roroink_sync.lua").read_text(encoding="utf8"))


from sample_issues import build_sample
samples = TemporaryDirectory()
build_sample(samples.name)


def fixture(name):
    return (Path(samples.name) / name).read_text(encoding="utf8")


def reject(directory, fetch):
    before = module.latest(directory)
    saved = Path(before[0]).read_bytes()
    try:
        module.sync(directory, fetch)
    except LuaError:
        pass
    else:
        raise AssertionError("bad issue accepted")
    assert module.latest(directory) == before and Path(before[0]).read_bytes() == saved


with TemporaryDirectory(dir=ROOT) as tmp:
    for i in range(1, 11):
        n = f"{i:03}"
        assert module.sync(tmp, lambda f: fixture(n+".html" if f=="index.html" else f)) == n
        file, number = module.latest(tmp)
        assert number == n
        body = Path(file).read_text(encoding="utf8")
        assert body.count('<h1 id="a') == fixture(n+".html").count('class="item"')
        assert "<script" not in body and "技术要点" in body
    assert len(list(Path(tmp).glob("*.html"))) == 10
    reject(tmp, lambda f: None)
    reject(tmp, lambda f: fixture(f)[:200] if f=="010-2.html" else fixture(f))
    reject(tmp, lambda f: fixture("009.html"))
    reject(tmp, lambda f: fixture(f).replace("010-1.html","../../test"))
    reject(tmp, lambda f: fixture(f).replace("技术要点","<script>alert(1)</script>"))
    assert module.sync(tmp, fixture) == "010"
    if "--online" in sys.argv:
        # Windows cmd uses double quotes for curl URL arguments.
        lua.execute('local p=io.popen; io.popen=function(c,m) local s=c:gsub(string.char(39),string.char(34));return p(s,m) end')
        assert int(module.sync(tmp)) >= 10
        print("Live HTTPS + LuaJIT sync OK")
samples.cleanup()
print("10 issues, 40 articles, offline/recovery and invalid input checks passed")

# Exercise callbacks without claiming access to a Kindle or an actual RTC alarm.
lua.execute("""
local ui = {}
function ui:scheduleIn(t,fn) self.t=t self.next=fn end
function ui:unschedule(fn) if self.next==fn then self.next=nil end end
local net = {online=false}
function net:isConnected() return self.online end
local saved = false
local stamp
local disk = {}
function disk.attributes(path)
    if path:match("/checked$") then return stamp end
    return true
end
local loaded=package.loaded
loaded["device"]={}
G_reader_settings={readSetting=function(s,k,d) return s[k] or d end,isTrue=function(s,k) return s[k]==true end,
                   saveSetting=function(s,k,v) s[k]=v end}
loaded["ui/widget/container/widgetcontainer"]={extend=function(_,p) return p end}
loaded["ui/uimanager"]=ui
loaded["ui/widget/infomessage"]={}
loaded["ui/network/manager"]=net
loaded["libs/libkoreader-lfs"]=disk
loaded["ffi/util"]={runInSubProcess=function(fn) fn() return 1 end,
                    isSubProcessDone=function() return true end}
loaded["roroink_sync"]={latest=function() if saved then return "file","010" end end,
    sync=function() saved=true return "010" end}
local files={}
local base="/mnt/us/RoroInk/"
io.open=function(path,mode)
    if mode=="r" and not files[path] then return nil end
    return {write=function(_,s) files[path]=s return true end,
            read=function() return files[path] end,close=function() return true end}
end
os.rename=function(src,dst)
    files[dst]=assert(files[src])
    files[src]=nil
    if dst==base.."checked" then stamp=os.time() end
    return true
end
os.remove=function(path) files[path]=nil end
loaded["ui/widget/infomessage"].new=function(_,v) return v end
ui.show=function(_,v) ui.text=v.text end
function check_events(plugin)
    plugin.ui={menu={registerToMainMenu=function() end}}
    plugin:init()
    assert(ui.t==12)
    ui.next()
    assert(ui.t==900 and not saved)
    net.online=true
    plugin:onNetworkConnected()
    assert(ui.t==5)
    ui.next()
    assert(ui.t==1)
    ui.next()
    assert(ui.t==21600 and saved)
    plugin:onResume()
    assert(ui.t==12)
    ui.next()
    assert(ui.t>21000)
    assert(files[base.."sync-status"]:find("网络恢复") and files[base.."sync-status"]:find("期刊成功"))
    local original=loaded.roroink_sync.sync
    loaded.roroink_sync.sync=function() error("offline") end
    local prior=stamp
    plugin:refresh(true)
    ui.next()
    assert(stamp==prior and files[base.."checked"]=="010" and files[base.."sync-status"]:find("期刊失败"))
    assert(ui.t==900)
    loaded.roroink_sync.sync=original
    plugin:onSuspend()
    assert(ui.next==nil)
    plugin:onNetworkConnected()
    assert(ui.next==nil)
    plugin:onResume()
    assert(ui.t==12 and plugin.reason=="唤醒")
    plugin:status()
    assert(ui.text:find("手动") and ui.text:find("期刊失败"))
    plugin:onCloseWidget()
    assert(ui.next==nil)
end
function check_rtc(plugin, mgr)
    local dev=loaded["device"]
    dev.wakeup_mgr=mgr
    local battery=90
    dev.getPowerDevice=function() return {getCapacity=function() return battery end} end
    plugin.ui={menu={registerToMainMenu=function() end}}
    stamp=nil
    saved=false
    net.online=false
    local radio=false
    function net:isWifiOn() return radio end
    function net:restoreWifiAsync() radio=true end
    function net:turnOffWifi() radio=false self.online=false end
    local other=function() error("wrong callback") end
    mgr:addTask(35000,other)
    plugin:init()
    local items={}
    plugin:addToMainMenu(items)
    local menu=items.roroink.sub_item_table_func()
    assert(#mgr._task_queue==1)
    menu[3].callback()
    menu[4].callback()
    assert(#mgr._task_queue==2 and mgr._task_queue[1].callback==plugin.alarm)
    assert(mgr:wakeupAction(90))
    assert(#mgr._task_queue==1 and mgr._task_queue[1].callback==other)
    ui.next()
    assert(radio and not saved)
    net.online=true
    ui.next()
    ui.next()
    assert(saved and not radio and #mgr._task_queue==2)
    assert(files[base.."sync-status"]:find("定时唤醒"))
    stamp=nil
    radio=true
    net.online=true
    plugin:scheduled()
    ui.next()
    assert(radio)
    radio=false
    net.online=false
    stamp=nil
    plugin:scheduled()
    for i=1,10 do ui.next() end
    assert(not radio and plugin.due-os.time()<=3600)
    battery=10
    plugin:onSuspend()
    assert(#mgr._task_queue==1 and not plugin.due)
    battery=80
    plugin:onSuspend()
    assert(#mgr._task_queue==2)
    battery=78
    plugin:onResume()
    plugin:status()
    assert(ui.text:find("80%%") and ui.text:find("78%%"))
    menu[3].callback()
    assert(#mgr._task_queue==1 and mgr._task_queue[1].callback==other)
    plugin:onCloseWidget()
end
""")
lua.globals().check_events(lua.execute((plugin / "main.lua").read_text(encoding="utf8")))
print("Mock KOReader startup, offline retry, reconnect, resume and close passed")
frontend=ROOT/"private/installer/PW3-2026.07.1/koreader/frontend"
lua.execute("""
package.loaded["ffi/rtc"]={secondsFromNowToEpoch=function(_,s) return os.time()+s end}
package.loaded["logger"]={dbg=function() end,info=function() end}
""")
mgr=lua.execute((frontend/"device/wakeupmgr.lua").read_text(encoding="utf8"))
rtc=lua.execute((frontend/"device/kindle/mockrtc.lua").read_text(encoding="utf8"))
rtc.validateWakeupAlarmByProximity=lua.eval("function() return true end")
instance=mgr.new(mgr,lua.table(rtc=rtc))
lua.globals().check_rtc(lua.execute((plugin/"main.lua").read_text(encoding="utf8")),instance)

lua.execute("""
local pending, level, writes = {}, nil, 0
local power = {
    turnOffFrontlight=function() level=0 writes=writes+1 end,
    setIntensity=function(_,value) level=value writes=writes+1 end,
}
package.loaded.device = {
    hasFrontlight=function() return true end,
    getPowerDevice=function() return power end,
}
package.loaded["ui/uimanager"] = {
    scheduleIn=function(_,delay,fn) pending[fn]=delay end,
    unschedule=function(_,fn) pending[fn]=nil end,
}
function check_frontlight(plugin)
    local real_time = os.time
    local day = {year=2026, month=12, day=21, hour=6, min=59, sec=59}
    local now=real_time(day)
    os.time=function(t) return t and real_time(t) or now end
    plugin.frontlightTimer=function() plugin:applyFrontlightSchedule() end
    local timer=plugin.frontlightTimer
    timer()
    assert(level==3 and pending[timer]==1)
    now=now+1
    timer()
    assert(level==0 and pending[timer]==11*3600)
    now=now+11*3600
    timer()
    assert(level==3 and pending[timer]==13*3600)
    plugin.suspended=true
    timer()
    assert(not pending[timer] and writes==3)
    now=now+14*3600
    plugin.suspended=false
    timer()
    assert(level==0 and pending[timer]==10*3600)
    G_reader_settings:saveSetting("roroink_frontlight_schedule_disabled",true)
    timer()
    assert(not pending[timer] and writes==4)
    os.time=real_time
end
""")
lua.globals().check_frontlight(lua.execute((plugin/"main.lua").read_text(encoding="utf8")))
print("Frontlight schedule passed at 07:00, 18:00, after suspend and when disabled")
print("KOReader queue + simulated wake, radio ownership, timeout, low power and cancellation passed")
