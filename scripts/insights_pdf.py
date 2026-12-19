"""Build the latest Insights issue as a monochrome, linked Kindle reading PDF."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from render_trial import BOLD, HEIGHT, LEFT, REGULAR, RIGHT, WIDTH, WINDOWS_FONTS, TrialPage


PROJECT = Path(__file__).resolve().parents[1]
SITE = "https://wqs111000.github.io/3d-robotics-insights/"
BODY = 36
LEADING = 49
FOOTER = 1344
NO_LINE_START = "，。；：！？、）】》］」』”’％,.!?;:)]}"
NO_LINE_END = "（【《［「『“‘([{"
TOKENS = re.compile(r"[a-zA-Z0-9%./*+–-]+| +|.")


def text_width(value, size, bold=False):
    return pdfmetrics.stringWidth(value, BOLD if bold else REGULAR, size)


def wrap(value, size, width, bold=False):
    lines = []
    line = []
    for word in TOKENS.findall(" ".join(value.split())):
        if not line and word.isspace():
            continue
        candidate = "".join(line) + word
        if line and text_width(candidate.rstrip(), size, bold) > width:
            while line and line[-1].isspace():
                line.pop()
            carry = []
            if len(line) > 1 and (word[0] in NO_LINE_START or line[-1][-1] in NO_LINE_END):
                carry.append(line.pop())
            lines.append("".join(line).rstrip())
            line = carry
        if line or not word.isspace():
            line.append(word)
    if line:
        lines.append("".join(line).rstrip())
    return lines


def secure_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None:
        raise ValueError("A source link must be an HTTP(S) URL")
    return url


class InsightsBook(TrialPage):
    def __init__(self, canvas, data):
        super().__init__(canvas)
        self.site = data["site"]
        self.issue = data["issues"][-1]
        self.articles = self.issue["snapshots"]
        self.site_url = secure_url(self.site.get("public_url", SITE)).rstrip("/") + "/"
        self.number = self.issue["number"]
        self.pages = 2 + len(self.articles) * 2
        self.page = 0

    def rectangle(self, x1, y1, x2, y2):
        return x1, HEIGHT - y2, x2, HEIGHT - y1

    def jump(self, target, x1, y1, x2, y2):
        self.canvas.linkRect("", target, Rect=self.rectangle(x1, y1, x2, y2), thickness=0)

    def link(self, label, target, x, baseline, size=32, *, local=False):
        end = x + text_width(label, size, bold=True)
        self.text(label, x, baseline, size, bold=True)
        self.rule(baseline + 9, x, end)
        if local:
            self.jump(target, x - 5, baseline - size - 3, end + 5, baseline + 17)
        else:
            self.canvas.linkURL(secure_url(target), self.rectangle(x - 5, baseline - size - 3, end + 5, baseline + 17), thickness=0)

    def start_page(self, anchor, outline=None, level=0):
        self.page += 1
        self.canvas.bookmarkPage(anchor)
        if outline:
            self.canvas.addOutlineEntry(outline, anchor, level=level, closed=False)
        self.text(self.site["name"], LEFT, 77, 35, bold=True)
        self.text(f"第 {self.number} 期", RIGHT, 77, 29, align="right")
        self.rule(107, weight=4)

    def finish_page(self, review_anchor=None):
        self.rule(FOOTER, weight=4)
        if self.page == 1:
            self.text("Kindle 离线阅读版", LEFT, 1400, 28)
        else:
            self.link("返回目录", "contents", LEFT, 1400, 28, local=True)
        if review_anchor:
            self.link("下一页  局限与验证", review_anchor, 406, 1400, 28, local=True)
        self.text(f"{self.page} / {self.pages}", RIGHT, 1400, 28, bold=True, align="right")
        self.canvas.showPage()

    def block(self, value, y, *, size=BODY, leading=LEADING, x=LEFT, bold=False):
        lines = wrap(value, size, RIGHT - x, bold)
        for line in lines:
            if y > FOOTER - 32:
                raise ValueError(f"Page {self.page} does not fit: {value[:50]}")
            self.text(line, x, y, size, bold=bold)
            y += leading
        return y

    def section(self, title, y, gap=76):
        self.text(title, LEFT, y, 34, bold=True)
        self.rule(y + 19, weight=3)
        return y + gap

    def cover(self):
        self.start_page("contents", "本期目录")
        title = self.issue["title"].split(" · ", 1)[-1]
        y = self.block(title, 227, size=75, leading=89, bold=True)
        self.text(f"{self.issue['date']}  ·  {self.site['subtitle']}", LEFT, y - 2, 32)
        y = self.block(self.issue["focus_title"], y + 71, size=41, leading=56, bold=True)
        y = self.block(self.issue["focus_summary"], y + 2, size=36, leading=49)
        y = self.block(self.issue["description"], y + 13, size=30, leading=43)
        y = self.section("本期目录", y + 17)
        for index, item in enumerate(self.articles, 1):
            self.text(f"{index:02d}", LEFT, y, 30, bold=True)
            self.text(item["name"], LEFT + 76, y, 37, bold=True)
            self.text(f"{index * 2:02d}", RIGHT, y, 30, bold=True, align="right")
            title = item["title"].split("：", 1)[-1]
            end = self.block(title, y + 46, size=30, leading=39, x=LEFT + 76)
            self.rule(end - 16)
            self.jump(item["id"], LEFT, y - 36, RIGHT, end - 16)
            y = end + 34
        y -= 3
        self.link("资料来源", "sources", LEFT, y, 31, local=True)
        self.link("联网阅读", urljoin(self.site_url, "ink/"), LEFT + 180, y, 31)
        self.link("在线报告目录", urljoin(self.site_url, "reports/"), LEFT + 360, y, 31)
        self.block("资料来自公开论文和站点快照，未作独立复现或实测。", y + 61, size=29, leading=38)
        self.finish_page()

    def paper(self, item, index):
        self.start_page(item["id"], item["name"])
        self.text(f"{index:02d}  /  论文速读", LEFT, 170, 32, bold=True)
        y = self.block(item["title"], 221, size=54, leading=65, bold=True)
        self.text(f"{item['date_label']}  {item['event_date']}", LEFT, y - 10, 31)
        y = self.section("摘要", y + 43, gap=66)
        y = self.block(item["summary"], y)
        y = self.section("论文报告的事实", y + 21, gap=66)
        source_numbers = {source["id"]: number for number, source in enumerate(item["sources"], 1)}
        for number, fact in enumerate(item["facts"], 1):
            self.text(f"{number:02d}", LEFT, y, 30, bold=True)
            refs = fact.get("source_ids", [])
            for slot, source_id in enumerate(refs):
                self.link(f"[{source_numbers[source_id]}]", self.source_anchor(item, source_id), LEFT + slot * 30, y + 31, 22, local=True)
            y = self.block(fact["text"], y, x=LEFT + 68) + 13
        self.finish_page(review_anchor=f"{item['id']}-review")

    def review(self, item, index):
        self.start_page(f"{item['id']}-review", "局限与验证", level=1)
        self.text(f"{index:02d}  /  {item['name']}", LEFT, 170, 32, bold=True)
        y = self.block("局限与验证", 274, size=81, leading=84, bold=True)
        for title, key in (
            ("研究局限", "limitations"), ("本站判断", "judgment"),
            ("建议实验", "experiment"), ("后续关注", "watch"),
        ):
            y = self.section(title, y + 8)
            y = self.block(item[key], y)
        self.link("站点观察原文", urljoin(self.site_url, f"observations/{quote(item['id'], safe='')}/"), LEFT, y + 22, 31)
        self.link("论文与资料", "sources", LEFT + 260, y + 22, 31, local=True)
        self.finish_page()

    def source_anchor(self, item, source_id):
        return f"source-{item['id']}-{source_id}"

    def sources(self):
        self.start_page("sources", "资料来源")
        y = self.block("资料来源", 203, size=75, leading=70, bold=True)
        disclosure = "资料来自公开论文和站点快照，未作独立复现或实测。"
        if self.issue.get("status", "").startswith("pending"):
            disclosure += "本期线上发布状态待核验。"
        y = self.block(disclosure, y - 7, size=30, leading=41)
        y += 9
        for item in self.articles:
            y = self.section(item["name"], y, gap=64)
            title = item["sources"][0]["title"]
            y = self.block(title, y, size=30, leading=35)
            self.text(f"论文提交  {item['event_date']}    快照核对  {item['checked_on']}", LEFT, y - 2, 26)
            y += 40
            for index, source in enumerate(item["sources"], 1):
                self.canvas.bookmarkHorizontalAbsolute(self.source_anchor(item, source["id"]), HEIGHT - y + 53)
                self.link(f"[{index}] {source['label']}", source["url"], LEFT, y, 28)
                short_url = urlsplit(source["url"])
                self.text(short_url.netloc + short_url.path, RIGHT, y, 26, align="right")
                y = self.block(source["scope"], y + 35, size=27, leading=36)
            y += 8
        self.finish_page()

    def render(self):
        self.cover()
        for index, item in enumerate(self.articles, 1):
            self.paper(item, index)
            self.review(item, index)
        self.sources()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=PROJECT / ".trial" / "articles.json")
    parser.add_argument("--output", type=Path, default=PROJECT / "outputs" / "Insights-010.pdf")
    parser.add_argument("--regular-font", type=Path, default=WINDOWS_FONTS / "Deng.ttf")
    parser.add_argument("--bold-font", type=Path, default=WINDOWS_FONTS / "Dengb.ttf")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    pdfmetrics.registerFont(TTFont(REGULAR, str(args.regular_font)))
    pdfmetrics.registerFont(TTFont(BOLD, str(args.bold_font)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    canvas = Canvas(str(args.output), pagesize=(WIDTH, HEIGHT), pageCompression=1)
    issue = data["issues"][-1]
    canvas.setTitle(f"{data['site']['name']} · {issue['title']}")
    canvas.setAuthor(data['site']['author_label'])
    canvas.setSubject("Kindle 离线阅读版 · 站点快照 · 未作独立实测")
    InsightsBook(canvas, data).render()
    canvas.save()


if __name__ == "__main__":
    main()
