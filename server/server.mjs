// 观点罗盘实时分析服务：托管 docs/ 静态页 + /api/*。纯 Node，无依赖。
// 需要密钥 ZHIHU_ACCESS_SECRET、LLM_BASE_URL、LLM_API_KEY（环境变量或 .env，不入库）
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const STATIC = fs.existsSync(path.join(HERE, "docs")) ? path.join(HERE, "docs") : path.join(HERE, "..", "docs");
const CACHE = path.join(HERE, "cache");
fs.mkdirSync(CACHE, { recursive: true });
// 密钥优先读环境变量；本地开发时回退到同目录或上级目录的 .env
const envFile = [path.join(HERE, ".env"), path.join(HERE, "..", ".env")].find((f) => fs.existsSync(f));
const ENV = {
  ...(envFile
    ? Object.fromEntries(fs.readFileSync(envFile, "utf8").split("\n").filter((l) => l.includes("=")).map((l) => {
        const i = l.indexOf("=");
        return [l.slice(0, i).trim(), l.slice(i + 1).trim()];
      }))
    : {}),
  ...Object.fromEntries(["ZHIHU_ACCESS_SECRET", "LLM_BASE_URL", "LLM_API_KEY"].filter((k) => process.env[k]).map((k) => [k, process.env[k]])),
};
const ZHIHU = "https://developer.zhihu.com";
const MODEL = "deepseek-flash";
const DAILY_LIMIT = 40; // 问题回答接口 100 次/天，每次分析 2 次
const PORT = process.env.PORT || 3000;

const SYSTEM = `你是知乎讨论分析师。根据给定问题下的回答摘要，梳理讨论的立场结构。
只依据给出的回答，不要引入外部观点。每个论据、共识都必须用 refs 引用回答编号（如 "A3"），只能用给定编号。
输出 JSON：
{
  "one_line": "一句话说清这个问题本质在争什么",
  "camps": [{"name": "阵营名(≤6字)", "claim": "核心主张一句话", "arguments": [{"point": "论据", "refs": ["A1"]}], "members": ["属于该阵营的全部回答编号"]}],
  "disagreements": [{"topic": "分歧点", "type": "事实分歧|价值分歧|定义分歧", "sides": {"阵营名": "该阵营的看法"}}],
  "consensus": [{"point": "各方都认同的", "refs": ["A1"]}],
  "blind_spots": ["回答里还没人讨论、但值得讨论的角度"]
}
阵营 2-5 个；与主题无关或纯情绪的回答可以不归入任何阵营。`;

const FACT_PROMPT = (title, oneLine, topics) => `你是事实核查助手。知乎问题「${title}」下的讨论，本质在争：${oneLine}
讨论中的分歧点：
${topics}

请检索可靠资料，挑 2–3 个最影响判断的**事实问题**逐条核查（价值观问题不要核查）。
只输出 JSON，不要任何其他文字：
{"items": [{"question": "需要核实的事实（≤30字）", "finding": "目前能确认的情况（≤110字），说清哪些已有定论、哪些还不能确认", "sources": ["出处名称，如 NTSB 年度报告、新华社"]}]}`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const zhHeaders = () => ({
  Authorization: `Bearer ${ENV.ZHIHU_ACCESS_SECRET}`,
  "X-Request-Timestamp": String(Math.floor(Date.now() / 1000)),
  "Content-Type": "application/json",
});

async function zhihu(p, params) {
  const r = await fetch(`${ZHIHU}${p}?${new URLSearchParams(params)}`, { headers: zhHeaders() });
  const body = await r.json();
  if (body.Code !== 0) throw new Error(`${p}: ${body.Code} ${body.Message}`);
  return body.Data;
}

