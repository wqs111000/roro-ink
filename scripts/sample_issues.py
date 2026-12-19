"""Generate deterministic synthetic issues without accessing a personal library."""
from pathlib import Path
import runpy


def sample_data():
    items, issues = [], []
    for i in range(1, 11):
        number = f"{i:03}"
        articles = []
        for k in range(5 if i == 1 else 3 if i == 10 else 4):
            key = f"example-{number}-{k}"
            items.append({"id": key, "publish_approved": True})
            articles.append({
                "id": key, "publish_approved": True, "name": key,
                "title": f"实验 {number}：地图与导航 {k}",
                "summary": "模拟观测 & 中文摘要。" * 32,
                "facts": [{"text": "检查位置误差。"}],
                "experiment": "用不同的初始位置重复测量。", "sources": [],
            })
        issues.append({
            "number": number, "date": f"2026-01-{i:02}", "title": f"示例刊 {number}",
            "focus_title": "地图实验", "focus_summary": "合成测试数据", "snapshots": articles,
        })
    return {"items": items, "issues": issues}


def build_sample(dest, data=None):
    build = runpy.run_path(str(Path(__file__).with_name("build-ink.py")))["build"]
    build(sample_data() if data is None else data, Path(dest))
