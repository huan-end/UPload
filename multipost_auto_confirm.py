#!/usr/bin/env python3
"""
MultiPost 自动确认助手 (Playwright 版)
========================================
自动处理 MultiPost 扩展的"手动确认"步骤，实现全自动化发布。

工作原理:
  1. 通过 REST API 创建发布任务后，MultiPost 会在服务端生成一个待执行任务
  2. 浏览器扩展通过轮询(每30秒)发现新任务后，会打开 multipost.app 网页的任务页面
  3. 本脚本监听(或主动打开)该任务页面，自动点击"执行"/"发布"按钮
  4. 触发扩展真正的内容分发流程

使用方式:
  # 方式一：与发布脚本配合使用（推荐）
  python multipost_auto_confirm.py --task-id <taskId>

  # 方式二：持续监控模式（后台运行，自动处理所有新任务）
  python multipost_auto_confirm.py --watch --duration 3600

  # 方式三：一次性模式（打开任务页面并点击确认）
  python multipost_auto_confirm.py --task-id xxx --once
"""

import json
import sys
import time
import asyncio
import argparse
import logging
import os
from pathlib import Path

# ============================================================
# 配置
# ============================================================

MULTIPOST_URL = "https://multipost.app"
API_BASE = "https://api.multipost.app"
API_KEY = os.environ.get("MULTIPOST_API_KEY", "sk-T0zgihoz6Gr0kRDGMUq13VfbMLCoTmZk")
CLIENT_ID = os.environ.get("MULTIPOST_CLIENT_ID", "cmq7r4neq00hymx01yu4t932b")

# 数据存储目录（用于持久化浏览器会话）
DATA_DIR = Path(__file__).parent / ".multipost_data"

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("auto_confirm")


# ============================================================
# 核心逻辑
# ============================================================