async function llm(system, user) {
  const r = await fetch(`${ENV.LLM_BASE_URL}/chat/completions`, {
    method: "POST",
    headers: { Authorization: `Bearer ${ENV.LLM_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: MODEL,
      messages: [{ role: "system", content: system }, { role: "user", content: user }],
      response_format: { type: "json_object" },
      temperature: 0.3,
    }),
  });
  const body = await r.json();
  return JSON.parse(body.choices[0].message.content);
}

async function zhida(prompt) {
  const r = await fetch(`${ZHIHU}/v1/chat/completions`, {
    method: "POST",
    headers: zhHeaders(),
    body: JSON.stringify({ model: "zhida-thinking-1p5", messages: [{ role: "user", content: prompt }], stream: false }),
  });
  const body = await r.json();
  return { model: body.model, text: body.choices[0].message.content };
}

const answerId = (u) => (u.match(/answer\/(\d+)/) || [])[1];
const cleanTitle = (t) => t.replace(/\s*-\s*知乎$/, "");

// ---------- 缓存 ----------
function readDoc(qid) {
  for (const dir of [CACHE, path.join(STATIC, "data")]) {
    const f = path.join(dir, `${qid}.json`);
    if (fs.existsSync(f)) return JSON.parse(fs.readFileSync(f, "utf8"));
  }
  return null;
}
const saveDoc = (doc) => fs.writeFileSync(path.join(CACHE, `${doc.id}.json`), JSON.stringify(doc));

let hotCache = { at: 0, items: [] };
async function hot() {
  if (Date.now() - hotCache.at > 30 * 60e3) {
    const items = (await zhihu("/api/v1/content/hot_list", { Limit: 30 })).Items;
    hotCache = {
      at: Date.now(),
      items: items
        .map((it) => ({ id: (it.Url.match(/question\/(\d+)/) || [])[1], title: it.Title }))
        .filter((x) => x.id)
        .map((x) => ({ ...x, done: !!readDoc(x.id) })),
    };
  }
  return hotCache.items.map((x) => ({ ...x, done: !!readDoc(x.id) }));
}

async function search(q) {
  const items = (await zhihu("/api/v1/content/zhihu_search", { Query: q, Count: 20 })).Items;
  const qs = new Map();
  for (const it of items) {
    const id = (it.Url.match(/question\/(\d+)/) || [])[1];
    if (!id) continue;
    const e = qs.get(id) || { id, title: cleanTitle(it.Title), hits: 0, done: !!readDoc(id) };
    e.hits++;
    qs.set(id, e);
  }
  return [...qs.values()];
}

// ---------- 分析 ----------
const day = { date: "", count: 0 };
const running = new Map(); // qid -> Promise，同一问题并发请求只跑一次

async function analyze(qid, title, emit) {
  const url = `https://www.zhihu.com/question/${qid}`;
  emit({ step: "answers", msg: "读取问题下的回答" });
  let answers = [], offset = 0, paging = {};
  for (let i = 0; i < 2; i++) {
    const d = await zhihu("/api/v1/content/question_answers", { QuestionUrl: url, Offset: offset, Limit: 50 });
    answers.push(...d.Items);
    paging = d.Paging;
    if (paging.IsEnd || paging.NextOffset == null) break;
    offset = paging.NextOffset;
    await sleep(1200);
  }
  if (!answers.length) throw new Error("这个问题下还没有可分析的回答");

  if (!title) {
    // 接口不返回问题标题：用第一条回答的开头去知乎搜索，找回所属问题的标题
    const hit = (await zhihu("/api/v1/content/zhihu_search", { Query: answers[0].Summary.slice(0, 40), Count: 10 })).Items
      .find((it) => it.Url.includes(`question/${qid}`));
    title = hit ? cleanTitle(hit.Title) : `知乎问题 ${qid}`;
  }
  emit({ step: "title", title });

  const votes = {};
  for (const it of (await zhihu("/api/v1/content/zhihu_search", { Query: title, Count: 10 })).Items) {
    const aid = answerId(it.Url);
    if (aid) votes[aid] = [Number(it.VoteUpCount), it.AuthorName];
  }
  const items = [], seen = new Set();
  for (const a of answers) {
    const summary = a.Summary.trim(), aid = answerId(a.Url);
    if (summary.length < 15 || seen.has(aid)) continue;
    seen.add(aid);
    const [vote, author] = votes[aid] || [null, null];
    items.push({ id: `A${items.length + 1}`, url: a.Url, summary, vote, author });
  }
  emit({ step: "llm", msg: `大模型梳理 ${items.length} 条回答的立场`, n: items.length });
  const lines = items.map((it) => `[${it.id}]${it.vote != null ? ` 赞同${it.vote}` : ""} ${it.summary}`).join("\n");
  const result = await llm(SYSTEM, `问题：${title}\n\n回答（共 ${items.length} 条）：\n${lines}`);

  emit({ step: "verify", msg: "逐条校验出处编号" });
  const ids = new Set(items.map((it) => it.id));
  const keep = (refs) => (refs || []).filter((r) => ids.has(r));
  for (const c of result.camps) {
    c.members = keep(c.members);
    for (const a of c.arguments) a.refs = keep(a.refs);
    c.arguments = c.arguments.filter((a) => a.refs.length);
  }
  result.consensus = result.consensus.map((c) => ({ ...c, refs: keep(c.refs) })).filter((c) => c.refs.length);

  const now = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 16).replace("T", " ");
  const doc = { id: qid, question: url, title, analyzed_at: now, total_answers: paging.Totals, items, result, live: true };
  saveDoc(doc);
  emit({ step: "result", doc });

  emit({ step: "facts", msg: "知乎直答核查事实分歧" });
  const dis = result.disagreements.filter((d) => d.type === "事实分歧");
  const topics = (dis.length ? dis : result.disagreements)
    .map((d) => `- [${d.type}] ${d.topic}：` + Object.entries(d.sides).map(([k, v]) => `${k}认为${v}`).join("；"))
    .join("\n");
  const zd = await zhida(FACT_PROMPT(title, result.one_line, topics));
  doc.facts = { model: zd.model, at: now, items: JSON.parse(zd.text.match(/\{[\s\S]*\}/)[0]).items };
  saveDoc(doc);
  emit({ step: "done", facts: doc.facts });
}

async function handleAnalyze(req, res, q) {
  res.writeHead(200, { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-cache", ...CORS });
  const emit = (o) => res.write(JSON.stringify(o) + "\n");
  const qid = (String(q.get("q") || "").match(/question\/(\d+)/) || String(q.get("q") || "").match(/^(\d{6,})$/) || [])[1];
  if (!qid) return res.end(JSON.stringify({ step: "error", msg: "请输入知乎问题链接，形如 zhihu.com/question/123…" }) + "\n");
  const cached = readDoc(qid);
  if (cached) {
    emit({ step: "result", doc: cached, cached: true });
    return res.end(JSON.stringify({ step: "done", facts: cached.facts }) + "\n");
  }
  const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
  if (day.date !== today) Object.assign(day, { date: today, count: 0 });
  if (!running.has(qid)) {
    if (day.count >= DAILY_LIMIT)
      return res.end(JSON.stringify({ step: "error", msg: "今天的实时分析额度已用完，明天再来，或先看已分析的热榜问题" }) + "\n");
    day.count++;
    const events = [];
    const subs = new Set();
    const p = analyze(qid, q.get("title") || "", (o) => { events.push(o); subs.forEach((f) => f(o)); })
      .catch((e) => { const o = { step: "error", msg: `分析失败：${e.message}` }; events.push(o); subs.forEach((f) => f(o)); })
      .finally(() => running.delete(qid));
    running.set(qid, { events, subs, p });
  }
  const job = running.get(qid);
  job.events.forEach(emit);
  job.subs.add(emit);
  await job.p;
  job.subs.delete(emit);
  res.end();
}

// ---------- HTTP ----------
const CORS = { "Access-Control-Allow-Origin": "*" };
const TYPES = { ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".mp4": "video/mp4", ".js": "text/javascript" };
const json = (res, code, o) => { res.writeHead(code, { "Content-Type": TYPES[".json"], ...CORS }); res.end(JSON.stringify(o)); };

http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x");
  try {
    if (u.pathname === "/api/health") return json(res, 200, { ok: true, left: DAILY_LIMIT - (day.date ? day.count : 0) });
    if (u.pathname === "/api/hot") return json(res, 200, await hot());
    if (u.pathname === "/api/search") return json(res, 200, await search(String(u.searchParams.get("q") || "").slice(0, 60)));
    if (u.pathname === "/api/doc") {
      const d = readDoc(String(u.searchParams.get("id") || "").replace(/\D/g, ""));
      return d ? json(res, 200, d) : json(res, 404, { msg: "not found" });
    }
    if (u.pathname === "/api/analyze") return await handleAnalyze(req, res, u.searchParams);
  } catch (e) {
    return json(res, 500, { msg: e.message });
  }
  // 静态文件
  let f = path.normalize(path.join(STATIC, decodeURIComponent(u.pathname)));
  if (!f.startsWith(STATIC)) return json(res, 403, {});
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!fs.existsSync(f)) return json(res, 404, { msg: "not found" });
  res.writeHead(200, { "Content-Type": TYPES[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
}).listen(PORT, () => console.log(`观点罗盘 listening on :${PORT}`));
