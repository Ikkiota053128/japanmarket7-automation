#!/usr/bin/env python3
"""tools/*.js からブックマークに貼る javascript: の文字列を作る(docs/ボタン.md)"""
import re, sys, urllib.parse
from pathlib import Path
repo = sys.argv[1] if len(sys.argv) > 1 else "Ikkiota053128/japanmarket7-automation"
root = Path(__file__).resolve().parent.parent
out = ["# ボタン(ブックマークレット)", "", f"送り先のリポジトリ: `{repo}`", "",
       "ブラウザで新しいブックマークを作り、名前に下の見出し、URLに下の1行をまるごと貼ってください。", ""]
for name in ["候補に追加", "まとめて送る"]:
    js = (root / "tools" / f"{name}.js").read_text(encoding="utf-8").replace("__REPO__", repo)
    js = "\n".join(l for l in js.splitlines() if not l.strip().startswith("//"))
    js = re.sub(r"\s*\n\s*", " ", js).strip()
    out += [f"## {name}", "", "```", "javascript:" + urllib.parse.quote(js, safe="(){}[];:,'=!&|+-*/<>?.$_~ \"\\"), "```", ""]
(root / "docs" / "ボタン.md").write_text("\n".join(out), encoding="utf-8")
print("ok", len(out))
