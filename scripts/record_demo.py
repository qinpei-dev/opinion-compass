"""用 Playwright 录演示视频。python -X utf8 scripts/record_demo.py <站点URL> <问题ID>"""

import shutil
import time
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
TMP = ROOT / "scripts" / "out" / "video"
SITE, QID = sys.argv[1], sys.argv[2]
W, H = 1280, 720

OVERLAY = """
(() => {
  if (window.__demo) return; window.__demo = 1;
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:9999;left:0;top:0;width:22px;height:22px;pointer-events:none;transition:transform .05s';
  c.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M3 2l7 19 2.5-8L21 10z" fill="#111" stroke="#fff" stroke-width="1.5"/></svg>';
  document.addEventListener('mousemove', e => c.style.transform = `translate(${e.clientX-3}px,${e.clientY-2}px)`);
  const cap = document.createElement('div');
  cap.id = '__cap';
  cap.style.cssText = 'position:fixed;z-index:9998;left:50%;bottom:28px;transform:translateX(-50%);background:rgba(20,24,32,.88);color:#fff;font:600 20px/1.5 "Microsoft YaHei",sans-serif;padding:10px 22px;border-radius:12px;max-width:80%;text-align:center;pointer-events:none;transition:opacity .3s;opacity:0';
  document.addEventListener('DOMContentLoaded', () => { document.body.append(c, cap); });
  if (document.body) document.body.append(c, cap);
})();
"""


def cap(page, text, wait=2200):
    page.evaluate("t => { const c = document.getElementById('__cap'); c.textContent = t; c.style.opacity = t ? 1 : 0; }", text)
    page.wait_for_timeout(wait)


def glide(page, x, y, steps=25):
    page.mouse.move(x, y, steps=steps)


def scroll(page, dy, steps=12, pause=60):
    for _ in range(steps):
        page.mouse.wheel(0, dy / steps)
        page.wait_for_timeout(pause)


