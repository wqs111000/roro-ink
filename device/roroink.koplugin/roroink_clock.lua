-- Keep the foreground clock active without changing system power settings.
local Device=require("device")
local UI=require("ui/uimanager")
local share=require("pluginshare")
local Clock={}

function Clock.mode(desk)
    if G_reader_settings:isTrue("roroink_clock_eco") then return "省电" end
    local power=Device:getPowerDevice()
    if not power or (tonumber(power:getCapacity()) or 0)<20 then return "低电省电" end
    return "桌钟"
end

function Clock.pulse(desk)
    if desk.closed or desk.paused or desk.mode~="home" or Device.screen_saver_mode
        or UI:getTopmostVisibleWidget()~=desk or Clock.mode(desk)~="桌钟" then return end
    local suspend=desk.owner.ui.autosuspend
    if suspend and suspend.onInputEvent then
        -- Notify just the idle timer. No global input event and no synthetic taps.
        suspend:onInputEvent()
        -- With AutoSuspend active, its own Kindle task services the native timer.
        if suspend.kindle_task and (suspend.auto_suspend_timeout_seconds or 0)>0 then return end
    end
    local power=Device:getPowerDevice()
    if share.keepalive or (power:isCharging() and not power:isCharged()) then return end
    local now=os.time()
    if not desk.lastReset or now<desk.lastReset or now-desk.lastReset>=240 then
        power:resetT1Timeout()
        desk.lastReset=now
    end
end

function Clock.update(desk)
    local ok,err=pcall(Clock.pulse,desk)
    if not ok then require("logger").warn("Roro Ink clock",err) end
end
return Clock
