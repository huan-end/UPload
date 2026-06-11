#!/usr/bin/env python3
"""
MultiPost UI 自动发布 —— v15 精准蓝色按钮版
=============================================
完整流程，重点修复第6步（发布按钮检测）：
  - 底部按钮有两类：【返回】←  和  蓝色发布 →
  - 蓝色发布按钮特征：很宽(200-500px)、在页面最底部、蓝色背景
  - 排除：透明的"其他0/5"、左侧的返回按钮
"""

import sys, asyncio, json
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from playwright.async_api import async_playwright
from pathlib import Path

CDP_URL = "http://localhost:9222"
DATA_DIR = Path(__file__).parent / ".multipost_data"

TITLE = "代码里的夏日诗行"
CONTENT = """夏天到了，码代码的日子也变得燥热起来。

但每当空调开足、咖啡续杯，灵感就会悄悄降临。

今天分享一段关于编程的小思考：

写代码和写诗其实很像——
每一行都要恰到好处，
多一行则冗余，少一行则不完整。

一个好的函数，就像一首精炼的俳句，
读完让人会心一笑。

你们觉得呢？欢迎在评论区聊聊 🍉

#程序员 #夏日 #编程思考"""


async def ss(page, name):
    p = DATA_DIR / f"v15_{name}.png"
    await page.screenshot(path=str(p))
    print(f"  [截图] {p.name}")


