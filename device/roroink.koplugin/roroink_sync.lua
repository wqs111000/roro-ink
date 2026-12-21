local M = {}
local base = "https://wqs111000.github.io/3d-robotics-insights/ink/"

function M.fetch(name)
    assert(name == "index.html" or name:match("^%d+%-%d+%.html$"))
    -- Nothing from an article is passed to a shell. Only literal or numeric paths.
    local pipe = assert(io.popen("curl -q -fsS --connect-timeout 5 --max-time 15 --max-filesize 262144 '" .. base .. name .. "'", "r"))
    local s = pipe:read(262145)
    pipe:close()
    return s
end

local function valid(body)
    assert(type(body) == "string" and #body <= 262144 and body:find("</body></html>",1,true), "incomplete")
    return body
end

local function read(path)
    local f = io.open(path, "rb")
    if not f then return nil end
    local body = f:read("*a")
    f:close()
    return body
end

local function replace(path, body)
    local tmp = path .. ".part"
    local f = assert(io.open(tmp, "wb"))
    local ok = f:write(body)
    local closed = f:close()
    assert(ok and closed and read(tmp) == body, "write")
    assert(os.rename(tmp, path))
end

function M.latest(dir)
    local number = read(dir .. "/latest")
    if number and number:match("^%d%d%d%d?$") then
        local path = dir .. "/Insights-" .. number .. ".html"
        local data = read(path)
        if data and data:find("</body></html>",1,true) then return path, number end
    end
end

local function safe_title(s)
    return (s:gsub("<","&lt;"):gsub(">","&gt;"))
end

function M.sync(dir, fetch, booksFetch)
    local withBooks=not fetch or booksFetch~=nil
    fetch = fetch or M.fetch
    local index = valid(fetch("index.html"))
    local n = assert(index:match('class="tag">第 (%d%d%d%d?) 期</span>'))
    local _, previous = M.latest(dir)
    assert(not previous or tonumber(n) >= tonumber(previous), "older issue")
    local entries = {}
    for path, name in index:gmatch('<a class="item" href="([^"]+)"><small>.-</small><b>(.-)</b></a>') do
        assert(path == n.."-"..(#entries+1)..".html" and #entries < 20)
        entries[#entries+1] = {path=path, title=safe_title(name)}
    end
    assert(#entries > 0)
    local out = {'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>3D &amp; Robotics Insights '..n..'</title></head><body>',
                 '<h1 id="toc">技术观察 · 第 '..n..' 期</h1>'}
    for i, e in ipairs(entries) do
        out[#out+1] = '<p><a href="#a'..i..'">'..e.title..'</a></p>'
    end
    for i, e in ipairs(entries) do
        local html = valid(fetch(e.path))
        assert(html:find('href="'..n..'.html">第 '..n..' 期目录</a>　'..i..' / '..#entries..'</p>',1,true))
        e.id=html:match('href="%.%./observations/([a-z0-9%-]+)/"')
        local title, article = html:match('<h1>(.-)</h1>(.-)<h2>延伸阅读</h2>')
        assert(title and safe_title(title)==e.title and article:find("<h2>技术要点</h2>",1,true))
        out[#out+1] = '<h1 id="a'..i..'">'..e.title..'</h1>'
        -- Keep only paragraph text, headings and locally generated links.
        local pos = 1
        while pos <= #article do
            local a,b,tag,text = article:find("<([ph]2?)>([^<]*)</%1>",pos)
            assert(a==pos and (tag=="p" or tag=="h2"),"unexpected markup")
            out[#out+1] = '<'..tag..'>'..text..'</'..tag..'>'
            pos = b+1
        end
        out[#out+1] = '<p><a href="'..base..e.path..'">联网查看原始资料</a>　<a href="#toc">目录</a></p>'
    end
    out[#out+1] = "<p>依据公开资料整理，未独立复现实验结果。</p></body></html>"
    local doc = table.concat(out,"\n")
    local path = dir .. "/Insights-"..n..".html"
    if read(path) ~= doc then replace(path,doc) end
    if previous ~= n then replace(dir.."/latest",n) end
    if withBooks then
        local ok,count,failed=pcall(function()
            return require("roroink_books").refresh(dir,n,entries,booksFetch)
        end)
        return n,ok and count or 0,ok and failed or 1
    end
    return n
end
return M
