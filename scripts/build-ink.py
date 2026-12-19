"""Build the no-script reader from the same approved content as the public site."""
import json
from ink_books import edition
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STYLE = """
body{margin:0 auto;padding:3% 5%;max-width:34em;color:#000;background:white;
font:22px/1.55 sans-serif;word-wrap:break-word}
a{color:black;text-decoration:underline}
header{font-size:.85em;font-weight:bold;padding-bottom:.5em;border-bottom:4px solid}
nav{margin:.6em 0;font-size:.92em}
nav a{display:inline-block;padding:.3em .75em .3em 0}
h1{font-size:1.38em;line-height:1.35;margin:.5em 0}
h2{font-size:1.08em;margin:1em 0 .2em;border-top:2px solid;padding-top:.5em}
p{margin:.4em 0 .8em}
.item{display:block;padding:.7em 0;border-top:1px solid;text-decoration:none}
.item b{display:block;text-decoration:underline}
small{font-size:.82em}
.tag{display:inline-block;background:#000;color:white;padding:.08em .45em}
footer{border-top:3px solid;font-size:.8em;padding:.7em 0;margin-top:1em}
@media(max-width:420px){body{font-size:19px}}
@media(min-width:900px){body{font-size:32px}}
"""


def link(url, text):
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def page(title, body):
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · 3D &amp; Robotics Insights</title><style>{STYLE}</style></head>
<body><header>3D &amp; ROBOTICS　/　技术观察</header>
<nav><a href="index.html">最新一期</a><a href="archive.html">全部期刊</a><a href="../reports/">深度报告</a></nav>
{body}
<footer>轻量阅读版　·　{link('../', '完整网站')}<br>依据公开资料整理，未独立复现实验结果。</footer>
</body></html>"""


def build(data, dest):
    approved = {a["id"] for a in data["items"] if a.get("publish_approved") is True}
    issues = []
    pages = {}
    for issue in sorted(data["issues"], key=lambda i: i["date"], reverse=True):
        n = issue["number"]
        articles = issue.get("snapshots", [])
        if not articles or not all(a.get("publish_approved") is True and a["id"] in approved for a in articles):
            continue
        if not re.fullmatch(r"[0-9]+", n):
            raise ValueError("Invalid issue number")
        issues.append(issue)
        toc = f'<p><span class="tag">第 {n} 期</span>　{escape(issue["date"])}</p>'
        toc += f'<h1>{escape(issue["focus_title"])}</h1><p>{escape(issue["focus_summary"])}</p>'
        toc += f'<p>{link("Insights-"+n+".mobi", "下载本期到 Kindle · MOBI")}</p>'
        for k, a in enumerate(articles, 1):
            if not re.fullmatch(r"[a-z0-9-]+", a["id"]):
                raise ValueError("Invalid observation id")
            title = escape(a["title"])
            filename = f"{n}-{k}.html"
            toc += f'<a class="item" href="{filename}"><small>{k:02}　{escape(a["name"])}</small><b>{title}</b></a>'
            body = f'<p>{link(n+".html", "第 "+n+" 期目录")}　{k} / {len(articles)}</p>'
            body += f'<h1>{title}</h1><p>{escape(a["summary"])}</p><h2>技术要点</h2>'
            for fact in a["facts"]:
                body += f'<p>{escape(fact["text"])}</p>'
            for key, label in [("judgment","判断"),("limitations","局限"),("experiment","验证建议"),("watch","后续关注")]:
                if a.get(key):
                    body += f'<h2>{label}</h2><p>{escape(a[key])}</p>'
            body += '<h2>延伸阅读</h2>' + link('../observations/'+a["id"]+'/', '站内完整笔记')
            for source in a["sources"]:
                url = source["url"]
                if urlsplit(url).scheme == "https":
                    body += '<p>' + link(url, source.get("label") or source["title"]) + '</p>'
            body += '<nav>'
            if k > 1:
                body += link(f"{n}-{k-1}.html", "上一篇")
            body += link(n+".html", "本期目录")
            if k < len(articles):
                body += link(f"{n}-{k+1}.html", "下一篇")
            pages[filename] = page(a["name"], body+"</nav>")
        pages[n+".html"] = page(issue["title"], toc)
    if not issues:
        raise ValueError("No approved issues")
    pages["index.html"] = pages[issues[0]["number"]+".html"]
    pages["archive.html"] = page("全部期刊", "<h1>全部期刊</h1>" + "".join(
        f'<a class="item" href="{i["number"]}.html"><small>{escape(i["date"])}</small><b>{escape(i["title"])}</b></a>'
        for i in issues))
    dest.mkdir(parents=True, exist_ok=True)
    for issue in issues:
        num = issue["number"]
        (dest/f"Insights-{num}.mobi").write_bytes(edition([issue], "技术观察 · 第 "+num+" 期"))
    for name, html in pages.items():
        (dest/name).write_text(html, encoding="utf-8")
    print(f"Ink: {len(issues)} issues, {len(pages)} pages")


if __name__ == "__main__":
    build(json.loads((ROOT/"content/articles.json").read_text(encoding="utf-8")), ROOT/"dist/ink")
