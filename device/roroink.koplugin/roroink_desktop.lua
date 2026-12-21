local Input=require("ui/widget/container/inputcontainer")
local Geom=require("ui/geometry")
local Range=require("ui/gesturerange")
local UI=require("ui/uimanager")
local library=require("roroink_library")
local weather=require("roroink_weather")
local draw=require("roroink_draw")
local Clock=require("roroink_clock")
local books=require("roroink_books")
local lfs=require("libs/libkoreader-lfs")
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
            UI:setDirty(self,"ui",Geom:new{x=0,y=0,w=1072,h=310})
        end
    end
    self:home()
end

function Desk:paintTo(bb,x,y)
    bb:blitFrom(self.canvas,x,y,0,0,1072,1448)
end

function Desk:home()
    self.mode="home"
    self.recent=self.owner:lastReading()
    self.reports=books.reports(self.dir)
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

-- Only list local file names on demand. Leave Kindle store books to the stock library.
local formats={epub=true,pdf=true,mobi=true,txt=true,cbz=true,djvu=true}
function Desk:openBooks(page)
    local rows={}
    local function scan(dir,depth)
        local ok,iter,state=pcall(lfs.dir,dir)
        if not ok then return end
        for name in iter,state do
            if name:sub(1,1)~="." then
                local path=dir.."/"..name
                local ext=name:lower():match("%.([a-z0-9]+)$")
                local attr=lfs.attributes(path,"mode")
                if attr=="file" and formats[ext] then
                    rows[#rows+1]={title=name:sub(1,-#ext-2),number=ext:upper(),path=path}
                elseif depth>0 and attr=="directory" and ext~="sdr" then
                    scan(path,depth-1)
                end
            end
        end
    end
    scan(self.bookDir or "/mnt/us/documents",3)
    scan(self.dir.."/Books",3)
    table.sort(rows,function(a,b) return a.path:lower()<b.path:lower() end)
    self.files=rows
    self.mode="books"
    self.page=math.max(1,math.min(page or 1,math.ceil(#rows/8)))
    self:update()
end

function Desk:turn(delta)
    if self.mode=="home" then return end
    local count=self.mode=="books" and #self.files or self.mode=="reports" and #self.reports or self.mode=="shelf" and #self.issues or #self.articles
    local p=self.page+delta
    if p>=1 and p<=math.ceil(count/8) then self.page=p self:update() end
end

function Desk:onInkSwipe(_,g)
    if g.direction=="west" then self:turn(1)
    elseif g.direction=="east" then self:turn(-1) end
    return true
end

function Desk:restore(pos)
    self.reports=books.reports(self.dir)
    if pos.mode=="books" then return self:openBooks(pos.page) end
    if pos.mode=="reports" and #self.reports>0 then
        self.mode="reports"
        self.page=math.min(pos.page,math.ceil(#self.reports/8))
    elseif pos.mode=="contents" then
        for _,issue in ipairs(self.issues) do
            if issue.number==pos.number then
                self.issue=issue
                self.articles=library.articles(issue.path)
                self.mode="contents"
                self.page=math.min(pos.page,math.ceil(#self.articles/8))
                self.parentPage=pos.parentPage
                break
            end
        end
    end
    self:update()
end

function Desk:report(index)
    local row=self.reports[index]
    if row then self.owner:openBook(row.path,self,row.title) end
end

function Desk:read(index)
    local item=self.articles[index]
    if item then
        local path=books.note(self.dir,self.issue.number,index)
        if lfs.attributes(path,"mode")=="file" then return self.owner:openBook(path,self,item.title) end
        UI:show(require("ui/widget/textviewer"):new{
            title="摘要 · 全文待同步  /  "..self.issue.number.."  ·  "..index,
            text=item.title.."\n\n"..item.body,lang="zh-CN",width=1072,height=1448,
        })
    end
end

function Desk:onInkTap(_,g)
    local x,y=g.pos.x,g.pos.y
    if self.mode=="home" then
        if y<115 then self.owner:status()
        elseif y<310 and x<535 then
            G_reader_settings:saveSetting("roroink_clock_eco",not G_reader_settings:isTrue("roroink_clock_eco"))
            Clock.update(self)
            self:update()
        elseif y<310 then self.owner:setCity()
        elseif y<420 then
            local recent=self.recent
            if x<536 and recent then self.owner:openBook(recent.path,self,recent.title)
            else self:openBooks() end
        elseif y<532 and self.issue then
            self.mode="contents" self.page=1 self.parentPage=nil self:update()
        elseif y>=532 and y<1036 then self:read(1+math.floor((y-532)/126))
        elseif y>=1036 and y<1126 then
            self.reports=books.reports(self.dir)
            self.mode="reports" self.page=1 self:update()
        elseif y>=1126 and y<1323 then
            self:report(1+math.floor((y-1126)/98))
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
        if self.mode=="books" then
            if self.files[i] then self.owner:openBook(self.files[i].path,self,self.files[i].title) end
        elseif self.mode=="contents" then self:read(i)
        elseif self.mode=="reports" then self:report(i)
        elseif self.issues[i] then
            self.issue=self.issues[i]
            self.articles=library.articles(self.issue.path)
            self.parentPage=self.page self.page=1 self.mode="contents" self:update()
        end
    end
    return true
end
return Desk
