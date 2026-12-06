"""开赛前接口连通性测试：额度、热榜、知乎搜索、问题回答各调一次。不打印密钥。"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
BASE = "https://developer.zhihu.com"

secret = next(
    line.split("=", 1)[1].strip()
    for line in ENV.read_text(encoding="utf-8").splitlines()
    if line.startswith("ZHIHU_ACCESS_SECRET=")
)


def get(path, **params):
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}" if params else f"{BASE}{path}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {secret}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


print("== quota")
q = get("/api/v1/quota")
print(q["Code"], q["Message"])
for item in q.get("Data") or []:
    print(f"  {item['APIName']}: 剩余 {item['RemainingQuota']}/{item['TotalQuota']}")

print("== hot_list")
h = get("/api/v1/content/hot_list", Limit=5)
print(h["Code"], h["Message"])
items = h["Data"]["Items"]
for it in items:
    print("  ", it["Title"], it["Url"])

question_url = next(it["Url"] for it in items if "/question/" in it["Url"])

print("== zhihu_search")
s = get("/api/v1/content/zhihu_search", Query=items[0]["Title"], Count=5, SortBy="VoteUpCount:desc")
print(s["Code"], s["Message"])
for it in s["Data"]["Items"]:
    print(f"  [{it['ContentType']}] 赞{it['VoteUpCount']} {it['AuthorName']}: {it['ContentText'][:40]}")

print("== question_answers", question_url)
a = get("/api/v1/content/question_answers", QuestionUrl=question_url, Limit=10)
print(a["Code"], a["Message"])
data = a["Data"]
print("  paging:", data.get("Paging"))
for it in data["Items"][:5]:
    print(f"  {it['Url']}  {len(it['Summary'])}字: {it['Summary'][:50]}")