async def main():
    print("=" * 60)
    print("v15 —— 精准蓝色按钮自动发布")
    print("=" * 60)
    DATA_DIR.mkdir(exist_ok=True)

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(CDP_URL)
    ctx = browser.contexts[0]

    # ===== [1] 打开页面 =====
    print("\n[1] 打开发布页...")
    page = await ctx.new_page()
    await page.goto("https://multipost.app/dashboard/publish/dynamic",
                    wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(5)

    for s in ['button:has-text("取消")', 'button:has-text("不再提示")', '[aria-label="Close"]']:
        try:
            el = page.locator(s).first
            if await el.count() and await el.is_visible(): await el.click(); await asyncio.sleep(0.3)
        except: pass
    await ss(page, "01_start")

    # ===== [2] 填标题 =====
    print("\n[2] 标题...")
    el = page.locator('input[placeholder*="标题"], input[type="text"]').first
    if await el.count() and await el.is_visible():
        await el.click(); await el.fill(TITLE)
        print(f"  OK: {TITLE}")
    else:
        print("  ! 标题框未找到")
    await asyncio.sleep(0.5)

    # ===== [3] 填正文 =====
    print("\n[3] 正文...")
    ta = page.locator('textarea').first
    if not (await ta.count() and await ta.is_visible()):
        ta = page.locator('[contenteditable="true"]').first
    if await ta.count() and await ta.is_visible():
        await ta.click(); await ta.fill(CONTENT)
        print(f"  OK: {len(CONTENT)}字")
    else:
        await page.evaluate("""t => { const e=document.querySelector('textarea')||document.querySelector('[contenteditable=true]');
            if(e){e.focus();document.execCommand('selectAll');document.execCommand('insertText',false,t)} }""", CONTENT)
        print(f"  OK(JS)")
    await asyncio.sleep(1); await ss(page, "02_filled")

    # ===== [4] 下一步 → Step3 =====
    print("\n[4] 进 Step3...")
    await page.evaluate("""()=>{const b=[...document.querySelectorAll('button')]
        .filter(x=>{const r=x.getBoundingClientRect();return r.width>80&&r.height>30&&r.y>innerHeight*.6})
        .sort((a,b)=>b.getBoundingClientRect().y-a.getBoundingClientRect().y);
        if(b.length){b[0].scrollIntoView({block:'center'});setTimeout(()=>b[0].click(),500)} }""")
    await asyncio.sleep(5); await ss(page, "03_step3")

    # ===== [5] 自动发布 =====
    print("\n[5] 自动发布...")
    sw = page.locator('input[role="switch"]').first
    if await sw.count():
        chk = await sw.is_checked()
        if chk: print(f"  已是ON")
        else: await sw.click(force=True); print(f"  已开")
        print(f"  确认: {'ON' if await sw.is_checked() else 'OFF'}")
    else: print("  !switch未找到")
    await asyncio.sleep(1); await ss(page, "04_autopub")

    # ===== [6] 勾选哔哩哔哩 =====
    print("\n[6] 哔哩哔哩...")
    # 检测所有checkbox
    cbs = await page.evaluate("""()=>{
        const swEl=document.querySelector('input[role="switch"]');
        return [...document.querySelectorAll('input[type="checkbox"]')]
            .filter(c=>{const r=c.getBoundingClientRect();return c!==swEl&&r.width>0&&r.y>250})
            .map((c,i)=>{let lbl='',p=c.parentElement;
                for(let j=0;j<10&&p;j++){const t=p.textContent?.trim();if(t&&t.length<=20)lbl=t;if(lbl)break;p=p.parentElement}
                const r=c.getBoundingClientRect();return{i,cx:Math.round(r.x+r.width/2),cy:Math.round(r.y+r.height/2),checked:c.checked,label:lbl?.substring(0,20)||''};
            })
    }""")

    bl_item = None
    print(f"  平台({len(cbs)}):")
    for c in cbs:
        m = "[X]" if c['checked'] else "[ ]"
        h = " <--" if '哔哩' in c['label'] else ""
        print(f"    {m} @{c['cx']},{c['cy']} '{c['label']}'{h}")
        if '哔哩' in c['label']: bl_item = c

    if bl_item:
        if bl_item['checked']:
            print(f"  B站已勾选")
        else:
            print(f"  点击B站 @({bl_item['cx']},{bl_item['cy']})")
            await page.mouse.click(bl_item['cx'], bl_item['cy'])
            await asyncio.sleep(0.8)
            # 验证
            v = await page.evaluate(f"""()=>{{
                const sw=document.querySelector('input[role="switch"]');
                const cbs=[...document.querySelectorAll('input[type="checkbox"]')].filter(c=>c!==sw);
                for(const c of cbs){{
                    let lbl='',p=c.parentElement;
                    for(let j=0;j<8&&p;j++){{const t=p.textContent?.trim();if(t&&t.length<=20)lbl=t;if(lbl)break;p=p.parentElement}}
                    if(lbl.includes('哔哩')) return c.checked;
                }}return false;
            }}""")
            print(f"  验证: {'OK' if v else 'FAIL'}")
            if not v:
                print(f"  重试force-click...")
                cb2 = page.locator('text="哔哩哔哩"').locator('..').locator('input[type="checkbox"]').first
                if await cb2.count(): await cb2.click(force=True, timeout=3000)
    else:
        print("  ! 未找到B站")
    await asyncio.sleep(1); await ss(page, "05_bilibili")

    # ===== [7] 点击蓝色发布按钮 ★关键★ =====
    print("\n[7] 找蓝色发布按钮...")

    # ★ 策略：找页面底部最右侧、背景为蓝色的按钮 ★
    pub = await page.evaluate("""()=>{
        const btns = [...document.querySelectorAll('button')];
        const candidates = [];

        for (const b of btns) {
            const r = b.getBoundingClientRect();
            if (r.width < 80 || r.height < 30) continue;
            if (r.y < innerHeight * 0.68) continue;  // 必须在底部2/3以下

            const cs = window.getComputedStyle(b);
            const bg = cs.backgroundColor;

            // 检查是否是实色按钮（非透明/非黑/非白）= 蓝色
            const isBlue = bg.includes('rgb(')
                        && !bg.includes('rgba(0, 0, 0, 0)')   // 不是透明
                        && !bg.includes('rgb(0, 0, 0)')        // 不是黑
                        && !bg.includes('rgb(255, 255, 255');  // 不是白

            const txt = (b.textContent || '').trim().length;
            const hasSvg = b.innerHTML.includes('<svg');

            candidates.push({
                x: Math.round(r.x), y: Math.round(r.y),
                w: Math.round(r.width), h: Math.round(r.height),
                cx: Math.round(r.x+r.width/2), cy: Math.round(r.y+r.height/2),
                isBlue, hasSvg, txtLen: txt,
                bg: bg.substring(0,25),
                text: (b.textContent||'').trim().substring(0,20),
                cls: (b.className||'').substring(0,30),
            });
        }

        // 优先级：蓝色 + SVG + 底部 + 宽
        const blue = candidates.filter(c => c.isBlue);
        const blueSvg = blue.filter(c => c.hasSvg);
        const blueSvgWide = blueSvg.filter(c => c.w > 150);

        let pick = blueSvgWide.sort((a,b)=>b.y-a.y)[0]   // 最靠下
                || blueSvg.sort((a,b)=>b.y-a.y)[0]
                || blue.sort((a,b)=>b.y-a.y)[0]
                || candidates.sort((a,b)=>b.y-a.y)[0];   // fallback

        if (pick) {
            // 保存选中按钮的坐标，返回给Python端去点击
            pick.method = (blueSvgWide.length ? 'blueSvgWide' : blueSvg.length ? 'blueSvg' : blue.length ? 'blue' : 'fallback');
            return {ok:true, ...pick, allCandidates: candidates};
        }
        return {ok:false, allCandidates: candidates};
    }""")

    print(f"  候选按钮 ({len(pub.get('allCandidates',[]))}个底部按钮):")
    for c in pub.get('allCandidates', []):
        bmark = "★蓝" if c['isBlue'] else "  "
        svgmark = "+SVG" if c['hasSvg'] else "    "
        print(f"    {bmark}{svgmark} @({c['x']},{c['y']}) {c['w']}x{c['h']} "
              f"[{c['bg'][:16]}] txt({c['txtLen']})='{c['text']}' cls='{c['cls']}'")

    if pub.get('ok'):
        cx, cy = pub['cx'], pub['cy']
        print(f"\n  >>> 发布按钮: @({cx},{cy}) {pub['w']}x{pub['h']} <<<")
        print(f"      bg={pub['bg']} svg={pub['hasSvg']} method={pub.get('method','?')}")

        # ★ 直接用坐标点击 ★
        await page.mouse.click(cx, cy)
        print(f"  已点击! 坐标 ({cx}, {cy})")

        # 网络监听
        net = []
        def on_resp(r):
            u = r.url
            if any(k in u.lower() for k in ['publish','task','multipost','/api/']):
                net.append({'method':r.request.method,'url':u[:120],'status':r.status})
        page.on('response', on_resp)

        print("\n  [等待]...")
        await asyncio.sleep(8); await ss(page, "06_after_click")
        await asyncio.sleep(5); await ss(page, "07_final")

        url = page.url
        body = await page.evaluate("()=>(document.body?.innerText||'').substring(0,400)")
        
        for kw in ['成功','失败','错误','发布成功','任务创建','Extension','timeout','处理中']:
            if kw in body:
                idx = body.index(kw)
                print(f"  📌 '{kw}': ...{body[max(0,idx-20):idx+len(kw)+60]}...")
                break
        else:
            print(f"  页面: {body[:120]}...")

        if net:
            print(f"\n  API({len(net)}):")
            for n in net[:10]:
                print(f"    [{n['method']}] {n['status']} {n['url']}")
    else:
        print("\n  ❌ 没找到蓝色按钮!")

    print("\n" + "=" * 60); print("完成"); print("=" * 60)
    await asyncio.sleep(2)
    await browser.close(); await pw.stop()

if __name__ == "__main__":
    asyncio.run(main())
