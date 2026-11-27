"""data.json の文章を、textlint で検査できる Markdown に書き出す。

出力先: lint/content.md
指摘が出たら、見出しの [id] で data.json の該当講座を探して直す。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))

out = ["# 講座の文章チェック用（自動生成・直接編集しない）", ""]

out += ["## サイト全体", "", data["meta"]["note"], ""]

for t in data["topics"]:
    out += [f"## テーマ [{t['id']}] {t['name']}", "", t["desc"], ""]

for s in data["route"]:
    out += [f"## ルート [{s['id']}] {s['name']}", "", s["goal"], ""]

for c in data["creators"]:
    out += [f"## クリエイター [{c['id']}] {c['name']}", "", c["desc"], ""]

for e in data["entries"]:
    out += [f"## 講座 [{e['id']}] {e['title']}", ""]
    for p in e["points"]:
        out += [p, ""]
    out += [f"練習：{e['practice']}", ""]

dest = ROOT / "lint" / "content.md"
dest.parent.mkdir(exist_ok=True)
dest.write_text("\n".join(out), encoding="utf-8")
print(f"wrote {dest.relative_to(ROOT)} ({len(data['entries'])} entries)")
