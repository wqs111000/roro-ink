local Widget = require("ui/widget/container/widgetcontainer")
local UI = require("ui/uimanager")
local Info = require("ui/widget/infomessage")
local Network = require("ui/network/manager")
local ffiutil = require("ffi/util")
local lfs = require("libs/libkoreader-lfs")
local sync = require("roroink_sync")
local Device = require("device")
local Plugin = Widget:extend{ name = "roroink", is_doc_only = false }
local dir = "/mnt/us/RoroInk"
local busy = false
local function note(text)
    UI:show(Info:new{text=text, timeout=4})
end

local function readLine(name)
    local f=io.open(dir.."/"..name,"r")
    if not f then return end
    local text=f:read("*l")
    f:close()
    return text
end

local function saveLine(name,value)
    local path=dir.."/"..name
    local f=io.open(path..".tmp","w")
    if not f then return false end
    local ok=f:write(value)
    local closed=f:close()
    if ok and closed and os.rename(path..".tmp",path) then return true end
    os.remove(path..".tmp")
    return false
end

local function recordPower(name)
    local power=Device.getPowerDevice and Device:getPowerDevice()
    local level=power and tonumber(power:getCapacity())
    if level then saveLine(name,os.date("%m-%d %H:%M  ")..level.."%") end
end

function Plugin:status()
    local function checked(name)
        local stamp=lfs.attributes(dir.."/"..name,"modification")
        return stamp and os.date("%m-%d %H:%M",stamp) or "暂无"
    end
    UI:show(Info:new{text=table.concat({
        "Roro Ink  0.5.1",
        busy and "正在同步" or readLine("sync-status") or "等待下一次更新",
        "期刊上次成功  "..checked("checked"),
        "天气缓存  "..(self:city()=="" and "已关闭" or checked("weather.json")),
        "上次休眠  "..(readLine("last-sleep") or "暂无"),
        "上次唤醒  "..(readLine("last-resume") or "暂无"),
        "定时唤醒  "..(G_reader_settings:isTrue("roroink_rtc") and "已开启" or "关闭"),
    },"\n")})
end

local function age()
    local timestamp = lfs.attributes(dir.."/checked","modification")
    if not timestamp or not sync.latest(dir) then return math.huge end
    local elapsed = os.time()-timestamp
    if readLine("books-pending")=="1" and elapsed>=0 then elapsed=elapsed+20700 end
    return elapsed < 0 and math.huge or elapsed
end

local function enabled(key)
    return G_reader_settings:isTrue("roroink_"..key)
end

local function lowBattery()
    local power = Device:getPowerDevice()
    if not power then return true end
    local level = tonumber(power:getCapacity())
    return not level or level < 20
end

function Plugin:cancelAlarm()
    if Device.wakeup_mgr and self.alarm then
        Device.wakeup_mgr:removeTasks(nil, self.alarm)
    end
    self.due = nil
end

function Plugin:arm(delay)
    self:cancelAlarm()
    if self.closed or not Device.wakeup_mgr or not enabled("rtc") or lowBattery() then return end
    delay = math.max(300, math.ceil(delay))
    Device.wakeup_mgr:addTask(delay, self.alarm)
    self.due = os.time()+delay
end

function Plugin:releaseRadio()
    if self.ownRadio then
        self.ownRadio = false
        Network:turnOffWifi()
    end
end

function Plugin:scheduled()
    if self.closed or not enabled("rtc") or lowBattery() then return end
    self:arm(21600)
    if busy then return end
    if age()<21600 then self:arm(21600-age()) return end
    if Network:isConnected() then return self:refresh(false,"定时唤醒") end
    if not Network:isWifiOn() then
        if not enabled("radio") then return end
        self.ownRadio = true
        Network:restoreWifiAsync()
    end
    local remaining = 10
    self.waitNetwork = function()
        if self.closed or not enabled("rtc") then return self:releaseRadio() end
        if Network:isConnected() then
            if not busy then self:refresh(false,"定时唤醒") end
            return
        end
        remaining = remaining-1
        if remaining > 0 then UI:scheduleIn(3,self.waitNetwork)
        else
            self:releaseRadio()
            self:arm(3600)
        end
    end
    UI:scheduleIn(3,self.waitNetwork)
