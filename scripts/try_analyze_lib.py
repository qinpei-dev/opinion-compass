"""try_analyze.py 里的公共函数，供 batch_analyze.py 复用。"""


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



def zhida(prompt):
    """知乎直答：POST /v1/chat/completions，返回完整响应体。"""
    req = urllib.request.Request(
        f"{ZHIHU}/v1/chat/completions",
        data=json.dumps(
            {"model": "zhida-thinking-1p5", "messages": [{"role": "user", "content": prompt}], "stream": False}
        ).encode(),
        headers={
            "Authorization": f"Bearer {ENV['ZHIHU_ACCESS_SECRET'].strip()}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)
