"""Serve the three Roro Ink demonstration pages for the original Kindle browser."""

import argparse
import logging
import re
from logging.handlers import RotatingFileHandler
from datetime import datetime, timedelta
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode


# Match the content of the static PDF and PNG samples.
PAGES = (
    (
        "今日",
        "演示简报 · 09:30",
        """
        <h2>三件重点</h2>
        <ol>
          <li>确认构建失败原因</li>
          <li>整理一份亲子阅读清单</li>
          <li>检查门窗传感器连接</li>
        </ol>
        <h2>今日简报</h2>
        <p>上周整理的绘本已归档，今天可从阅读清单选一本重读。</p>
        """,
    ),
    (
        "工作台",
        "演示构建记录 · 09:44",
        """
        <h2>失败 · 09:41</h2>
        <p><strong>Roro 家庭阅读与跨设备同步工具</strong><br>Windows 安装包构建</p>
        <p>安装包签名校验失败。请检查证书配置后重试。</p>
        <h2>其他任务</h2>
        <ul>
          <li>书单导入测试 · 已完成 · 09:26</li>
          <li>封面缩略图生成 · 运行中 · 09:44</li>
        </ul>
        """,
    ),
    (
        "家庭",
        "Home Assistant 演示快照 · 09:40",
        """
        <ul>
          <li>客厅温度 · 23.6 °C</li>
          <li>客厅湿度 · 52%</li>
          <li>玄关门窗传感器 · <strong>不可用</strong></li>
        </ul>
        <p>玄关门窗传感器最后成功读取于 09:20。</p>
        """,
    ),
)
PAGE_ROUTES = {"/": 1, "/1": 1, "/2": 2, "/3": 3}
SITE = "https://wqs111000.github.io/3d-robotics-insights/"
IMAGE_ROUTES = {f"/page-{number}.png": number for number in (1, 2, 3)}
ALLOWED_OPTIONS = {"view": ("png",), "size": ("44",), "refresh": ("60",)}


def read_options(query):
    options = {}
    if not query:
        return options
    for name, value in parse_qsl(
        query, keep_blank_values=True, strict_parsing=True, max_num_fields=len(ALLOWED_OPTIONS)
    ):
        if name in options or value not in ALLOWED_OPTIONS.get(name, ()):
            raise ValueError("Unknown or duplicate option")
        options[name] = value
    return options


def page_url(number, options):
    query = urlencode(options)
    return f"/{number}?{escape(query, quote=True)}" if query else f"/{number}"


def page_link(number, options, label):
    return f'<a href="{page_url(number, options)}">{label}</a>'


def option_link(number, options, name, value, enable_label, disable_label):
    new_options = options.copy()
    if name in new_options:
        del new_options[name]
        label = disable_label
    else:
        new_options[name] = value
        label = enable_label
    return page_link(number, new_options, label)


def render_page(number, options, live=False):
    title, source, body = PAGES[number - 1]
    image_view = "view" in options
    live = live and not image_view
    if live:
        from dashboard import content
        source, body = content(number)
        if number == 1:
            body = f"""<h2>3D &amp; Robotics Insights</h2>
<p><a href="{SITE}ink/">在线读最新一期</a>　<a href="{SITE}ink/archive.html">往期</a></p>
<p class="meta"><a href="/ink/">本地备份 · 010</a>　<a href="/Insights-010.pdf">下载第 010 期 PDF</a></p>""" + body
    badge = "本地看板" if live else "演示数据 · 2026-12-12 周六"
    source_label = "来源" if live else "样例来源"
    font_size = options.get("size", "36")
    auto_refresh = '<meta http-equiv="refresh" content="60">' if "refresh" in options else ""
    now = datetime.now().astimezone()
    generated = now.strftime("%Y-%m-%d %H:%M:%S %z")
    if live:
        generated = f'{now:%H:%M:%S} · {(now+timedelta(minutes=2)):%H:%M:%S} 后请刷新'
        badge = f'RORO INK　 {now:%Y.%m.%d}'
    # The image view must remain navigable if the browser cannot draw Chinese text.
    tab_names = ("Today", "Work", "Home") if image_view else tuple(page[0] for page in PAGES)
    tabs = " ".join(
        f"<strong>{name}</strong>" if position == number else page_link(position, options, name)
        for position, name in enumerate(tab_names, 1)
    )
    previous_label, next_label, refresh_label = ("Prev", "Next", "Refresh") if image_view else ("上一页", "下一页", "刷新")
    controls = " ".join(
        (
            page_link((number - 2) % len(PAGES) + 1, options, previous_label),
            page_link(number % len(PAGES) + 1, options, next_label),
            page_link(number, options, refresh_label),
        )
    )
    view_link = option_link(number, options, "view", "png", "PNG 演示样张", "HTML")
    if image_view:
        body = f'<img src="/page-{number}.png" alt="{title}灰度样张">'
        size_link = ""
        refresh_link = option_link(number, options, "refresh", "60", "Auto (60 s)", "Stop auto")
    else:
        size_link = option_link(number, options, "size", "44", "试用 44 像素", "恢复 36 像素")
        refresh_link = option_link(number, options, "refresh", "60", "开启 60 秒刷新", "改用手动刷新")

    live_style = """
.mast {border-bottom:4px solid #000; padding:.5em 0; font-weight:bold;}
.nav {border:0; font-size: .86em; margin-bottom:.55em;}
.nav a, .nav strong {padding:.25em .55em; margin-right:.25em;}
.nav strong {background:#000; color:#fff;}
.controls {border-top:3px solid #000; margin-top:1em;}
.meta {font-size:.7em;}
.settings {font-size:.65em;}
.result {font-size:1.35em; text-align:center;}
""" if live else ""
    if live:
        body_html = f"""
<div class="mast">{badge}</div>
<div class="nav">{tabs} <a href="{SITE}ink/">技术刊</a></div>
<div class="meta">本次响应：{generated}</div>
{body}
<p class="meta">{source_label}：{source}</p>
<div class="nav controls">{controls}</div>
<div class="settings">{size_link} {refresh_link} {view_link}</div>"""
    else:
        body_html = f"""
<h1>{title}</h1>
<p class="meta"><strong>{badge}</strong></p>
<div class="nav">{tabs}</div>
<div class="nav">{controls}</div>
<p class="meta">本次响应：{generated}<br>{source_label}：{source}</p>
<div class="settings">{view_link} {size_link} {refresh_link}</div>
{body}"""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{auto_refresh}
<title>{title} · Roro Ink</title>
<style type="text/css">
body {{ color: #000; background: #fff; margin: 14px 5%;
       font: {font_size}px/1.45 sans-serif; word-wrap: break-word; }}
