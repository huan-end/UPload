#!/usr/bin/env python3
"""
MultiPost 全自动发布脚本（发布 + 自动确认）
==============================================
一键完成：API 创建任务 → Playwright 自动点击确认 → 发布完成

使用方式:
  # 一键发布文章
  python multipost_full_auto.py -t "文章标题" -c "文章内容"

  # 指定平台发布动态
  python multipost_full_auto.py -t "想法" -c "动态内容" --mode dynamic -p DYNAMIC_WEIBO

  # 从文件发布
  python multipost_full_auto.py -t "标题" -f article.md

  # JSON输出（方便程序调用）
  python multipost_full_auto.py -t "标题" -c "内容" --json-output
"""

import json
import sys
import asyncio
import argparse
import logging
from pathlib import Path

# 导入核心模块
from multipost_publisher import MultiPostClient, API_KEY, CLIENT_ID, PLATFORM_MAP
from multipost_auto_confirm import MultiPostAutoConfirmer

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("full_auto")


# ============================================================
# 全自动发布器
# ============================================================

class FullAutoPublisher:
    """全自动发布器：API 创建 + Playwright 确认"""

    def __init__(self, edge_cdp_url: str | None = None):
        self.client = MultiPostClient(API_KEY, CLIENT_ID)
        self.confirmer = MultiPostAutoConfirmer(
            headless=(edge_cdp_url is None),  # Edge 模式自动显示浏览器
            edge_cdp_url=edge_cdp_url,
        )

    async def publish_and_confirm(self, title: str, content: str,
                                   mode: str = "article",
                                   platforms: list | None = None,
                                   html_content: str | None = None,
                                   file_path: str | None = None) -> dict:
        """
        完整的全自动发布流程

        Args:
            title: 标题
            content: 内容
            mode: article 或 dynamic
            platforms: 目标平台列表
            html_content: HTML 内容
            file_path: 文件路径

        Returns:
            完整的执行结果
        """
        result = {
            "success": False,
            "title": title,
            "mode": mode,
            "platforms": platforms or [],
            "task_id": None,
            "api_status": None,
            "confirm_status": None,
            "message": "",
        }

        # ===== Phase 1: API 创建任务 =====
        log.info("=" * 50)
        log.info("Phase 1/2: 通过 API 创建发布任务")
        log.info("=" * 50)

        try:
            if mode == "dynamic":
                api_result = self.client.publish_dynamic(title, content, platforms=platforms)
            else:
                api_result = self.client.publish_article(
                    title=title,
                    content=content,
                    html_content=html_content,
                    platforms=platforms,
                )

            task_data = api_result.get("data", {})
            result["task_id"] = task_data.get("taskId")
            result["api_status"] = task_data.get("status")
            log.info(f"任务已创建! ID={result['task_id']}, 状态={result['api_status']}")

        except Exception as e:
            result["message"] = f"API 创建失败: {e}"
            log.error(result["message"])
            return result

        # ===== Phase 2: Playwright 自动确认 =====
        log.info("")
        log.info("=" * 50)
        log.info("Phase 2/2: 自动确认并执行发布")
        log.info("=" * 50)

        try:
            await self.confirmer.init_browser()

            # 确保登录状态
            if not await self.confirmer.ensure_login():
                result["message"] = "登录失败，无法自动确认"
                log.error(result["message"])
                return result

            # 自动确认任务
            confirm_result = await self.confirmer.confirm_task_by_id(result["task_id"])
            result["confirm_status"] = confirm_result
            result["success"] = confirm_result.get("success", False)

            if result["success"]:
                result["message"] = "全自动发布成功！任务已执行"
                log.info(f"\n{result['message']}")
            else:
                result["message"] = f"自动确认结果: {confirm_result.get('message', '未知')}"
                log.warning(result["message"])

        except Exception as e:
            result["message"] = f"自动确认阶段出错: {e}"
            log.error(result["message"])
            # 即使确认失败，API 任务已创建，用户可以手动确认
            result["api_status"] = "PENDING_MANUAL_CONFIRM"

        return result


# ============================================================
# CLI 入口
# ============================================================

async def main_async(args):
    # 读取内容
    if args.file:
        file_path = Path(args.file)
        if not file_path.exists():
            print(f"错误: 文件不存在: {file_path}", file=sys.stderr)
            sys.exit(1)
        content = file_path.read_text(encoding="utf-8")
    elif args.content:
        content = args.content
    else:
        content = ""

    title = args.title or (Path(args.file).stem if args.file else "未命名")

    # 执行全自动发布
    edge_cdp_url = args.cdp_url if args.edge else None
    publisher = FullAutoPublisher(edge_cdp_url=edge_cdp_url)
    try:
        result = await publisher.publish_and_confirm(
            title=title,
            content=content,
            mode=args.mode,
            platforms=args.platforms,
            html_content=args.html,
        )

        if args.json_output:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print("\n" + "=" * 50)
            if result["success"]:
                print(f"  ✅ 全自动发布成功!")
            else:
                print(f"  ⚠️ 部分完成 (需手动处理)")
            print("=" * 50)
            print(f"  标题:     {result['title']}")
            print(f"  任务ID:   {result['task_id']}")
            print(f"  API状态:  {result['api_status']}")
            print(f"  确认状态: {json.dumps(result['confirm_status'], ensure_ascii=False)}")
            print(f"  说明:     {result['message']}")
            if not result["success"]:
                print(f"\n  提示: 你可以手动打开 multipost.app 查看并确认任务")

    finally:
        await publisher.confirmer.close()


def main():
    parser = argparse.ArgumentParser(
        description="MultiPost 全自动发布 (API + 自动确认)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 一键发布文章到默认平台（使用 Edge 浏览器）
  python multipost_full_auto.py -t "AI技术趋势" -c "内容" --edge

  # 发布动态
  python multipost_full_auto.py -t "今日想法" -c "想法内容" --mode dynamic

  # 从文件发布
  python multipost_full_auto.py -t "我的文章" -f article.md -p ARTICLE_ZHIHU

Edge 模式 (--edge):
  需要先运行: start_edge_debug.bat
  然后使用 --edge 参数连接你的 Edge 浏览器
        """,
    )

    parser.add_argument("-t", "--title", help="文章/动态标题")
    parser.add_argument("-c", "--content", help="内容（纯文本或Markdown）")
    parser.add_argument("-f", "--file", help="从 Markdown 文件读取内容")
    parser.add_argument("-p", "--platforms", nargs="+", help="目标平台")
    parser.add_argument("--html", help="HTML 格式内容（可选）")
    parser.add_argument("--mode", choices=["article", "dynamic"], default="article")
    parser.add_argument("--json-output", action="store_true", help="JSON 格式输出")
    parser.add_argument("--headless", action="store_true", default=False,
                        help="无头模式运行（不显示浏览器）")
    parser.add_argument("--edge", action="store_true",
                        help="连接 Edge 浏览器（需先运行 start_edge_debug.bat）")
    parser.add_argument("--cdp-url", default="http://localhost:9222",
                        help="Edge CDP 地址")

    args = parser.parse_args()

    if not args.title and not args.file:
        parser.error("需要提供 --title 或 --file")
        if not args.content and not args.file:
            parser.error("需要提供 --content 或 --file")

    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