end

function Plugin:queue(delay,reason)
    self.reason=reason or "后台检查"
    UI:unschedule(self.check)
    if not self.closed and not self.suspended then UI:scheduleIn(delay, self.check) end
end

function Plugin:city()
    local saved=G_reader_settings:readSetting("roroink_city")
    if saved~=nil then return saved end
    if Device.screen then return require("roroink_weather").defaultCity(dir) end
    return ""
end

function Plugin:manual()
    Network:runWhenOnline(function() self:refresh(true) end)
end

function Plugin:setCity()
    local input
    input=require("ui/widget/inputdialog"):new{
        title="天气城市 · Open-Meteo（留空关闭）",input=self:city(),
        buttons={{ {text="取消",callback=function() UI:close(input) end},
            {text="保存",is_enter_default=true,callback=function()
                local city=input:getInputText():match("^%s*(.-)%s*$")
                if #city>80 or city:find("%c") then note("请填写简短的城市名称") return end
                UI:close(input)
                G_reader_settings:saveSetting("roroink_city",city)
                if self.desk then self.desk:update() end
                if city~="" then self:manual() end
            end} }},
    }
    UI:show(input)
    input:onShowKeyboard()
end

local returnDesk
function Plugin:lastReading()
    local item=G_reader_settings:readSetting("roroink_last_reading")
    if type(item)=="table" and type(item.title)=="string" and type(item.path)=="string"
        and lfs.attributes(item.path,"mode")=="file" then return item end
end

function Plugin:openBook(path,desk,title)
    if lfs.attributes(path,"mode")~="file" then
        note("尚未缓存，请返回桌面联网同步") return
    end
    if title then G_reader_settings:saveSetting("roroink_last_reading",{path=path,title=title}) end
    returnDesk={mode=desk.mode,number=desk.issue and desk.issue.number,
        page=desk.page,parentPage=desk.parentPage}
    UI:close(desk)
    require("apps/reader/readerui"):showReader(path)
end

function Plugin:openDesktop()
    if self.closed or self.desk then return end
    if Device.screen:getWidth()~=1072 or Device.screen:getHeight()~=1448 then
        note("请切换到 PW3 竖屏后打开桌面") return
    end
    local ok,desk=pcall(function()
        return require("roroink_desktop"):new{owner=self,dir=dir}
    end)
    if not ok then
        require("logger").warn("Roro Ink",desk)
        note("桌面未能打开，仍可从菜单阅读期刊") return
    end
    if G_reader_settings:readSetting("screensaver_type")=="disable" and
        G_reader_settings:isTrue("screensaver_show_message") then
        G_reader_settings:saveSetting("roroink_restore_message",true)
        G_reader_settings:saveSetting("screensaver_show_message",false)
    end
    if returnDesk then desk:restore(returnDesk) returnDesk=nil end
    self.desk=desk
    UI:show(desk,"full")
end

