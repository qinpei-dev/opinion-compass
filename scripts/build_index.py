"""把 docs/data/<qid>.json 汇总成首页用的 docs/data/index.json。"""
import json
import sys
from pathlib import Path

DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "data"
rows = []
for p in DATA.glob("*.json"):
    if p.name == "index.json":
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    r = d["result"]
    rows.append({
        "id": d["id"], "title": d["title"], "one_line": r["one_line"], "n": len(d["items"]),
        "analyzed_at": d["analyzed_at"],
        "camps": [{"name": c["name"], "members": c.get("members", [])} for c in r["camps"]],
        "types": [x["type"] for x in r["disagreements"]],
        "facts": len(d.get("facts", {}).get("items", [])),
        "refs": sum(len(a["refs"]) for c in r["camps"] for a in c["arguments"]) + sum(len(c["refs"]) for c in r["consensus"]),
    })
rows.sort(key=lambda x: x["analyzed_at"], reverse=True)
(DATA / "index.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
print(len(rows), "questions")
