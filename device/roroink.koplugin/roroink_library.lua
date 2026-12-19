local lfs = require("libs/libkoreader-lfs")
local util = require("util")

local library = {}

local entities = {
    amp = "&", lt = "<", gt = ">", quot = '"', apos = "'", nbsp = " ",
    ndash = "–", mdash = "—", lsquo = "‘", rsquo = "’", ldquo = "“", rdquo = "”",
    hellip = "…", middot = "·", deg = "°", times = "×", plusmn = "±",
}

local blocks = {
    p = true, div = true, li = true, blockquote = true,
    h1 = true, h2 = true, h3 = true, h4 = true, h5 = true, h6 = true,
}

local function decode(text)
    return (text:gsub("&([#%w]+);", function(entity)
        local decimal = entity:match("^#(%d+)$")
        local hex = entity:match("^#[xX](%x+)$")
        if decimal or hex then
            local codepoint = decimal and tonumber(decimal) or tonumber(hex, 16)
            if codepoint and codepoint > 0 and codepoint <= 0x10FFFF then
                return util.unicodeCodepointToUtf8(codepoint)
            end
            return "�"
        end
        return entities[entity]
    end))
end

local function plain_text(html)
    local text = html:gsub("%s+", " "):gsub("<[^>]*>", function(tag)
        local name = tag:lower():match("^</?([a-z][a-z%d]*)")
        if name == "br" then return "\n" end
        if blocks[name] then return "\n\n" end
        return ""
    end)
    text = decode(text):gsub("[ \t]+", " ")
    text = text:gsub(" *\n *", "\n"):gsub("\n\n\n+", "\n\n")
    return (text:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function article_text(html)
    html = html:gsub("<[pP]%f[%s>][^>]*>(.-)</[pP]%s*>", function(paragraph)
        local text = plain_text(paragraph):gsub("　", " ")
        if text == "联网查看原始资料 目录" then return "" end
        return nil
    end)
    return plain_text(html)
end

local function heading_id(attrs)
    local _, quoted = attrs:match("%s+[iI][dD]%s*=%s*(['\"])(.-)%1")
    return quoted or attrs:match("%s+[iI][dD]%s*=%s*([^%s'\"]+)")
end

local function load_issue(path)
    local file = io.open(path, "rb")
    if not file then return nil end
    local html = file:read("*a")
    file:close()
    if not html then return nil end

    -- Documents come from roroink_sync and use h1 anchors with simple HTML blocks.
    html = html:gsub("<!%-%-.-%-%->", "")
    local body = html:match("<[bB][oO][dD][yY]%f[%s>][^>]*>(.*)</[bB][oO][dD][yY]%s*>")
    if not body then return nil end
    local headings, cover = {}, nil
    local offset = 1
    while true do
        local first, last, attrs, fragment = body:find("<[hH]1%f[%s>]([^>]*)>(.-)</[hH]1%s*>", offset)
        if not first then break end
        local id = heading_id(attrs)
        local title = plain_text(fragment)
        if id == "toc" then
            cover = title
        elseif id and id:match("^a%d+$") and title ~= "" then
            headings[#headings + 1] = {title = title, first = first, last = last}
        end
        offset = last + 1
    end
    if #headings == 0 then return nil end
    return body, headings, cover
end

function library.articles(path)
    local result = {}
    local body, headings = load_issue(path)
    if not body then return result end
    for index, heading in ipairs(headings) do
        local following = headings[index + 1]
        local last = following and following.first - 1 or #body
        result[#result + 1] = {
            title = heading.title,
            body = article_text(body:sub(heading.last + 1, last)),
        }
    end
    return result
end

function library.issues(dir)
    local result = {}
    local ok, next_entry, state = pcall(lfs.dir, dir)
    if not ok then return result end
    for name in next_entry, state do
        local number = name:match("^Insights%-(%d%d%d%d?)%.html$")
        local path = dir .. "/" .. name
        if number and lfs.attributes(path, "mode") == "file" then
            local _, headings, cover = load_issue(path)
            if headings then
                -- Existing covers contain just the series label and the issue number.
                local generic = "技术观察 · 第 " .. number .. " 期"
                local title = cover and cover ~= "" and cover ~= generic and cover or headings[1].title
                result[#result + 1] = {number = number, title = title, count = #headings, path = path}
            end
        end
    end
    table.sort(result, function(a, b)
        local first, second = tonumber(a.number), tonumber(b.number)
        if first == second then return a.number > b.number end
        return first > second
    end)
    return result
end

return library
