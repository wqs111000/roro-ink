"""Exercise the offline library against seed HTML under the bundled LuaJIT test runtime."""

import re
import os
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "private/installer/seed/RoroInk"
FRONTEND = ROOT / "private/installer/PW3-2026.07.1/koreader/frontend"
MODULE = ROOT / "device/roroink.koplugin/roroink_library.lua"
sys.path.insert(0, str(ROOT / ".trial/luatest"))

from lupa.luajit21 import LuaRuntime


class IssueReference(HTMLParser):
    def __init__(self):
        super().__init__()
        self.articles = []
        self.current_tag = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "h1" and re.fullmatch(r"a[0-9]+", dict(attrs).get("id", "")):
            self.articles.append({"title": "", "paragraphs": []})
            self.current_tag = tag
        elif tag in {"p", "h2"} and self.articles:
            self.current_tag = tag

    def handle_data(self, data):
        if self.current_tag:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag != self.current_tag:
            return
        text = "".join(self.text).strip()
        if tag == "h1":
            self.articles[-1]["title"] = text
        elif text != "联网查看原始资料　目录":
            self.articles[-1]["paragraphs"].append(text)
        self.current_tag = None
        self.text.clear()


def list_names(directory):
    return iter([entry.name for entry in Path(directory).iterdir()])


def mode(path):
    return "file" if Path(path).is_file() else None


def lua_library():
    lua = LuaRuntime(unpack_returned_tuples=True)
    configure = lua.eval("""
        function(names, mode)
            package.loaded["libs/libkoreader-lfs"] = {
                dir = function(path) return python.iter(names(path)) end,
                attributes = function(path, key)
                    assert(key == "mode")
                    return mode(path)
                end,
            }
            package.loaded["ffi/utf8proc"] = {}
            package.loaded["ffi/util"] = {}
            package.loaded["ffi/sha2"] = {}
            package.loaded["gettext"] = {}
        end
    """)
    configure(list_names, mode)
    lua.globals().package.loaded["util"] = lua.execute((FRONTEND / "util.lua").read_text(encoding="utf-8"))
    return lua.execute(MODULE.read_text(encoding="utf-8")), lua.eval("jit.version")


def check_seed(library, seed):
    expected_paths = sorted(seed.glob("Insights-*.html"), reverse=True)
    assert len(expected_paths) == 10
    rows = list(library.issues(seed.as_posix()).values())
    assert [row.number for row in rows] == [f"{i:03}" for i in range(10, 0, -1)]
    total = 0
    for row, path in zip(rows, expected_paths):
        reference = IssueReference()
        reference.feed(path.read_text(encoding="utf-8"))
        items = list(library.articles(row.path).values())
        assert Path(row.path) == path
        assert row.count == len(items) == len(reference.articles)
        assert row.title == reference.articles[0]["title"]
        for result, article in zip(items, reference.articles):
            assert result.title == article["title"]
            assert result.body.split("\n\n") == article["paragraphs"], result.title
            assert "技术要点" in result.body and "验证建议" in result.body, result.title
        total += len(items)
    assert rows[0].count == 3
    return len(rows), total


def check_edges(library):
    with TemporaryDirectory(dir=ROOT) as directory:
        root = Path(directory)
        assert len(library.issues((root / "missing").as_posix())) == 0
        assert len(library.articles((root / "missing.html").as_posix())) == 0
        example = """<!doctype html><html><head><title>Ignored</title></head><body>
<h1 id=toc>三维 &amp; 机器人</h1>
<!-- <h1 id="a00">忽略注释中的标题</h1> -->
<H1 class='article' id='a01'>中&#25991; &#x6E2C;&#X8A66; &#x1F680;</H1>
<p>首段 <em>&lt;字样&gt;</em> &amp; &#39;引号&#x27; &quot;示例&quot;&nbsp;末尾。</p>
<h2>技术要点</h2><p>行一<br />行二&ndash;行三。</p>
<p>示例中的 <a href="#toc">普通链接</a> 仍可读。</p>
<p><a href="somewhere">联网查看原始资料</a>　<a href="#toc">目录</a></p>
<h1 id="a02">后篇 &amp;amp;</h1><p>第二篇只含自己的内容。&#xD800; &#0; &future;</p>
</body></html>"""
        path = root / "Insights-1000.html"
        path.write_text(example, encoding="utf-8")
        (root / "Insights-011.html").write_text("<body><h1 id='a1'>截断", encoding="utf-8")
        (root / "Insights-999.html.part").write_text(example, encoding="utf-8")
        (root / "Insights-012.html").mkdir()
        rows = list(library.issues(root.as_posix()).values())
        assert [(row.number, row.title, row.count) for row in rows] == [("1000", "三维 & 机器人", 2)]
        first, second = list(library.articles(path.as_posix()).values())
        assert first.title == "中文 測試 🚀"
        assert first.body == (
            "首段 <字样> & '引号' \"示例\" 末尾。\n\n技术要点\n\n行一\n行二–行三。"
            "\n\n示例中的 普通链接 仍可读。"
        )
        assert second.title == "后篇 &amp;"
        assert second.body == "第二篇只含自己的内容。� � &future;"


if __name__ == "__main__":
    library, version = lua_library()
    from sample_issues import build_sample
    with TemporaryDirectory(dir=ROOT) as tmp:
        folder = Path(tmp)
        build_sample(folder)
        runtime = LuaRuntime(unpack_returned_tuples=True)
        if os.name == "nt":
            runtime.globals().os.rename = lambda a, b: os.replace(a,b) is None
        sync = runtime.execute(
            MODULE.with_name("roroink_sync.lua").read_text(encoding="utf8"))
        for i in range(1, 11):
            def fetch(filename):
                name = f"{i:03}.html" if filename == "index.html" else filename
                return (folder / name).read_text(encoding="utf8")
            sync.sync(folder.as_posix(), fetch)
        issues, articles = check_seed(library, folder)
        assert articles == 40
    if "--local-seed" in sys.argv:
        issues, articles = check_seed(library, SEED)
    check_edges(library)
    print(f"{version}: {issues} seed issues and {articles} articles verified, including UTF-8 and paragraph boundaries")
