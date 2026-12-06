"""批量离线分析：生成静态站用的预置 JSON。

python -X utf8 scripts/batch_analyze.py hot          # 拉热榜存到 scripts/out/hot.json
python -X utf8 scripts/batch_analyze.py run URL ...  # 分析问题，结果写到 docs/data/<qid>.json
"""

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from try_analyze_lib import SYSTEM, answer_id, llm, zhihu  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "scripts" / "out"
DATA = ROOT / "docs" / "data"


def hot():
    items = zhihu("/api/v1/content/hot_list", Limit=30)["Items"]
    OUT.mkdir(exist_ok=True)
    (OUT / "hot.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    for i, it in enumerate(items):
        print(i, it["Title"], it["Url"].split("?")[0])


def analyze(question_url, title):
    answers, offset = [], 0
    for _ in range(2):
        data = zhihu("/api/v1/content/question_answers", QuestionUrl=question_url, Offset=offset, Limit=50)
        answers += data["Items"]
        paging = data["Paging"]
        if paging.get("IsEnd") or "NextOffset" not in paging:
            break
        offset = paging["NextOffset"]
        time.sleep(2)

    time.sleep(2)
    votes = {}
    for it in zhihu("/api/v1/content/zhihu_search", Query=title, Count=10)["Items"]:
        aid = answer_id(it["Url"])
        if aid:
            votes[aid] = (it["VoteUpCount"], it["AuthorName"])

    items, seen = [], set()
    for a in answers:
        summary = a["Summary"].strip()
        aid = answer_id(a["Url"])
        if len(summary) < 15 or aid in seen:
            continue
        seen.add(aid)
        vote, author = votes.get(aid, (None, None))
        items.append({"id": f"A{len(items) + 1}", "url": a["Url"], "summary": summary, "vote": vote, "author": author})
    ids = {it["id"] for it in items}
    lines = "\n".join(
        f"[{it['id']}]{' 赞同' + str(it['vote']) if it['vote'] is not None else ''} {it['summary']}" for it in items
    )
    raw, usage = llm(SYSTEM, f"问题：{title}\n\n回答（共 {len(items)} 条）：\n{lines}")
    result = json.loads(raw)

    # 丢掉无效引用
    keep = lambda refs: [r for r in refs if r in ids]  # noqa: E731
    for camp in result["camps"]:
        camp["members"] = keep(camp.get("members", []))
        for arg in camp["arguments"]:
            arg["refs"] = keep(arg["refs"])
        camp["arguments"] = [a for a in camp["arguments"] if a["refs"]]
    result["consensus"] = [c for c in result["consensus"] if keep(c["refs"]) and c.update(refs=keep(c["refs"])) is None]

    qid = re.search(r"question/(\d+)", question_url).group(1)
    DATA.mkdir(parents=True, exist_ok=True)
    doc = {
        "id": qid,
        "question": question_url,
        "title": title,
        "analyzed_at": time.strftime("%Y-%m-%d %H:%M"),
        "total_answers": paging.get("Totals"),
        "items": items,
        "result": result,
    }
    (DATA / f"{qid}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK {qid} {title} | {len(items)} 条 | {len(result['camps'])} 阵营 | tokens {usage['total_tokens']}")


if __name__ == "__main__":
    if sys.argv[1] == "hot":
        hot()
    else:
        titles = {it["Url"].split("?")[0]: it["Title"] for it in json.loads((OUT / "hot.json").read_text(encoding="utf-8"))}
        for url in sys.argv[2:]:
            try:
                analyze(url, titles[url])
                time.sleep(3)
            except Exception as e:  # 一个问题失败不影响其他
                print("FAIL", url, e)
