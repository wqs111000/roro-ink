"""Generate the static Kindle trial PDF and its matching 72 dpi grayscale PNGs."""

import argparse
import os
import subprocess
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


WIDTH, HEIGHT = 1072, 1448
LEFT, RIGHT = 76, 996
REGULAR, BOLD = "TrialRegular", "TrialBold"
PAGES = ("今日", "工作台", "家庭")
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "outputs"
WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"


class TrialPage:
    def __init__(self, canvas):
        self.canvas = canvas

    def text(self, value, x, baseline, size, *, bold=False, align="left", white=False):
        font = BOLD if bold else REGULAR
        width = pdfmetrics.stringWidth(value, font, size)
        left = {"left": x, "center": x - width / 2, "right": x - width}[align]
        if left < LEFT or left + width > RIGHT + 0.01:
            raise ValueError(f"Text exceeds page margins: {value}")
        self.canvas.setFillGray(int(white))
        self.canvas.setFont(font, size)
        self.canvas.drawString(left, HEIGHT - baseline, value)

    def rule(self, y, start=LEFT, end=RIGHT, weight=2):
        self.canvas.setStrokeGray(0)
        self.canvas.setLineWidth(weight)
        self.canvas.line(start, HEIGHT - y, end, HEIGHT - y)

    def box(self, x, y, width, height, *, filled=False):
        self.canvas.setStrokeGray(0)
        self.canvas.setFillGray(0)
        self.canvas.setLineWidth(2)
        self.canvas.rect(x, HEIGHT - y - height, width, height, stroke=not filled, fill=filled)

    def start(self, index, subtitle):
        self.text("Roro Ink", LEFT, 91, 44, bold=True)
        self.box(826, 50, 170, 50)
        self.text("演示数据", 911, 84, 28, bold=True, align="center")
        self.rule(122, weight=4)
        for slot, title in enumerate(PAGES):
            x = LEFT + slot * 184
            self.text(title, x, 177, 32, bold=slot == index)
            if slot == index:
                self.rule(195, x, x + len(title) * 32, weight=6)
        self.text(PAGES[index], LEFT, 322, 112, bold=True)
        self.text(subtitle, LEFT, 385, 36)

    def section(self, title, y, detail=None):
        self.text(title, LEFT, y, 32, bold=True)
        if detail:
            self.text(detail, RIGHT, y, 28, align="right")
        self.rule(y + 22, weight=4)

    def end(self, index, source):
        self.rule(1295, weight=4)
        self.text(source, LEFT, 1344, 28)
        self.text("页面生成  2026-12-12 09:45", LEFT, 1391, 28)
        self.text(f"{index + 1} / {len(PAGES)}", RIGHT, 1391, 28, bold=True, align="right")
        self.canvas.showPage()

    def today(self):
        self.start(0, "2026 年 12 月 12 日  星期六")
        self.section("三件重点", 478, "44 px")
        for number, label in enumerate(
            ("确认构建失败原因", "整理一份亲子阅读清单", "检查门窗传感器连接"), start=1
        ):
            y = 573 + (number - 1) * 95
            self.text(f"{number:02d}", LEFT, y, 30, bold=True)
            self.text(label, LEFT + 85, y, 44)
            self.rule(y + 29)

        self.section("今日简报", 867, "36 px")
        self.text("上周整理的绘本已归档，今天可从阅读清单", LEFT, 951, 36)
        self.text("选一本重读。", LEFT, 1007, 36)

        self.section("字号对照", 1112)
        for x, size in ((LEFT, 36), (555, 44)):
            self.text(f"{size} px", x, 1177, 25)
            self.text("亲子阅读清单", x, 1243, size)
        self.end(0, "来源时间  演示简报  09:30")

    def workbench(self):
        self.start(1, "构建与测试")
        self.box(LEFT, 438, RIGHT - LEFT, 64, filled=True)
        self.text("失败", LEFT + 22, 481, 36, bold=True, white=True)
        self.text("最后上报  09:41", RIGHT - 22, 479, 30, align="right", white=True)
        self.text("Roro 家庭阅读与跨设备同步工具", LEFT, 579, 44, bold=True)
        self.text("Windows 安装包构建", LEFT, 650, 44)
        self.rule(685)
        self.text("安装包签名校验失败。", LEFT, 746, 36)
        self.text("请检查证书配置后重试。", LEFT, 802, 36)

        self.section("其他任务", 945, "最后上报")
        for y, label, status, time in (
            (1048, "书单导入测试", "已完成", "09:26"),
            (1169, "封面缩略图生成", "运行中", "09:44"),
        ):
            self.text(label, LEFT, y, 44)
            self.text(status, 805, y, 36, bold=True, align="right")
            self.text(time, RIGHT, y, 32, align="right")
            self.rule(y + 37)
        self.end(1, "来源时间  演示构建记录  09:44")

    def home(self):
        self.start(2, "家庭设备概况")
        self.section("客厅读数", 478)
        for x, title, value, unit in (
            (LEFT, "温度", "23.6", "°C"),
            (555, "湿度", "52", "%"),
        ):
            self.text(title, x, 579, 36)
            self.text(value, x, 720, 124, bold=True)
            width = pdfmetrics.stringWidth(value, BOLD, 124)
            self.text(unit, x + width + 20, 720, 44)
        self.canvas.line(518, HEIGHT - 547, 518, HEIGHT - 746)
        self.rule(777)

        self.section("设备状态", 900)
        self.box(LEFT, 960, RIGHT - LEFT, 232)
        self.text("玄关门窗传感器", LEFT + 28, 1033, 44, bold=True)
        self.box(807, 988, 161, 67, filled=True)
        self.text("不可用", 887.5, 1033, 36, bold=True, align="center", white=True)
        self.rule(1072, LEFT + 28, RIGHT - 28)
        self.text("最后成功读取  09:20", LEFT + 28, 1147, 36)
        self.end(2, "来源时间  Home Assistant 演示快照  09:40")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--regular-font", type=Path, default=WINDOWS_FONTS / "Deng.ttf")
    parser.add_argument("--bold-font", type=Path, default=WINDOWS_FONTS / "Dengb.ttf")
    parser.add_argument("--pdftoppm", default="pdftoppm", help="Path to the Poppler renderer")
    args = parser.parse_args()
    pdfmetrics.registerFont(TTFont(REGULAR, str(args.regular_font)))
    pdfmetrics.registerFont(TTFont(BOLD, str(args.bold_font)))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = args.output_dir / "Roro-Ink-Trial.pdf"
    canvas = Canvas(str(pdf_path), pagesize=(WIDTH, HEIGHT), pageCompression=1, invariant=1)
    canvas.setTitle("Roro Ink - Kindle trial")
    canvas.setAuthor("Roro Ink")
    canvas.setSubject("Three static grayscale pages with demonstration data")
    page = TrialPage(canvas)
    page.today()
    page.workbench()
    page.home()
    canvas.save()
    subprocess.run(
        [args.pdftoppm, "-r", "72", "-gray", "-png", str(pdf_path), str(args.output_dir / "page")],
        check=True,
    )


if __name__ == "__main__":
    main()