shutil.rmtree(TMP, ignore_errors=True)
with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(
        viewport={"width": W, "height": H},
        device_scale_factor=2,
        record_video_dir=str(TMP),
        record_video_size={"width": W, "height": H},
        locale="zh-CN",
    )
    ctx.add_init_script(OVERLAY)
    page = ctx.new_page()
    T_START = time.time()
    page.goto(SITE)
    page.wait_for_selector(".qcard")
    page.mouse.move(640, 300)
    cap(page, "观点罗盘：AI 读完知乎热门问题下的上百条回答，画出这场讨论的观点地图", 3500)
    T0 = T_START
    page.locator("#picks a").first.wait_for(timeout=20000)
    page.evaluate("document.getElementById('live').scrollIntoView({behavior:'smooth', block:'center'})")
    page.wait_for_timeout(1200)
    cap(page, "任意知乎问题都能现场分析：粘贴链接、输入关键词，或点一个今日热榜", 3500)
    pick = page.locator("#picks a").first
    pb = pick.bounding_box()
    glide(page, pb["x"] + 40, pb["y"] + pb["height"] / 2)
    page.wait_for_timeout(500)
    pick.click()
    page.wait_for_selector(".prog")
    cap(page, "现场读取回答 → 大模型梳理立场 → 校验出处 → 知乎直答核查", 6000)
    cut_a = time.time() - T0
    page.wait_for_selector(".essence", timeout=240000)
    cut_b = time.time() - T0 - 0.5
    cap(page, "约 1 分钟生成观点罗盘（等待部分已快进）", 3500)
    page.wait_for_selector(".facts", timeout=240000)
    page.evaluate("document.querySelector('.facts').scrollIntoView({behavior:'smooth', block:'center'})")
    page.wait_for_timeout(1200)
    cap(page, "随后知乎直答完成事实核查，结果缓存，再打开秒开", 3500)
    page.goto(SITE)
    page.wait_for_selector(".qcard")
    cap(page, "首页还预置了今日热榜上的争议问题，彩色条是立场分布", 2500)
    scroll(page, 900)
    page.wait_for_timeout(800)
    card = page.locator(f'a[href="#/q/{QID}"]')
    card.scroll_into_view_if_needed()
    box = card.bounding_box()
    glide(page, box["x"] + box["width"] / 2, box["y"] + 30)
    page.wait_for_timeout(600)
    card.click()
    page.wait_for_selector(".essence")
    cap(page, "点进一个问题：先用一句话说清它本质在争什么", 3500)

    scroll(page, 330)
    cap(page, "立场罗盘：这场讨论分成几派，各占多少", 3000)
    legend = page.locator(".legend a").first.bounding_box()
    glide(page, legend["x"] + 120, legend["y"] + 15)
    page.wait_for_timeout(800)

    camp = page.locator("#camp-0")
    page.evaluate("document.getElementById('camp-0').scrollIntoView({behavior:'smooth', block:'start'})")
    page.wait_for_timeout(1200)
    cap(page, "每一派的主张和论据，后面的角标是回答编号", 3000)
    ref = camp.locator(".ref").first
    rb = ref.bounding_box()
    glide(page, rb["x"] + rb["width"] / 2, rb["y"] + rb["height"] / 2)
    cap(page, "悬停预览原回答摘要——每条观点都有出处，AI 编不出不存在的回答", 3800)
    glide(page, 1180, 400, 10)
    cap(page, "", 300)

    scroll(page, 900, steps=24, pause=70)
    page.evaluate("document.querySelector('.two').scrollIntoView({behavior:'smooth', block:'start'})")
    page.wait_for_timeout(1200)
    cap(page, "真正的分歧：区分事实分歧、价值分歧、定义分歧", 3500)
    cap(page, "右边是各派其实都同意的共识，和还没人讨论的盲区", 3500)
    go = page.locator(".blind .go").first
    gb = go.bounding_box()
    glide(page, gb["x"] + gb["width"] / 2, gb["y"] + gb["height"] / 2)
    cap(page, "看到盲区？一键去知乎补写这个角度，把讨论引回社区", 3200)

    page.evaluate("document.querySelector('.facts').scrollIntoView({behavior:'smooth', block:'center'})")
    page.wait_for_timeout(1200)
    fb = page.locator(".facts .fact").first.bounding_box()
    glide(page, fb["x"] + fb["width"] / 2, fb["y"] + 40)
    cap(page, "事实分歧交给知乎直答检索核查：哪些已有定论、哪些还不能确认，都注明出处", 4200)

    page.evaluate("document.querySelector('.srcs').scrollIntoView({behavior:'smooth', block:'center'})")
    page.wait_for_timeout(1000)
    sb = page.locator(".srcs summary").bounding_box()
    glide(page, sb["x"] + 60, sb["y"] + sb["height"] / 2)
    page.locator(".srcs summary").click()
    page.wait_for_timeout(600)
    scroll(page, 300)
    cap(page, "底部列出全部被分析的回答，可逐条核对", 3000)

    page.evaluate("document.getElementById('camp-0').scrollIntoView({behavior:'smooth', block:'start'})")
    page.wait_for_timeout(1300)
    ref = page.locator("#camp-0 .ref").first
    rb = ref.bounding_box()
    glide(page, rb["x"] + rb["width"] / 2, rb["y"] + rb["height"] / 2)
    cap(page, "点击角标，就在新标签页打开这条知乎原回答，回到社区读全文", 3800)
    with ctx.expect_page() as pop:
        ref.click()
    pop.value.close()
    page.wait_for_timeout(800)
    cap(page, "观点罗盘 · 看懂知乎热榜上在吵什么", 3000)
    main_path = Path(page.video.path())
    ctx.close()
    browser.close()

shutil.copy(main_path, TMP / "main.webm")
# 剪掉等待大模型的那段
vf = f"select='not(between(t,{cut_a:.2f},{cut_b:.2f}))',setpts=N/FRAME_RATE/TB,scale=1920:1080:flags=lanczos,format=yuv420p"
print("cut", round(cut_a, 1), round(cut_b, 1))
subprocess.run(
    ["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "main.webm"), "-vf", vf,
     "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-movflags", "+faststart", str(ROOT / "观点罗盘-演示.mp4")],
    check=True,
)
print("done")
