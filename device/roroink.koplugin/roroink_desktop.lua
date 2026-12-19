local Input=require("ui/widget/container/inputcontainer")
local Geom=require("ui/geometry")
local Range=require("ui/gesturerange")
local UI=require("ui/uimanager")
local library=require("roroink_library")
local weather=require("roroink_weather")
local draw=require("roroink_draw")
local Clock=require("roroink_clock")
local Desk=Input:extend{covers_fullscreen=true,stop_events_propagation=true}

function Desk:init()
    self.dimen=Geom:new{x=0,y=0,w=1072,h=1448}
    self.ges_events.InkTap={Range:new{ges="tap",range=self.dimen}}
    self.ges_events.InkSwipe={Range:new{ges="swipe",range=self.dimen}}
    self.tick=function()
        if self.paused or self.closed then return end
        UI:scheduleIn(60-os.date("*t").sec,self.tick)
        if self.mode=="home" then
            Clock.update(self)
            self.clockMode=Clock.mode(self)
            draw(self,true)
            UI:setDirty(self,"ui",Geom:new{x=0,y=0,w=1072,h=355})
        end
    end
    self:home()
end

function Desk:paintTo(bb,x,y)
    bb:blitFrom(self.canvas,x,y,0,0,1072,1448)
end

function Desk:home()
    self.mode="home"
    self.issues=library.issues(self.dir)
    self.issue=self.issues[1]
    self.articles=self.issue and library.articles(self.issue.path) or {}
    self:update()
end

function Desk:update()
    if self.paused or self.closed then return end
    local city=self.owner:city()
    self.weather=(city~="" and (city.."  ·  ") or "")..weather.label(self.dir,city)
    self.clockMode=Clock.mode(self)
    draw(self)
    if self.visible then UI:setDirty(self,"full") end
end

function Desk:onShow()
    self.visible=true
    Clock.update(self)
    UI:unschedule(self.tick)
    UI:scheduleIn(60-os.date("*t").sec,self.tick)
end

function Desk:onSuspend()
    self.paused=true
    UI:unschedule(self.tick)
end

function Desk:onResume()
    self.paused=false
    self.lastReset=nil
    if self.mode=="home" then self:home() else self:update() end
    self:onShow()
end

function Desk:onCloseWidget()
    self.closed=true
    UI:unschedule(self.tick)
    if G_reader_settings and G_reader_settings:isTrue("roroink_restore_message") then
        G_reader_settings:saveSetting("screensaver_show_message",true)
        G_reader_settings:saveSetting("roroink_restore_message",false)
    end
    self.owner.desk=nil
    if self.canvas then self.canvas:free() self.canvas=nil end
end

function Desk:turn(delta)
    if self.mode=="home" then return end
    local count=self.mode=="shelf" and #self.issues or #self.articles
    local p=self.page+delta
    if p>=1 and p<=math.ceil(count/8) then self.page=p self:update() end
end

function Desk:onInkSwipe(_,g)
    if g.direction=="west" then self:turn(1)
    elseif g.direction=="east" then self:turn(-1) end
    return true
end

function Desk:read(index)
    local item=self.articles[index]
    if item then
        UI:show(require("ui/widget/textviewer"):new{
            title="技术观察  /  "..self.issue.number.."  ·  "..index,
            text=item.title.."\n\n"..item.body,lang="zh-CN",width=1072,height=1448,
        })
    end
end

function Desk:onInkTap(_,g)
    local x,y=g.pos.x,g.pos.y
    if self.mode=="home" then
        if y<115 then self.owner:status()
        elseif y<350 then
            G_reader_settings:saveSetting("roroink_clock_eco",not G_reader_settings:isTrue("roroink_clock_eco"))
            Clock.update(self)
            self:update()
        elseif y>=350 and y<410 then self.owner:setCity()
        elseif y<505 then return true
        elseif y<615 and self.issue then
            self.mode="contents" self.page=1 self.parentPage=nil self:update()
        elseif y>=615 and y<1065 then self:read(1+math.floor((y-615)/150))
        elseif y>=1065 and y<1143 and self.issues[2] then
            self.mode="shelf" self.page=1 self:update()
        elseif y>=1143 and y<1323 then
            local prior=self.issues[2+math.floor((y-1143)/90)]
            if prior then
                self.issue=prior
                self.articles=library.articles(prior.path)
                self.mode="contents" self.page=1 self.parentPage=nil self:update()
            end
        elseif y>=1323 then
            if x<355 then self.mode="shelf" self.page=1 self:update()
            elseif x<720 then self.owner:manual()
            else UI:close(self,"full") end
        end
    elseif y<150 then
        if self.mode=="contents" and self.parentPage then
            self.mode="shelf" self.page=self.parentPage self:update()
        else self:home() end
    elseif y>=1310 then
        self:turn(x<536 and -1 or 1)
    else
        local i=1+math.floor((y-150)/145)+(self.page-1)*8
        if self.mode=="contents" then self:read(i)
        elseif self.issues[i] then
            self.issue=self.issues[i]
            self.articles=library.articles(self.issue.path)
            self.parentPage=self.page self.page=1 self.mode="contents" self:update()
        end
    end
    return true
end
return Desk