function Plugin:refresh(manual,reason)
    if self.closed or (self.suspended and reason~="定时唤醒") then return end
    reason=manual and "手动" or reason or "后台检查"
    if busy then
        if manual then note("正在同步") end
        self:queue(60)
        return
    end
    local city=self:city()
    local wt=lfs.attributes(dir.."/weather.json","modification")
    local updateWeather=city~="" and (manual or not wt or os.time()-wt>=3600 or wt>os.time()
        or require("roroink_weather").label(dir,city)=="天气 暂无数据")
    local updateIssue=manual or age()>=21600
    if not updateIssue and not updateWeather then
        self:releaseRadio()
        self:queue(math.max(60,math.min(21600-age(),city~='' and 3600-(os.time()-wt) or 21600)))
        return
    end
    if not Network:isConnected() then
        self:releaseRadio()
        if manual then note("请连接 Wi-Fi 后重试") end
        self:queue(900)
        return
    end
    if not lfs.attributes(dir) and not lfs.mkdir(dir) then
        self:releaseRadio()
        if manual then note("无法创建期刊目录") end
        self:queue(900)
        return
    end
    local marker = dir.."/checked"
    local result="sync-result"
    os.remove(dir.."/"..result)
    self.syncing=true
    if self.desk then self.desk:update() end
    busy = true
    local pid = ffiutil.runInSubProcess(function()
        local ok, number, count, failed = false,nil
        if updateIssue then ok,number,count,failed=pcall(sync.sync,dir) end
        local detail=""
        if ok then
            if count then
                detail="  本期全文 "..count.." 篇"
                if failed>0 then detail=detail.."  待重试 "..failed.." 项" end
                saveLine("books-pending",failed>0 and "1" or "0")
            end
            ok=saveLine("checked",number)
        end
        local weatherOK=false
        if updateWeather then
            local ran,success=pcall(require("roroink_weather").fetch,dir,city)
            weatherOK=ran and success
        end
        saveLine(result,(ok and "1" or "0")..(weatherOK and "1" or "0")..detail)
    end)
    if not pid then
        busy = false
        self.syncing=false
        if self.desk and self.desk.mode=='home' then self.desk:home() end
        self:releaseRadio()
        if manual then note("无法启动同步任务") end
        self:queue(900)
        return
    end
    local function poll()
        if not ffiutil.isSubProcessDone(pid) then UI:scheduleIn(1,poll) return end
        busy = false
        self.syncing=false
        if self.desk and self.desk.mode=='home' then self.desk:home() end
        local _, number = sync.latest(dir)
        local flags=readLine(result) or "00"
        local ok=number and (not updateIssue or flags:sub(1,1)=="1") and lfs.attributes(marker)
        local weatherOK=flags:sub(2,2)=="1"
        local report=reason.." "..os.date("%m-%d %H:%M")
        if updateIssue then report=report..(ok and "  期刊成功" or "  期刊失败") end
        if updateWeather then report=report..(weatherOK and "  天气成功" or "  天气失败") end
        saveLine("sync-status",report..flags:sub(3))
        if self.desk and self.desk.mode=="reports" then
            self.desk:restore{mode="reports",page=self.desk.page}
        end
        self:releaseRadio()
        if not self.closed then self:arm(ok and 21600-age() or 3600) end
        if manual and not self.closed then
            note((ok and ("已保存第 "..number.." 期") or "同步失败，保留原有期刊")..flags:sub(3)..(updateWeather and not weatherOK and "\n天气更新失败" or ""))
        end
        local wait=ok and math.max(60,21600-age()) or 900
        if self:city()~="" then
            local stamp=lfs.attributes(dir.."/weather.json","modification")
            wait=math.min(wait,stamp and os.time()-stamp<3600 and 3600 or 900)
        end
        self:queue(wait)
    end
    UI:scheduleIn(1,poll)
end

function Plugin:applyFrontlightSchedule()
    UI:unschedule(self.frontlightTimer)
    if self.closed or self.suspended or enabled("frontlight_schedule_disabled")
        or not Device.hasFrontlight or not Device:hasFrontlight() then return end

    local now=os.time()
    local change=os.date("*t",now)
    local day=change.hour>=7 and change.hour<18
    local power=Device:getPowerDevice()
    if power then
        if day then power:turnOffFrontlight()
        else power:setIntensity(3) end
    end

    if change.hour>=18 then change.day=change.day+1 end
    change.hour,change.min,change.sec=day and 18 or 7,0,0
    change.isdst=nil
    UI:scheduleIn(math.max(1,os.time(change)-now),self.frontlightTimer)
end

