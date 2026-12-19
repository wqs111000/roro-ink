"""Generate a self-contained, searchable Kindle anthology of approved observations."""
import argparse
import json
from pathlib import Path
from urllib.parse import quote
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from insights_pdf import (InsightsBook, SITE, PROJECT, LEFT, RIGHT, WIDTH, HEIGHT,
                          REGULAR, BOLD, WINDOWS_FONTS, wrap)


class Collection(InsightsBook):
    def __init__(self, canvas, data):
        super().__init__(canvas, data)
        approved = {a["id"] for a in data["items"] if a.get("publish_approved") is True}
        self.issues = sorted(data["issues"], key=lambda i: i["date"], reverse=True)
        self.topics = {t["id"]: t["label"] for t in data["topics"]}
        self.entries = []
        self.indexes = []
        for issue in self.issues:
            rows = []
            for i, item in enumerate(issue["snapshots"], 1):
                if item["id"] not in approved or item.get("publish_approved") is not True:
                    raise ValueError("Unapproved observation")
                row = (f"p{issue['number']}-{i}", issue, item)
                rows.append(row)
                self.entries.append(row)
            self.indexes.append(("n"+issue["number"], issue["title"], rows))
        for key, title in self.topics.items():
            rows = [r for r in self.entries if r[2]["topic"] == key]
            for i in range(0, len(rows), 7):
                suffix = f"   {i//7+1} / {(len(rows)+6)//7}" if len(rows)>7 else ""
                self.indexes.append((key+str(i), title+suffix, rows[i:i+7]))
        self.pages_for = {k: self.layout(a) for k, _, a in self.entries}
        self.pages = 2 + len(self.indexes) + sum(map(len, self.pages_for.values()))
        self.numbers = {"home":1, "issues":2}
        for i, (k, _, _) in enumerate(self.indexes, 3):
            self.numbers[k] = i
        n = len(self.indexes)+3
        for key, _, _ in self.entries:
            self.numbers[key] = n
            n += len(self.pages_for[key])

    def layout(self, a):
        pages = [[]]
        y = 124
        def add(text, size, step, bold=False, space=0, reserve=0):
            nonlocal y
            lines = wrap(text, size, RIGHT-LEFT-36, bold)
            if y+space+step*len(lines)+reserve>1300 and (bold or len(lines)<=5):
                pages.append([])
                y = 124
            y += space
            for line in lines:
                if y+step>1300:
                    pages.append([])
                    y = 124
                y += step
                pages[-1].append((line, y, size, bold))
        add(a["title"], 46, 62, True, reserve=100)
        add(a["summary"], 36, 49, space=18)
        add("技术要点", 38, 56, True, 20, 100)
        for i, f in enumerate(a["facts"], 1):
            add(f"{i:02}  "+f["text"], 36, 49, space=11)
        pages.append([])
        y = 124
        add(a["name"], 40, 56, True)
        for key, name in [("judgment","判断"),("limitations","适用边界"),
                          ("experiment","建议实验"),("watch","后续关注")]:
            if a.get(key):
                reserve = 49 * min(5, len(wrap(a[key], 36, RIGHT-LEFT-36)))
                add(name, 38, 56, True, 20, reserve)
                add(a[key], 36, 49)
        return pages

    def begin(self, key, label, title=None):
        self.page += 1
        self.canvas.bookmarkPage(key)
        if title:
            self.canvas.addOutlineEntry(title, key)
        self.text("3D & Robotics Insights", LEFT, 76, 34, bold=True)
        self.text(label, RIGHT, 76, 30, align="right")
        self.rule(107, weight=4)

    def end(self, third=None):
        self.rule(1331, weight=4)
        self.link("专题", "home", LEFT+6, 1397, 32, local=True)
        self.link("期刊目录", "issues", 257, 1397, 32, local=True)
        if third:
            self.link(third[0], third[1], 490, 1397, 32, local=True)
        self.text(f"{self.page} / {self.pages}", RIGHT, 1397, 31, align="right")
        self.canvas.showPage()

    def row(self, y, key, title, size=36, height=100):
        self.rule(y)
        lines = wrap(title, size, RIGHT-LEFT-135, True)
        if len(lines)*46 > height:
            raise ValueError(title)
        for i, line in enumerate(lines):
            self.text(line, LEFT+4, y+height/2+size*.34+(i-(len(lines)-1)/2)*46, size, bold=True)
        self.text(str(self.numbers[key]), RIGHT-4, y+height/2+11, 30, align="right")
        self.jump(key, LEFT, y+1, RIGHT, y+height-1)

    def render(self):
        self.begin("home", "离线合订本", "专题索引")
        self.text("三维与机器人", LEFT, 255, 94, bold=True)
        self.text("技术观察", LEFT, 380, 94, bold=True)
        self.text(f"{self.issues[-1]['date']}   —   {self.issues[0]['date']}      /      {len(self.entries)} 篇", LEFT, 468, 34)
        self.row(540, "issues", "按期号阅读", 41, 118)
        for i, (key, title) in enumerate(self.topics.items()):
            self.row(658+110*i, key+"0", title, 36, 110)
        self.rule(1098)
        self.link("联网读最新一期", SITE+"ink/", LEFT+5, 1187, 34)
        self.link("深度报告", SITE+"reports/", 610, 1187, 34)
        self.text("依据公开资料整理，文中实验结果未经独立复现。", LEFT, 1280, 30)
        self.end()
        self.begin("issues", "期刊目录", "按期号阅读")
        for i, issue in enumerate(self.issues):
            self.row(134+115*i, "n"+issue["number"], issue["title"], 34, 115)
        self.end()
        for j, (key, title, rows) in enumerate(self.indexes):
            self.begin(key, "文章索引", title)
            for i, line in enumerate(wrap(title, 42, RIGHT-LEFT-32, True)):
                self.text(line, LEFT, 184+i*54, 42, bold=True)
            for i, (k, issue, a) in enumerate(rows):
                self.row(273+149*i, k, a["title"], 33, 149)
            nxt = self.indexes[j+1][0] if j+1<len(self.indexes) else ""
            topic = rows[0][2]["topic"]
            self.end(("续页", nxt) if key.startswith(topic) and nxt.startswith(topic) else None)
        for k, issue, a in self.entries:
            pages = self.pages_for[k]
            for i, lines in enumerate(pages):
                self.begin(k if not i else f"{k}-{i}", f"第 {issue['number']} 期    {i+1} / {len(pages)}", a["name"] if not i else None)
                for line, y, size, bold in lines:
                    self.text(line, LEFT, y, size, bold=bold)
                if i == len(pages)-1 and lines[-1][1] < 1200:
                    self.link("联网读完整笔记", SITE+"observations/"+quote(a["id"], safe="")+"/", LEFT+6, 1280, 32)
                    self.link("原始资料", a["sources"][0]["url"], 650, 1280, 32)
                self.end(("本期目录", "n"+issue["number"]))
        assert self.page == self.pages
        self.canvas.save()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=PROJECT/".trial/articles.json")
    p.add_argument("--output", type=Path, default=PROJECT/"outputs/Insights-001-010.pdf")
    args = p.parse_args()
    data = json.loads(args.input.read_text(encoding="utf8"))
    for name, font in [(REGULAR,"Deng.ttf"), (BOLD,"Dengb.ttf")]:
        pdfmetrics.registerFont(TTFont(name, str(WINDOWS_FONTS/font)))
    canvas = Canvas(str(args.output), pagesize=(WIDTH, HEIGHT), invariant=1)
    canvas.setTitle("3D & Robotics Insights | 001-010")
    canvas.setAuthor("Roro Ink")
    Collection(canvas, data).render()


if __name__ == "__main__":
    main()
