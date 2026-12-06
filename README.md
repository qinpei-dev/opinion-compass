# 观点罗盘

> 热榜上吵成一团？AI 帮你读完全部回答，画出这场讨论的观点地图。

知乎黑客松 S3 · 湾区共创季参赛作品（赛道：社区 × 知识发现）。

**在线体验**：https://qinpei-dev.github.io/opinion-compass/　·　**AI Works 版**：https://nzlj331q9vb0.aiworks.site/　·　**演示视频**：https://qinpei-dev.github.io/opinion-compass/demo.mp4

观点罗盘读完一个知乎热门问题下的上百条回答，告诉你：这里分成了哪几派、各派凭什么、真正的分歧在哪（事实 / 价值 / 定义）、大家其实同意什么、还有什么角度没人说；事实分歧再交给知乎直答检索核实。每条结论都标注回答编号，点一下就能打开知乎原回答。

![截图](docs/cover.png)

## 结构

```
docs/                 静态站点（GitHub Pages 直接托管）
  index.html          首页 + 分析页，原生 JS，无构建
  data/index.json     首页列表
  data/<问题ID>.json  每个问题的分析结果（回答摘要 + 立场结构）
scripts/
  batch_analyze.py    拉热榜、取回答、调用大模型分析、校验引用、写 JSON
  fact_check.py       用知乎直答核查事实分歧，写回 facts 字段
  build_index.py      汇总首页列表
  try_analyze_lib.py  知乎开放平台 / 大模型调用封装
  quota.py            查看接口剩余额度
  pack.py             打 AI Works 部署包
server/server.mjs     实时分析服务（纯 Node，长轮询 /api/job），托管 docs/
  api_smoke.py, try_analyze.py   开赛前的接口连通性测试
产品说明计划书.md
```

## 本地运行

```bash
# 需要 .env：ZHIHU_ACCESS_SECRET、LLM_BASE_URL、LLM_API_KEY（不入库）
python -X utf8 scripts/batch_analyze.py hot
python -X utf8 scripts/batch_analyze.py run https://www.zhihu.com/question/<id> ...
python -X utf8 scripts/fact_check.py
python -X utf8 scripts/build_index.py
python -m http.server -d docs 8000
```

## 数据与可信度

- 数据只来自知乎开放平台：热榜、问题回答（摘要）、知乎搜索、知乎直答（事实核查）。
- 大模型输出的每个引用编号都会在写入前校验，不存在的编号会被删除，没有出处的论据不展示。
- 分析基于回答摘要而非全文，结论仅供导读，请以原回答为准。
