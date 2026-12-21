"""Build and verify offline books from a local mirror of the public Pages exports."""
import os, re, sys, json, html
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".trial/luatest"))
from lupa.luajit21 import LuaRuntime
lua = LuaRuntime(unpack_returned_tuples=True)
src = ROOT/"device/roroink.koplugin"
lua.globals().package.path = f"{src.as_posix()}/?.lua;{ROOT.as_posix()}/private/installer/PW3-2026.07.1/koreader/common/?.lua;" + lua.globals().package.path
lua.globals().os.rename = lambda a,b: os.replace(a,b) is None
lua.globals().package.loaded["libs/libkoreader-lfs"] = lua.table(attributes=lambda p,k: ("file" if k=="mode" else Path(p).stat().st_size) if Path(p).is_file() else None)
sync = lua.eval('require("roroink_sync")')
books=lua.eval('require("roroink_books")')
feed = ROOT/".trial/feed"
out = ROOT/".trial/books040"
out.mkdir(exist_ok=True)
def get(path):
    return (feed/path).read_text(encoding="utf8")
def check():
    with TemporaryDirectory(dir=ROOT) as tmp:
        for n in sorted({p.name.split('-')[0] for p in (feed/"ink").glob("*-*.html")}):
            pages=sorted((feed/"ink").glob(n+"-*.html"),key=lambda p:int(p.stem.split("-")[1]))
            def fetch(path):
                if path!="index.html":
                    return get("ink/"+path)
                return f'<span class="tag">第 {n} 期</span>'+''.join(
                    f'<a class="item" href="{p.name}"><small>0</small><b>'+re.search(r'<h1>(.*?)</h1>',p.read_text(encoding='utf8'))[1]+'</b></a>' for p in pages)+'</body></html>'
            result=sync.sync(tmp,fetch,get)
            assert result==(n,len(pages),0),result
            for i,p in enumerate(pages,1):
                doc=(Path(tmp)/f"Note-{n}-{i}.html").read_text(encoding="utf8")
                assert doc.count("<h2 ")>=9 and "原始资料" in doc and "<script" not in doc
        reports=sorted(Path(tmp).glob("Report-*.html"))
        assert len(reports)==len([r for r in json.loads(get("reports/index.json"))["reports"] if r["publish_approved"]])
        for f in reports:
            s=f.read_text(encoding="utf8")
            assert "report.pdf" in s and "insight-spatial" not in s and "<script" not in s
        for f in Path(tmp).iterdir():
            (out/f.name).write_bytes(f.read_bytes())
        before={f.name:f.read_bytes() for f in Path(tmp).glob("*.html")}
        assert sync.sync(tmp,fetch,lambda path:"broken")== (n,0,len(pages)+1)
        assert all((Path(tmp)/name).read_bytes()==body for name,body in before.items())
        assert len(books.reports(tmp))==len(reports)
        print(len(list(Path(tmp).glob("Note*.html"))),"observations",len(reports),"reports")
if __name__=="__main__": check()