local started=false
function Plugin:init()
    if enabled("restore_message") then
        G_reader_settings:saveSetting("screensaver_show_message",true)
        G_reader_settings:saveSetting("roroink_restore_message",false)
    end
    if Device.screen and not self.ui.document and (not started or returnDesk) then
        started=true
        if returnDesk or not enabled("skip_desktop") then
            UI:scheduleIn(1,function() self:openDesktop() end)
        end
    end
    self.ui.menu:registerToMainMenu(self)
    self.check = function() self:refresh(false,self.reason) end
    self.dispatch = function() self:scheduled() end
    -- WakeupMgr removes the first queue entry *after* calling us.
    -- Defer rearming to avoid removing another plugin's next event.
    self.alarm = function()
        self.due = nil
        UI:scheduleIn(1,self.dispatch)
    end
    self:arm(21600-age())
    self:queue(12,"启动")
    self.frontlightTimer=function() self:applyFrontlightSchedule() end
    self:applyFrontlightSchedule()
end
function Plugin:onSuspend()
    self.suspended=true
    UI:unschedule(self.check)
    UI:unschedule(self.frontlightTimer)
    recordPower("last-sleep")
    if not Device.wakeup_mgr or not enabled("rtc") then return end
    if not self.due or self.due<=os.time() or lowBattery() then self:arm(21600-age()) end
end
function Plugin:onResume()
    self.suspended=false
    recordPower("last-resume")
    self.ownRadio = false
    self:queue(12,"唤醒")
    self:applyFrontlightSchedule()
end
function Plugin:onNetworkConnected() self:queue(5,"网络恢复") end
function Plugin:stopScheduled()
    self:cancelAlarm()
    UI:unschedule(self.dispatch)
    if self.waitNetwork then UI:unschedule(self.waitNetwork) end
    self:releaseRadio()
end
function Plugin:onCloseWidget()
    self.closed = true
    if self.desk then UI:close(self.desk) end
    self:stopScheduled()
    UI:unschedule(self.check)
    UI:unschedule(self.frontlightTimer)
end

function Plugin:addToMainMenu(items)
    items.roroink = {
        text="Roro Ink · 技术观察",
        sub_item_table_func=function()
            local path, number = sync.latest(dir)
            return {
                {text=number and ("离线摘要 · 第 "..number.." 期") or "尚无离线刊",
                 enabled=path~=nil, callback=function()
                     if path then require("apps/reader/readerui"):showReader(path) end
                 end},
                {text="立即联网同步",callback=function()
                    Network:runWhenOnline(function() self:refresh(true) end)
                end},
                {text=Device.wakeup_mgr and "每 6 小时唤醒同步（试验）" or "当前环境不支持定时唤醒",
                 enabled=Device.wakeup_mgr~=nil, checked_func=function() return enabled("rtc") end,
                 callback=function()
                    G_reader_settings:saveSetting("roroink_rtc",not enabled("rtc"))
                    if enabled("rtc") then self:arm(21600-age()) else self:stopScheduled() end
                 end},
                {text="定时同步时允许临时开启 Wi-Fi",
                 enabled=Device.wakeup_mgr~=nil, checked_func=function() return enabled("radio") end,
                 callback=function()
                    G_reader_settings:saveSetting("roroink_radio",not enabled("radio"))
                    if not enabled("radio") then self:releaseRadio() end
                 end},
                {text="打开独立桌面",callback=function() self:openDesktop() end},
                {text="启动 KOReader 时打开桌面",checked_func=function() return not enabled('skip_desktop') end,
                 callback=function() G_reader_settings:saveSetting('roroink_skip_desktop',not enabled('skip_desktop')) end},
                {text="天气城市",callback=function() self:setCity() end},
                {text="自动前光 · 白天关 / 夜间 3 档",
                 enabled=Device.hasFrontlight and Device:hasFrontlight() or false,
                 checked_func=function() return not enabled("frontlight_schedule_disabled") end,
                 callback=function()
                     G_reader_settings:saveSetting("roroink_frontlight_schedule_disabled",
                         not enabled("frontlight_schedule_disabled"))
                     self:applyFrontlightSchedule()
                 end},
                {text="同步状态",callback=function() self:status() end},
            }
        end,
    }
end
return Plugin
