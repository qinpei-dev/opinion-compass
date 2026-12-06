"""用知乎直答给每个问题的事实分歧做核查，结果写回 docs/data/<qid>.json 的 facts 字段。

python -X utf8 scripts/fact_check.py [qid ...]   # 不给 qid 时处理所有还没有 facts 的问题
"""

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from try_analyze_lib import zhida  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"

PROMPT = """你是事实核查助手。知乎问题「{title}」下的讨论，本质在争：{one_line}
讨论中的分歧点：
{topics}

请检索可靠资料，挑 2–3 个最影响判断的**事实问题**逐条核查（价值观问题不要核查）。
只输出 JSON，不要任何其他文字：
{{"items": [{{"question": "需要核实的事实（≤30字）", "finding": "目前能确认的情况（≤110字），说清哪些已有定论、哪些还不能确认", "sources": ["出处名称，如 NTSB 年度报告、新华社"]}}]}}"""


def check(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    res = doc["result"]
    dis = res["disagreements"]
    facts = [d for d in dis if d["type"] == "事实分歧"] or dis
    topics = "\n".join(
        f"- [{d['type']}] {d['topic']}：" + "；".join(f"{k}认为{v}" for k, v in d["sides"].items()) for d in facts
    )
    r = zhida(PROMPT.format(title=doc["title"], one_line=res["one_line"], topics=topics))
    text = r["choices"][0]["message"]["content"]
    items = json.loads(re.search(r"\{.*\}", text, re.S).group(0))["items"]
    doc["facts"] = {"model": r["model"], "at": time.strftime("%Y-%m-%d %H:%M"), "items": items}
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("OK", doc["id"], doc["title"][:20], len(items))


if __name__ == "__main__":
    paths = (
        [DATA / f"{q}.json" for q in sys.argv[1:]]
        if len(sys.argv) > 1
        else [p for p in DATA.glob("*.json") if p.name != "index.json" and "facts" not in json.loads(p.read_text(encoding="utf-8"))]
    )
    for p in paths:
        try:
            check(p)
        except Exception as e:  # 一个失败不影响其他，失败的再单独重跑
            print("FAIL", p.stem, e)
        time.sleep(2)
