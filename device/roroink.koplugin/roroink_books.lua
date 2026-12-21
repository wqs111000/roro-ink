-- Offline reflow from published Pages exports only. Never execute web markup.
local json=require("dkjson")
local lfs=require("libs/libkoreader-lfs")
local M={}
local root="https://wqs111000.github.io/3d-robotics-insights/"
local function slug(s)
    return type(s)=="string" and #s<=110 and s:match("^[a-z0-9][a-z0-9%-]*$")
end
local function fetch(rel)
    assert(#rel<180 and rel:match("^[a-z0-9%-%./]+$") and not rel:find("..",1,true))
    local pipe=assert(io.popen("curl -q -fsS --connect-timeout 5 --max-time 18 --max-filesize 1048576 '"..
        root..rel.."' 2>/dev/null && printf '\\nINK_COMPLETE'","r"))
    local data=pipe:read(1048600)
    pipe:close()
    return assert(data and data:match("^(.*)\nINK_COMPLETE$"),"network")
end
local function read(path)
    local f=io.open(path,"rb")
    if not f then return end
    local s=f:read(1048577)
    f:close()
    return s
end
local function write(path,body)
    if read(path)==body then return end
    local tmp=path..".part"
    local f=assert(io.open(tmp,"wb"))
    local ok=f:write(body)
    local closed=f:close()
    assert(ok and closed and read(tmp)==body,"incomplete write")
    assert(os.rename(tmp,path))
end
local function esc(s)
    return (tostring(s):gsub("&","&amp;"):gsub("<","&lt;"):gsub(">","&gt;"):gsub('"',"&quot;"))
end
local function clean(s)
    return (s:gsub("&amp;","&"):gsub("&quot;",'"'):gsub("&#39;","'"):gsub("&#x27;","'"):gsub("&lt;","<"):gsub("&gt;",">"))
end
local function inline(s)
    return (esc(s):gsub("%*%*(.-)%*%*","<b>%1</b>"):gsub("!(%b[])%b()","%1")
        :gsub("%[([^%]]+)%]%((https://[^%s%)]+)%)",'<a href="%2">%1</a>')
        :gsub("%[([^%]]+)%]%b()","%1"):gsub("\x60([^\x60]+)\x60","<code>%1</code>"))
end
local function formula(s)
    local sub={alpha="α",beta="β",delta="δ",Delta="Δ",theta="θ",sigma="σ",Sigma="Σ",
        lambda="λ",pi="π",tau="τ",geq="≥",leq="≤",times="×",cdot="·",infty="∞",
        in_="∈",sum="∑",prod="∏",rightarrow="→",approx="≈",lVert="‖",rVert="‖",
        left="",right="",rm="",qquad="  ",quad=" ",mathsf="",mathrm="",text="",mathbf=""}
    sub["in"]=sub.in_
    return (s:gsub("\\frac(%b{})(%b{})","(%1)/(%2)"):gsub("\\([%a]+)",function(k) return sub[k] or k end)
        :gsub("\\[,; ]"," "):gsub("{([^{}]+)}","%1"):gsub("%$",""))
end
local function extras(page)
    local figs,links={},{}
    for block in page:gmatch("<figure.-</figure>") do
        local text=block:match('<svg.-aria%-label="([^"]+)"') or block:match('<img.-alt="([^"]+)"')
        local cap=block:match("<figcaption[^>]*>(.-)</figcaption>")
        if text or cap then
            local title=block:match('class="figure%-title">([^<]+)') or "图示"
            figs[#figs+1]="<h3>"..esc(clean(title)).."</h3><p>"..esc(clean(text or "")):gsub("；","<br/>")..
                "</p><p>"..esc(clean((cap or ""):gsub("<[^>]+>",""))).."</p>"
        end
    end
    for id in page:gmatch('href="%.%./%.%./reports/([a-z0-9%-]+)/"') do
        if slug(id) then links[id]=true end
    end
    return figs,links
end
local function component(kind,body)
    if kind=="flow" then
        return "<p>"..esc(body):gsub("title: ",""):gsub("step: ","→ "):gsub("feedback: ","反馈  "):gsub("note: ","说明  "):gsub("\n","<br/>").."</p>"
    end
    if not kind:match("^insight%-") then return "<pre>"..esc(body).."</pre>" end
    local obj=json.decode(body)
    if type(obj)~="table" then return "<p>互动图见原文</p>" end
    local lines={esc(obj.title or "图示")}
    for _,layer in ipairs(obj.layers or {}) do
        lines[#lines+1]=esc(layer.label.." · "..table.concat(layer.items,"、"))
    end
    for _,series in ipairs(obj.series or {}) do
        local row={}
        for i,v in ipairs(series.values or series.data or {}) do
            row[#row+1]=(obj.labels[i] or tostring(i)).." "..v
        end
        lines[#lines+1]=esc((series.name or series.label or "").." "..table.concat(row,"，").." "..(obj.unit or ""))
    end
    if obj.note then lines[#lines+1]=esc(obj.note) end
    if obj.caption then lines[#lines+1]=esc(obj.caption) end
    if obj.kind and not obj.series then lines[#lines+1]="完整图示与交互见原文" end
    return "<p>"..table.concat(lines,"<br/>").."</p>"
end
function M.render(md,url,page,reports,pdf)
    assert(type(md)=="string" and #md>800 and #md<=524288 and md:match("^# ") and not md:find("%z"))
    local title=assert(md:match("^# ([^\r\n]+)"))
    local figs,links=extras(page or "")
    local out,toc={},{}
    local function add(t) out[#out+1]=t end
    local function fig(i) if figs[i] then add(figs[i]) figs[i]=false end end
    local code,kind,mathblock
    for line in (md.."\n"):gmatch("([^\n]*)\n") do
        line=line:gsub("\r$","")
        if code then
            if line:match("^\x60\x60\x60%s*$") then add(component(kind,table.concat(code,"\n"))) code=nil
            else code[#code+1]=line end
        elseif line:match("^\x60\x60\x60") then kind=line:sub(4) code={}
        elseif line=="$$" then mathblock=not mathblock
        elseif mathblock then add("<p><i>"..esc(formula(line)).."</i></p>")
        elseif line:match("^## ") then
            local name=line:sub(4):gsub("%s*{#.-}%s*$","")
            local id="section"..(#toc+1)
            toc[#toc+1]='<p><a href="#'..id..'">'..inline(name)..'</a></p>'
            add('<h2 id="'..id..'">'..inline(name)..'</h2>')
            if line:find("{#mechanism}",1,true) then fig(1) end
            if line:find("{#results}",1,true) then fig(2) end
        elseif line:match("^###") then add("<h3>"..inline(line:gsub("^#+%s*","")).."</h3>")
        elseif line:match("^|") then
            if not line:match("^|%s*:?%-%-") then
                local cells={}
                for cell in line:gmatch("|%s*([^|]+)") do cells[#cells+1]=inline(cell) end
                add("<p>"..table.concat(cells," · ").."</p>")
            end
        elseif line:match("%S") and not line:match("^# ") then
            add("<p>"..inline((line:gsub("%$(.-)%$",formula):gsub("^%- ","• "))).."</p>")
        end
    end
    assert(not code and not mathblock and #toc>=3,"incomplete chapters")
    for i=1,#figs do fig(i) end
    local first=true
    for _,r in ipairs(reports or {}) do
        if links[r.slug] then
            if first then add("<h2>关联深度报告</h2>") first=false end
            add('<p><a href="Report-'..r.slug..'.html">'..esc(r.title)..'</a></p>')
        end
    end
    add('<p><a href="'..esc(url)..'">联网查看原文与配图</a></p>')
    if pdf then add('<p><a href="'..esc(url)..'report.pdf">联网下载原版 PDF</a></p>') end
    return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>'..esc(title)..
        '</title></head><body><h1>'..esc(title)..'</h1>'..table.concat(toc,"\n")..table.concat(out,"\n")..'</body></html>'
end


local function index(raw)
    local data=json.decode(raw or "")
    assert(data and data.schema_version==1 and type(data.reports)=="table")
    local rows,seen={},{}
    for _,r in ipairs(data.reports) do
        if r.publish_approved==true then
            assert(slug(r.slug) and type(r.title)=="string" and not seen[r.slug] and #rows<250)
            seen[r.slug]=true
            rows[#rows+1]={slug=r.slug,title=r.title,number=r.series_number and string.format("%03d",tonumber(r.series_number)) or "早期",rank=tonumber(r.series_number) or -#rows,
                revision=tostring(r.version).."/"..tostring(r.updated_at)}
        end
    end
    assert(#rows>0)
    table.sort(rows,function(a,b) return a.rank>b.rank end)
    return rows
end
function M.reports(dir)
    local ok,rows=pcall(index,read(dir.."/reports.json"))
    if not ok then return {} end
    for _,r in ipairs(rows) do
        r.path=dir.."/Report-"..r.slug..".html"
        r.ready=lfs.attributes(r.path,"mode")=="file"
    end
    return rows
end
function M.note(dir,n,i)
    return dir.."/Note-"..n.."-"..i..".html"
end
function M.refresh(dir,n,entries,get)
    get=get or fetch
    local good,failed=0,0
    local reports=M.reports(dir)
    local function attempt(fn)
        local ok,err=pcall(fn)
        if not ok then failed=failed+1 if M.onError then M.onError(err) end end
    end
    attempt(function()
        local raw=get("reports/index.json")
        local updated=index(raw)
        write(dir.."/reports.json",raw)
        reports=updated
    end)
    local function article(number,i,id,title)
        assert(slug(id))
        local path="observations/"..id.."/"
        local md=get(path.."article.md")
        assert(md:find("## 原始资料",1,true) and md:match("^# ([^\r\n]+)")==clean(title))
        local ok,page=pcall(get,path.."index.html")
        local doc=M.render(md,root..path,ok and page or "",reports)
        local dest=M.note(dir,number,i)
        if not ok and read(dest) then error("keep original figures") end
        write(dest,doc)
        good=good+1
    end
    for i,e in ipairs(entries) do attempt(function() article(n,i,e.id,e.title) end) end
    local start=os.time()
    for _,r in ipairs(reports) do
        local dest=dir.."/Report-"..r.slug..".html"
        local version=dir.."/Report-"..r.slug..".rev"
        if read(version)~=r.revision or not lfs.attributes(dest,"size") then
            if os.time()-start>90 then failed=failed+1 break end
            attempt(function()
                local rel="reports/"..r.slug.."/"
                local md=get(rel.."report.md")
                assert(md:find("{#references}",1,true) and md:match("^# ([^\r\n]+)")==r.title)
                write(dest,M.render(md,root..rel,nil,nil,true))
                write(version,r.revision)
            end)
        end
    end
    return good,failed
end
return M
