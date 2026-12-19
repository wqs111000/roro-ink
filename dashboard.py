"""Render the local, read-only HTML views. No network I/O on page requests."""
from datetime import date, datetime
from html import escape
import json
import re
from pathlib import Path

BRIEF = Path(__file__).resolve().parent / "private" / "brief.json"
STATES = {"running": "运行中", "success": "通过", "failed": "失败",
          "stale": "上报中断", "unknown": "暂无可靠结果"}


def today(path, day):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        # PowerShell's round-trip format includes seven fractional digits.
        stamp = re.sub(r"\.([0-9]{6})[0-9]+(?=[+-])", r".\1", data["generated"])
        generated = datetime.fromisoformat(stamp)
        if generated.utcoffset() is None or generated > datetime.now().astimezone():
            raise ValueError
        entries = data["priorities"]
        if not isinstance(entries, list) or len(entries) > 3:
            raise ValueError
        if not all(isinstance(v, str) and v.strip() for v in [*entries, data["source"], data["summary"]]):
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError):
        return "等待导入", "<h2>暂无简报</h2><p>没有可用的本地简报，请稍后刷新。</p>"
    local = generated.astimezone()
    old = local.date() != day
    heading = "往期简报 · 今天尚未更新" if old else "今日简报"
    body = f'<h2>{heading}</h2><p>{escape(data["summary"])}</p>'
    if not old and entries:
        body += "<h2>今日重点</h2><ol>" + "".join(f"<li>{escape(t)}</li>" for t in entries) + "</ol>"
    return f'{escape(data["source"])} · {local:%Y-%m-%d %H:%M}', body


def work(task):
    state = task["status"] if task["status"] in STATES else "unknown"
    number = escape(task["id"])
    when = escape(task["updated"]) or "无记录"
    body = f'<h2>Roro Ink · 本地测试</h2><p class="result">{STATES[state]}</p>'
    body += f'<p>{escape(task["summary"])}</p><p class="meta">任务 {number or "—"} · 最后上报 {when}</p>'
    return "本机测试进程", body


def home(rows):
    if not rows:
        return "未接入", "<h2>等待家庭数据</h2><p>尚无已配置的传感器读数。</p>"
    body = ""
    for r in rows:
        value = escape(r["value"]) if r["status"] in ("ok", "stale") else "未知"
        if r["status"] == "stale":
            value += "（已过期）"
        body += f'<h2>{escape(r["label"])}</h2><p>{value}</p><p class="meta">更新时间 {escape(r["updated"]) or "未知"}</p>'
    return "Home Assistant · 只读", body


def content(number):
    if number == 1:
        return today(BRIEF, date.today())
    if number == 2:
        from task_feed import read_task
        return work(read_task())
    from home_feed import read_home
    return home(read_home())
