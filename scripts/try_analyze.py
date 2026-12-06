"""开赛前效果验证：取一个热榜问题的回答，用 DeepSeek 做立场分析。

用法：python -X utf8 scripts/try_analyze.py [知乎问题URL]
不传 URL 时从热榜挑第一个问题。结果存到 scripts/out/。
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(
    line.split("=", 1)
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in line
)
ZHIHU = "https://developer.zhihu.com"
MODEL = "deepseek-flash"


def zhihu(path, **params):
    req = urllib.request.Request(
        f"{ZHIHU}{path}?{urllib.parse.urlencode(params)}",
        headers={
            "Authorization": f"Bearer {ENV['ZHIHU_ACCESS_SECRET'].strip()}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body["Code"] != 0:
        raise RuntimeError(f"{path}: {body['Code']} {body['Message']}")
    return body["Data"]


def llm(system, user):
    req = urllib.request.Request(
        ENV["LLM_BASE_URL"].strip() + "/chat/completions",
        data=json.dumps(
            {
                "model": MODEL,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"},
                "temperature": 0.3,
            }
        ).encode(),
        headers={"Authorization": f"Bearer {ENV['LLM_API_KEY'].strip()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        body = json.load(r)
    return body["choices"][0]["message"]["content"], body["usage"]


def answer_id(url):
    m = re.search(r"answer/(\d+)", url)
    return m.group(1) if m else None


# 1. 选问题
if len(sys.argv) > 1:
    question_url, title = sys.argv[1], None
else:
    hot = zhihu("/api/v1/content/hot_list", Limit=30)["Items"]
    first = next(it for it in hot if "/question/" in it["Url"])
    question_url, title = first["Url"].split("?")[0], first["Title"]
print("问题:", title, question_url)

# 2. 取回答（最多 2 页，每页 50）
answers, offset = [], 0
for _ in range(2):
    data = zhihu("/api/v1/content/question_answers", QuestionUrl=question_url, Offset=offset, Limit=50)
    answers += data["Items"]
    paging = data["Paging"]
    if paging.get("IsEnd") or "NextOffset" not in paging:
        break
    offset = paging["NextOffset"]
print(f"问题回答接口: {len(answers)} 条, 总数 {paging.get('Totals')}")

# 3. 知乎搜索补赞同数和作者
votes = {}
if title:
    for it in zhihu("/api/v1/content/zhihu_search", Query=title, Count=10)["Items"]:
        aid = answer_id(it["Url"])
        if aid:
            votes[aid] = (it["VoteUpCount"], it["AuthorName"])
matched = sum(1 for a in answers if answer_id(a["Url"]) in votes)
print(f"知乎搜索补到赞同数: {matched} 条")

# 4. 编号
items = []
for a in answers:
    summary = a["Summary"].strip()
    if len(summary) < 15:
        continue
    vote, author = votes.get(answer_id(a["Url"]), (None, None))
    items.append({"id": f"A{len(items) + 1}", "url": a["Url"], "summary": summary, "vote": vote, "author": author})
ids = {it["id"] for it in items}
lines = "\n".join(
    f"[{it['id']}]{' 赞同' + str(it['vote']) if it['vote'] is not None else ''} {it['summary']}"
    for it in items
)

SYSTEM = """你是知乎讨论分析师。根据给定问题下的回答摘要，梳理讨论的立场结构。
只依据给出的回答，不要引入外部观点。每个论据、共识都必须用 refs 引用回答编号（如 "A3"），只能用给定编号。
输出 JSON：
{
  "one_line": "一句话说清这个问题本质在争什么",
  "camps": [{"name": "阵营名(≤6字)", "claim": "核心主张一句话", "arguments": [{"point": "论据", "refs": ["A1"]}], "members": ["属于该阵营的全部回答编号"]}],
  "disagreements": [{"topic": "分歧点", "type": "事实分歧|价值分歧|定义分歧", "sides": {"阵营名": "该阵营的看法"}}],
  "consensus": [{"point": "各方都认同的", "refs": ["A1"]}],
  "blind_spots": ["回答里还没人讨论、但值得讨论的角度"]
}
阵营 2-5 个；与主题无关或纯情绪的回答可以不归入任何阵营。"""

user = f"问题：{title or question_url}\n\n回答（共 {len(items)} 条）：\n{lines}"
t0 = time.time()
raw, usage = llm(SYSTEM, user)
elapsed = time.time() - t0
result = json.loads(raw)

# 5. 校验引用
bad = []
for camp in result["camps"]:
    for arg in camp["arguments"]:
        bad += [r for r in arg["refs"] if r not in ids]
    bad += [r for r in camp.get("members", []) if r not in ids]
for c in result["consensus"]:
    bad += [r for r in c["refs"] if r not in ids]

out = ROOT / "scripts" / "out"
out.mkdir(exist_ok=True)
(out / "last_analysis.json").write_text(
    json.dumps({"question": question_url, "title": title, "items": items, "result": result}, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

# 6. 打印
print(f"\nLLM 耗时 {elapsed:.1f}s，tokens 输入 {usage['prompt_tokens']} / 输出 {usage['completion_tokens']}")
print(f"无效引用: {bad or '无'}")
covered = {m for c in result["camps"] for m in c.get("members", [])}
print(f"归入阵营的回答: {len(covered & ids)}/{len(items)}")
print("\n【本质】", result["one_line"])
for camp in result["camps"]:
    print(f"\n■ {camp['name']}（{len(camp.get('members', []))} 条）：{camp['claim']}")
    for arg in camp["arguments"]:
        print(f"   - {arg['point']} {arg['refs']}")
print("\n【分歧】")
for d in result["disagreements"]:
    print(f"   [{d['type']}] {d['topic']}")
    for k, v in d["sides"].items():
        print(f"       {k}: {v}")
print("\n【共识】")
for c in result["consensus"]:
    print(f"   - {c['point']} {c['refs']}")
print("\n【盲区】")
for b in result["blind_spots"]:
    print(f"   - {b}")