class MultiPostAutoConfirmer:
    """MultiPost 自动确认器 - 使用 Playwright 自动点击确认按钮

    支持两种模式:
      1. Chromium 模式 (默认): Playwright 自带浏览器，独立运行
      2. Edge 模式 (--edge): 通过 CDP 连接用户的 Edge 浏览器，共享扩展和登录状态
    """

    def __init__(self, headless: bool = False, edge_cdp_url: str | None = None):
        self.headless = headless
        self.edge_cdp_url = edge_cdp_url  # 如 "http://localhost:9222"
        self.browser = None
        self.context = None  # CDP 模式下用 context（BrowserContext）
        self._playwright = None
        self._is_cdp_mode = bool(edge_cdp_url)

    async def init_browser(self):
        """初始化浏览器"""
        from playwright.async_api import async_playwright

        DATA_DIR.mkdir(exist_ok=True)
        self._playwright = await async_playwright().start()

        if self._is_cdp_mode:
            # ====== Edge CDP 连接模式 ======
            log.info(f"正在连接 Edge 浏览器 (CDP): {self.edge_cdp_url}")
            try:
                self.browser = await self._playwright.chromium.connect_over_cdp(self.edge_cdp_url)
                # CDP 模式下使用已有的 default browser context
                self.context = self.browser.contexts[0] if self.browser.contexts else None
                log.info("✅ 已连接到 Edge 浏览器!")
            except Exception as e:
                log.error(f"❌ 无法连接到 Edge: {e}")
                log.error("")
                log.error("请确保:")
                log.error("  1. 已关闭所有 Edge 窗口")
                log.error("  2. 用以下命令重新启动 Edge:")
                log.error(f"     msedge --remote-debugging-port=9222")
                log.error("  3. 或直接运行: start_edge_debug.bat")
                raise
        else:
            # ====== Chromium 独立模式 ======
            self.browser = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(DATA_DIR / "browser_profile"),
                headless=self.headless,
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            log.info("浏览器已启动 (Chromium 持久化会话)")

    async def close(self):
        """关闭浏览器 / 断开连接"""
        if self._is_cdp_mode:
            # CDP 模式：只断开连接，不关闭用户的 Edge
            if self.browser:
                await self.browser.close()
            log.info("已断开 Edge 连接（Edge 浏览器保持运行）")
        else:
            # Chromium 模式：关闭浏览器
            if self.browser:
                await self.browser.close()
            log.info("浏览器已关闭")
        if self._playwright:
            await self._playwright.stop()

    async def _new_page(self):
        """创建新页面（兼容两种模式）"""
        if self._is_cdp_mode:
            if self.context:
                return await self.context.new_page()
            return await self.browser.new_page()
        else:
            return await self.browser.new_page()

    async def ensure_login(self) -> bool:
        """
        确保已登录 multipost.app
        首次运行需要用户手动登录，之后会保存登录状态
        """
        if not self.browser:
            await self.init_browser()

        page = await self._new_page()

        try:
            log.info(f"检查登录状态: {MULTIPOST_URL}")
            await page.goto(MULTIPOST_URL, wait_until="networkidle", timeout=30000)

            current_url = page.url

            # 检测是否需要登录（未登录通常会跳转到登录页）
            if any(keyword in current_url.lower() for keyword in ["login", "signin", "auth"]):
                log.warning("=" * 50)
                log.warning("需要登录 multipost.app!")
                log.warning("请在弹出的浏览器窗口中完成登录")
                log.warning("登录完成后脚本会继续运行...")
                log.warning("=" * 50)

                # 等待用户登录（检测URL变化或出现登录后的元素）
                try:
                    await page.wait_for_url(
                        lambda url: not any(k in url.lower() for k in ["login", "signin"]),
                        timeout=300000  # 5分钟超时
                    )
                except Exception:
                    log.error("等待登录超时")
                    return False

            log.info("登录状态正常")
            return True

        finally:
            await page.close()

    async def confirm_task_by_id(self, task_id: str) -> dict:
        """
        通过任务ID直接打开任务页面并确认执行

        Args:
            task_id: API 返回的任务ID（如 cmq7xxx）

        Returns:
            执行结果 {"success": bool, "message": str}
        """
        if not self.browser:
            await self.init_browser()

        page = await self._new_page()
        result = {"success": False, "message": ""}

        try:
            # 构造任务详情页 URL
            task_url = f"{MULTIPOST_URL}/extension/task/{task_id}"
            log.info(f"打开任务页面: {task_url}")

            await page.goto(task_url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2)  # 等待页面渲染

            # 截图记录初始状态
            screenshot_path = str(DATA_DIR / f"task_{task_id}_before.png")
            await page.screenshot(path=screenshot_path)
            log.debug(f"截图已保存: {screenshot_path}")

            # 尝试多种可能的确认按钮选择器
            clicked = await self._try_click_confirm_button(page)

            if clicked:
                log.info("确认按钮已点击! 等待发布执行...")
                result["success"] = True
                result["message"] = "已点击确认，任务正在执行"

                # 等待发布完成（最多5分钟，因为多平台发布需要时间）
                await self._wait_for_publish_completion(page, timeout=300)
            else:
                # 如果没找到按钮，尝试其他策略
                log.warning("未找到标准确认按钮，尝试备用方案...")
                clicked = await self._fallback_confirm(page)

                if clicked:
                    result["success"] = True
                    result["message"] = "通过备用方案确认成功"
                    await self._wait_for_publish_completion(page, timeout=300)
                else:
                    result["message"] = "无法找到确认按钮，可能页面结构已变化或任务已被处理"
                    log.error(result["message"])

            # 最终截图
            final_screenshot = str(DATA_DIR / f"task_{task_id}_after.png")
            await page.screenshot(path=final_screenshot)
            log.debug(f"执行后截图: {final_screenshot}")

        except Exception as e:
            result["message"] = f"执行出错: {e}"
            log.error(f"任务确认异常: {e}")
        finally:
            # 不立即关闭页面，让用户可以看到执行结果
            # await page.close()
            pass

        return result

    async def _try_click_confirm_button(self, page) -> bool:
        """尝试多种确认按钮选择器"""
        # 常见的确认/发布/执行按钮文本和选择器（按优先级排序）
        selectors = [
            # 中文按钮
            "text=发布",
            "text=确认发布",
            "text=开始发布",
            "text=立即发布",
            "text=执行任务",
            "text=确认",
            "text=执行",
            "text=开始执行",
            "text=一键发布",
            # 英文按钮
            "text=Publish",
            "text=Confirm",
            "text=Execute",
            "text=Start",
            "text=Run Now",
            # 通用按钮类型 + 文本匹配
            "button:has-text('发布')",
            "button:has-text('确认')",
            "button:has-text('执行')",
            "a:has-text('发布')",
            "[role='button']:has-text('发布')",
            # CSS 类名常见模式
            ".btn-primary",
            ".btn-publish",
            ".btn-confirm",
            ".btn-execute",
            "[data-action='publish']",
            "[data-action='confirm']",
            "[data-action='execute']",
        ]

        for selector in selectors:
            try:
                element = page.locator(selector).first
                if await element.count() > 0 and await element.is_visible():
                    # 获取按钮文本用于日志
                    btn_text = await element.inner_text()
                    log.info(f"找到按钮 [{btn_text.strip()}] (selector: {selector})")

                    # 滚动到可见区域
                    await element.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)

                    # 点击按钮
                    await element.click(timeout=5000)
                    return True
            except Exception:
                continue

        return False

    async def _fallback_confirm(self, page) -> bool:
        """备用确认方案：查找任何看起来像提交/操作的主按钮"""
        log.info("使用备用方案：扫描页面中的可点击元素...")

        try:
            # 获取页面上所有按钮和链接
            buttons = await page.evaluate("""() => {
                const elements = document.querySelectorAll('button, [role="button"], a.btn, input[type="submit"]');
                return Array.from(elements).map(el => ({
                    tag: el.tagName,
                    text: el.textContent?.trim() || '',
                    className: el.className || '',
                    type: el.type || '',
                    id: el.id || '',
                    visible: el.offsetParent !== null,
                })).filter(e => e.visible && e.text.length > 0 && e.text.length < 30);
            }""")

            log.debug(f"发现 {len(buttons)} 个可点击元素:")
            for btn in buttons[:10]:
                log.debug(f"  - <{btn['tag']}> '{btn['text']}' class='{btn['className'][:40]}'")

            # 寻找最可能是确认按钮的元素
            confirm_keywords = ['发布', '确认', '执行', '开始', 'publish', 'confirm',
                               'execute', 'start', 'submit', 'run']
            for btn in buttons:
                text_lower = btn['text'].lower()
                for kw in confirm_keywords:
                    if kw in text_lower:
                        log.info(f"备用方案命中: '{btn['text']}' ({btn['tag']}.{btn.get('class','')})")
                        # 用 JS 点击
                        clicked = await page.evaluate("""(btnText) => {
                            const elements = document.querySelectorAll('button, [role="button"], a.btn');
                            for (const el of elements) {
                                if (el.textContent?.trim() === btnText && el.offsetParent !== null) {
                                    el.click();
                                    return true;
                                }
                            }
                            return false;
                        }""", btn['text'])

                        if clicked:
                            return True

        except Exception as e:
            log.debug(f"备用方案执行失败: {e}")

        return False

    async def _wait_for_publish_completion(self, page, timeout: int = 300):
        """等待发布流程完成"""
        log.info("等待发布流程完成...")

        start = time.time()
        while time.time() - start < timeout:
            # 检测页面上的完成状态指示器
            completed_selectors = [
                "text=发布完成",
                "text=已完成",
                "text=成功",
                "text=Published",
                "text=Complete",
                "text=Success",
                '[data-status="completed"]',
                '[data-status="success"]',
                '.status-completed',
                '.status-success',
            ]

            for sel in completed_selectors:
                try:
                    locator = page.locator(sel).first
                    if await locator.count() > 0 and await locator.is_visible():
                        log.info(f"检测到发布完成: {sel}")
                        return True
                except Exception:
                    continue

            # 也检查是否出现了错误状态
            error_selectors = [
                "text=失败",
                "text=错误",
                "text=Failed",
                "text=Error",
            ]
            for sel in error_selectors:
                try:
                    locator = page.locator(sel).first
                    if await locator.count() > 0 and await locator.is_visible():
                        log.warning(f"检测到可能的错误: {sel}")
                        return False
                except Exception:
                    continue

            await asyncio.sleep(3)

        log.warning("等待发布完成超时，但任务可能仍在执行中")
        return None

    async def watch_mode(self, duration_seconds: int = 3600, poll_interval: int = 15):
        """
        监控模式：持续监控新任务并自动确认

        Args:
            duration_seconds: 总监控时长（秒）
            poll_interval: 轮询间隔（秒）
        """
        import requests

        if not self.browser:
            await self.init_browser()

        # 先确保已登录
        if not await self.ensure_login():
            log.error("无法登录，退出监控模式")
            return

        log.info(f"进入监控模式 (轮询间隔={poll_interval}s, 总时长={duration_seconds}s)")
        start_time = time.time()
        confirmed_tasks = set()

        session = requests.Session()
        session.headers.update({
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        })

        while time.time() - start_time < duration_seconds:
            try:
                # 获取最近的任务列表
                resp = session.get(f"{API_BASE}/extension/tasks?limit=10", timeout=15)
                if resp.status_code == 200:
                    data = resp.json()
                    tasks = data.get("data", [])

                    if isinstance(tasks, list):
                        for task in tasks:
                            task_id = task.get("taskId") or task.get("id")
                            status = task.get("status", "")

                            if task_id and task_id not in confirmed_tasks:
                                log.info(f"发现新任务: {task_id} (状态: {status})")

                                if status in ("PENDING", "pending"):
                                    log.info(f"自动确认任务: {task_id}")
                                    result = await self.confirm_task_by_id(task_id)
                                    confirmed_tasks.add(task_id)

                                    log.info(f"任务 {task_id} 处理结果: {result}")

                                elif status in ("RUNNING", "running", "COMPLETED", "completed"):
                                    # 已被处理（可能是手动或其他方式）
                                    confirmed_tasks.add(task_id)
                                    log.info(f"任务 {task_id} 已处于 {status} 状态，跳过")

                else:
                    log.debug(f"查询任务返回: HTTP {resp.status_code}")

            except Exception as e:
                log.debug(f"轮询出错 (非致命): {e}")

            elapsed = int(time.time() - start_time)
            remaining = duration_seconds - elapsed
            log.info(f"[{elapsed}/{duration_seconds}s] 下次轮询在 {poll_interval}s 后...")

            await asyncio.sleep(poll_interval)

        log.info(f"监控结束。共处理 {len(confirmed_tasks)} 个任务")