h1 {{ margin: .15em 0; font-size: 1.35em; }}
h2 {{ margin: .6em 0 .15em; font-size: 1.05em; }}
.result {{ background: #000; color: #fff; font-weight: bold; padding: .2em .45em; }}
p, ol, ul {{ margin: .2em 0 .45em; }}
ol, ul {{ padding-left: 1.5em; }}
.nav, .meta, .settings {{ font-size: 24px; }}
.nav, .settings {{ border-top: 2px solid #000; padding: .2em 0; }}
.nav a, .nav strong, .settings a {{ display: inline-block; padding: 6px 10px; }}
a, a:visited {{ color: #000; text-decoration: underline; }}
img {{ display: block; width: 100%; height: auto; border: 0; margin: .2em 0; }}
{live_style}
</style>
</head>
<body>
{body_html}
</body>
</html>
""".encode("utf-8")


def request_kind(address, host, agent):
    if address in ("127.0.0.1", host):
        return "local"
    return "kindle-hint" if "kindle" in agent.lower() else "lan"


class TrialHandler(BaseHTTPRequestHandler):
    asset_directory = Path(__file__).resolve().parent / "outputs"

    def log_message(self, format, *args):
        # Request paths and client details are unnecessary for the demonstration.
        pass

    def note_delivery(self, page, mode, refresh=False):
        trace = getattr(self.server, "delivery_trace", None)
        if trace is None or self.command != "GET":
            return
        kind = request_kind(self.client_address[0], self.server.server_address[0],
                            self.headers.get("User-Agent", ""))
        trace.info("%s page=%d mode=%s refresh=%s", kind, page, mode,
                   "60" if refresh else "manual")

    def respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, max-age=0, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        # Match the original request target because the base handler can fold leading slashes.
        target = self.requestline.split()[1]
        path, separator, query = target.partition("?")
        if getattr(self.server, "live", False) and not separator:
            if re.fullmatch(r"/ink/Insights-[0-9]{3}\.mobi", path):
                book = self.asset_directory / "ink" / path[5:]
                if book.is_file():
                    self.respond(HTTPStatus.OK, "application/x-mobipocket-ebook", book.read_bytes())
                    return
            if path == "/Insights-010.pdf":
                pdf = self.asset_directory / "Insights-010.pdf"
                if pdf.is_file():
                    self.respond(HTTPStatus.OK, "application/pdf", pdf.read_bytes())
                    return
            if re.fullmatch(r"/ink/(?:(?:index|archive|[0-9]{3}(?:-[0-9]+)?)\.html)?", path):
                page = self.asset_directory / "ink" / (path[5:] or "index.html")
                if page.is_file():
                    html = page.read_text(encoding="utf8").replace('href="../', f'href="{SITE}')
                    html = html.replace("<nav>", '<nav><a href="/">返回看板</a>', 1)
                    self.respond(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf8"))
                    return
        if path in PAGE_ROUTES:
            try:
                options = read_options(query)
            except ValueError:
                self.respond(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", b"Bad request\n")
                return
            body = render_page(PAGE_ROUTES[path], options, getattr(self.server, "live", False))
            self.respond(HTTPStatus.OK, "text/html; charset=utf-8", body)
            self.note_delivery(PAGE_ROUTES[path], options.get("view", "html"), "refresh" in options)
            return
        if path in IMAGE_ROUTES and not separator:
            try:
                body = (self.asset_directory / f"page-{IMAGE_ROUTES[path]}.png").read_bytes()
            except FileNotFoundError:
                self.respond(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Sample image unavailable\n")
                return
            self.respond(HTTPStatus.OK, "image/png", body)
            self.note_delivery(IMAGE_ROUTES[path], "asset")
            return
        self.respond(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not found\n")

    do_HEAD = do_GET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="IPv4 bind address (default 127.0.0.1)")
    parser.add_argument("--port", default=8765, type=int, help="TCP port (default 8765)")
    parser.add_argument("--trace", action="store_true", help="Record anonymous delivery diagnostics locally")
    parser.add_argument("--live", action="store_true", help="Serve the local dashboard in HTML mode")
    args = parser.parse_args()

    with ThreadingHTTPServer((args.host, args.port), TrialHandler) as server:
        server.live = args.live
        if args.trace:
            directory = Path(__file__).resolve().parent / ".trial"
            directory.mkdir(exist_ok=True)
            sink = RotatingFileHandler(directory / "delivery.log", maxBytes=65536, backupCount=1)
            sink.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            server.delivery_trace = logging.getLogger("trial.delivery")
            server.delivery_trace.setLevel(logging.INFO)
            server.delivery_trace.addHandler(sink)
        print(f"Roro Ink trial  http://{args.host}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
