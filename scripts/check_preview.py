from check_full import ROOT,lua,out
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
img=Image.new("L",(1072,1448),255)
d=ImageDraw.Draw(img)
@lru_cache(None)
def font(name,size):
    return ImageFont.truetype(str(ROOT/'private/installer/PW3-2026.07.1/koreader'/name),size)
g=lua.globals()
g.files=lambda path:lua.table_from([p.name for p in Path(path).iterdir()])
g.attr=lambda path,k:"directory" if Path(path).is_dir() else "file" if Path(path).is_file() else None
g.rect=lambda x,y,w,h,col:d.rectangle((x,y,x+w-1,y+h-1),fill=col)
g.width=lambda f,s,c:round(font(f,s).getlength(chr(c)))
g.draw=lambda f,s,c,x,y,color:d.text((x,y),chr(c),font=font(f,s),fill=color,anchor="ls")
g.save=lambda name:img.save(ROOT/'outputs'/Path(name).name.replace('.png','-051-preview.png'))
lua.execute("""
local p=package.loaded
p.util={}; local l=p['libs/libkoreader-lfs']
l.dir=function(path) local t=files(path); local i=0; return function() i=i+1 return t[i] end end
l.attributes=attr
local base={new=function(self,o) o.ges_events={} setmetatable(o,{__index=self}) if o.init then o:init() end return o end,
    extend=function(self,o) return setmetatable(o,{__index=self}) end,
    onGesture=function(self,g) return self:onInkTap(nil,g) end}
p['ui/widget/container/inputcontainer']=base
p['ui/geometry']=base
p['ui/gesturerange']=base
p.roroink_weather={defaultCity=function() return "示例城市" end,fetch=function() end,label=function() return "天气 中雪 1°C" end}
p['ffi/blitbuffer']={Color8=function(c) return c end,new=function() return {
    fill=function(_,col) rect(0,0,1072,1448,col) end,free=function() end,
    paintRect=function(_,...) rect(...) end,
    colorblitFrom=function(_,bb,x,y,a,b,w,h,col) draw(bb.f,bb.s,bb.c,x,y,col) end,
    writePNG=function(_,name) save(name) end} end}
p['ffi/freetype']={newFaceSize=function(f,s) return {renderGlyph=function(_,c)
    return {l=0,t=0,ax=width(f,s,c),bb={f=f,s=s,c=c,getWidth=function() return 1 end,getHeight=function() return 1 end}} end} end}
""")
with TemporaryDirectory(dir=ROOT) as work:
    stage=Path(work)/'stage'
    shutil.copytree(out,stage)
    (stage/'Books').mkdir()
    g.stage=stage.as_posix()
    script=(ROOT/'scripts/check_desktop.lua').read_text(encoding='utf8')
    lua.execute('local ui='+script.split('local ui=',1)[1].split('-- Isolate')[0].replace('assert(os.execute(', '-- assert(os.execute('))