# ============================================================
# CLI 入口
# ============================================================

async def main_async(args):
    # Edge 模式：自动关闭 headless（需要看到浏览器操作）
    if args.edge:
        args.headless = False
        cdp_url = args.cdp_url
        log.info(f"使用 Edge 浏览器模式 (CDP: {cdp_url})")
    else:
        cdp_url = None

    confirmer = MultiPostAutoConfirmer(headless=args.headless, edge_cdp_url=cdp_url)

    try:
        if args.task_id:
            # 单任务确认模式
            await confirmer.init_browser()

            # 确保已登录
            if args.ensure_login or not (DATA_DIR / "browser_profile").exists():
                if not await confirmer.ensure_login():
                    log.error("登录失败，无法继续")
                    return

            result = await confirmer.confirm_task_by_id(args.task_id)
            print(json.dumps(result, ensure_ascii=False, indent=2))

        elif args.watch:
            # 监控模式
            await confirmer.watch_mode(duration_seconds=args.duration or 3600)

        elif args.login_only:
            # 仅登录模式
            await confirmer.init_browser()
            success = await confirmer.ensure_login()
            print(json.dumps({"success": success}, ensure_ascii=False))

        else:
            print("请指定 --task-id 或 --watch 模式", file=sys.stderr)
            sys.exit(1)

    finally:
        await confirmer.close()


def main():
    parser = argparse.ArgumentParser(
        description="MultiPost 自动确认助手 - 跳过手动确认步骤",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 确认指定任务（使用 Edge 浏览器）
  python multipost_auto_confirm.py --task-id cmq7xxx --edge

  # 后台监控1小时，自动确认所有新任务
  python multipost_auto_confirm.py --watch --duration 3600

  # 首次登录（保存登录状态）
  python multipost_auto_confirm.py --login-only

  # 使用独立 Chromium（不连接 Edge）
  python multipost_auto_confirm.py --task-id cmq7xxx

Edge 浏览器模式 (--edge):
  需要先以远程调试模式启动 Edge:
    msedge --remote-debugging-port=9222
  或运行: start_edge_debug.bat
        """,
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--task-id", help="要确认的任务ID")
    group.add_argument("--watch", action="store_true", help="持续监控模式")
    group.add_argument("--login-only", action="store_true", help="仅执行登录")

    parser.add_argument("--headless", action="store_true", default=True,
                        help="无头模式运行（默认开启，--edge模式下自动关闭）")
    parser.add_argument("--no-headless", dest="headless", action="store_false",
                        help="显示浏览器窗口（调试用）")
    parser.add_argument("--edge", action="store_true",
                        help="连接 Edge 浏览器（需要先以远程调试模式启动 Edge）")
    parser.add_argument("--cdp-url", default="http://localhost:9222",
                        help="Edge CDP 地址（默认: http://localhost:9222）")
    parser.add_argument("--duration", type=int, default=3600,
                        help="监控模式的持续时间（秒），默认3600（1小时）")
    parser.add_argument("--ensure-login", action="store_true",
                        help="强制检查/重新登录")

    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
