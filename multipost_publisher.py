#!/usr/bin/env python3
"""
MultiPost 自动发布工具
======================
通过 MultiPost RESTful API 实现文章/内容的多平台自动分发

支持的内容类型:
  - Article (文章): 长文富文本，支持 HTML + Markdown 双格式
  - Dynamic (动态): 短图文动态
  - Video (视频): 视频内容
  - Podcast (播客): 音频内容

支持的平台（国内主流）:
  - 文章类: ARTICLE_ZHIHU(知乎), ARTICLE_CSDN(CSDN), ARTICLE_JUEJIN(掘金),
           ARTICLE_WECHAT_MP(微信公众号), ARTICLE_JIANSHU(简书)
  - 动态类: DYNAMIC_WEIBO(微博), DYNAMIC_XIAOHONGSHU(小红书),
           DYNAMIC_BILIBILI(B站动态)
"""

import json
import sys
import os
import argparse
import logging
from datetime import datetime
from pathlib import Path

try:
    import requests
except ImportError:
    print("正在安装 requests 库...")
    import subprocess
    subprocess.check_call([
        sys.executable, "-m", "pip", "install", "-q", "requests"
    ])
    import requests

# ============================================================
# 配置
# ============================================================

API_BASE = "https://api.multipost.app"
API_KEY = os.environ.get("MULTIPOST_API_KEY", "sk-T0zgihoz6Gr0kRDGMUq13VfbMLCoTmZk")
CLIENT_ID = os.environ.get("MULTIPOST_CLIENT_ID", "cmq7r4neq00hymx01yu4t932b")

# 平台名称映射表
PLATFORM_MAP = {
    # === 文章类平台 ===
    "ARTICLE_ZHIHU": {"name": "知乎文章", "type": "article"},
    "ARTICLE_CSDN": {"name": "CSDN", "type": "article"},
    "ARTICLE_JUEJIN": {"name": "掘金", "type": "article"},
    "ARTICLE_WECHAT_MP": {"name": "微信公众号", "type": "article"},
    "ARTICLE_JIANSHU": {"name": "简书", "type": "article"},
    # === 动态类平台 ===
    "DYNAMIC_WEIBO": {"name": "微博", "type": "dynamic"},
    "DYNAMIC_XIAOHONGSHU": {"name": "小红书", "type": "dynamic"},
    "DYNAMIC_BILIBILI": {"name": "B站动态", "type": "dynamic"},
    "DYNAMIC_ZHIHU": {"name": "知乎想法", "type": "dynamic"},
    # === 海外平台 ===
    "DYNAMIC_X": {"name": "Twitter/X", "type": "dynamic"},
    "ARTICLE_MEDIUM": {"name": "Medium", "type": "article"},
}

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
log = logging.getLogger("multipost")


# ============================================================
# API 客户端
# ============================================================

class MultiPostClient:
    """MultiPost API 客户端"""

    def __init__(self, api_key: str, client_id: str, base_url: str = API_BASE):
        self.api_key = api_key
        self.client_id = client_id
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        })

    def _request(self, method: str, path: str, **kwargs) -> dict:
        """发送 HTTP 请求并处理响应"""
        url = f"{self.base_url}{path}"
        try:
            resp = self.session.request(method, url, timeout=30, **kwargs)
            data = resp.json()
            if not data.get("success"):
                error_msg = data.get("error", "Unknown error")
                details = data.get("details", "")
                log.error(f"API 错误: {error_msg} | 详情: {details}")
                raise MultiPostError(error_msg, details)
            return data
        except requests.exceptions.RequestException as e:
            log.error(f"网络请求失败: {e}")
            raise ConnectionError(f"无法连接到 MultiPost API: {e}") from e

    def get_clients(self) -> list:
        """获取所有客户端列表"""
        return self._request("GET", "/extension/clients")["data"]

    def publish_article(
        self,
        title: str,
        content: str,
        html_content: str | None = None,
        markdown_content: str | None = None,
        platforms: list[str] | None = None,
        cover: dict | None = None,
        images: list[dict] | None = None,
    ) -> dict:
        """
        发布文章到多平台

        Args:
            title: 文章标题
            content: 纯文本内容
            html_content: HTML 格式内容（可选，会自动从 markdown 转换）
            markdown_content: Markdown 格式内容（可选，默认同 content）
            platforms: 目标平台列表（如 ["ARTICLE_ZHIHU", "ARTICLE_CSDN"]），
                       默认使用全部已配置的国内主流文章平台
            cover: 封面图信息 {"name", "url", "type", "size"}
            images: 文章内图片列表 [{"name", "url", "type", "size"}]
        Returns:
            API 响应数据，包含 taskId 和 status
        """
        if not title or not content:
            raise ValueError("标题和内容不能为空")

        if platforms is None:
            platforms = [
                "ARTICLE_ZHIHU", "ARTICLE_CSDN",
                "ARTICLE_JUEJIN", "ARTICLE_JIANSHU",
            ]

        if markdown_content is None:
            markdown_content = content
        if html_content is None:
            html_content = self._markdown_to_html(markdown_content)

        platform_list = [{"name": p} for p in platforms]

        task_data = {
            "platforms": platform_list,
            "data": {
                "title": title,
                "content": content,
                "htmlContent": html_content,
                "markdownContent": markdown_content,
            }
        }

        if cover:
            task_data["data"]["cover"] = cover
        if images:
            task_data["data"]["images"] = images

        log.info(f"创建发布任务: 「{title}」→ {[p['name'] for p in platform_list]}")
        return self._create_task("PUBLISH_POST", task_data)

    def publish_dynamic(
        self,
        title: str,
        content: str,
        platforms: list[str] | None = None,
        images: list[dict] | None = None,
    ) -> dict:
        """发布短动态到多平台"""
        if platforms is None:
            platforms = ["DYNAMIC_WEIBO", "DYNAMIC_XIAOHONGSHU", "DYNAMIC_BILIBILI"]

        task_data = {
            "platforms": [{"name": p} for p in platforms],
            "data": {
                "title": title,
                "content": content,
            }
        }
        if images:
            task_data["data"]["images"] = images[:9]

        log.info(f"创建动态任务: 「{title[:30]}...」→ {platforms}")
        return self._create_task("PUBLISH_POST", task_data)

    def schedule_publish(
        self,
        title: str,
        content: str,
        scheduled_time: datetime,
        platforms: list[str] | None = None,
    ) -> dict:
        """定时发布文章"""
        import calendar
        if platforms is None:
            platforms = ["ARTICLE_ZHIHU", "ARTICLE_CSDN", "ARTICLE_JUEJIN"]

        timestamp = calendar.timegm(scheduled_time.timetuple())
        task_data = {
            "platforms": [{"name": p} for p in platforms],
            "data": {
                "title": title,
                "content": content,
                "htmlContent": self._markdown_to_html(content),
                "markdownContent": content,
            },
            "timestamp": int(timestamp)
        }
        log.info(f"创建定时发布任务: 「{title}」于 {scheduled_time}")
        return self._create_task("SCHEDULE_PUBLISH_POST", task_data)

    def _create_task(self, task_type: str, task_data: dict) -> dict:
        """创建发布任务的通用方法"""
        payload = {
            "targetClientId": self.client_id,
            "taskType": task_type,
            "taskData": task_data,
        }
        result = self._request("POST", "/extension/task", json=payload)
        task_info = result.get("data", {})
        log.info(f"任务创建成功! ID={task_info.get('taskId')}, 状态={task_info.get('status')}")
        return result

    @staticmethod
    def _markdown_to_html(md_text: str) -> str:
        """简单的 Markdown 转 HTML（基础实现）"""
        try:
            import re
            lines = md_text.split("\n")
            html_lines = []
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                # 标题
                m = re.match(r'^(#{1,6})\s+(.+)$', stripped)
                if m:
                    level = len(m.group(1))
                    html_lines.append(f"<h{level}>{m.group(2)}</h{level}>")
                    continue
                # 粗体/斜体
                line = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', stripped)
                line = re.sub(r'\*(.+?)\*', r'<em>\1</em>', line)
                # 代码块
                line = re.sub(r'`(.+?)`', r'<code>\1</code>', line)
                # 段落
                html_lines.append(f"<p>{line}</p>")
            return "\n".join(html_lines) if html_lines else f"<p>{md_text}</p>"
        except Exception:
            return f"<p>{md_text}</p>"


class MultiPostError(Exception):
    """MultiPost API 异常"""
    def __init__(self, message: str, details: str = ""):
        super().__init__(message)
        self.details = details


# ============================================================
# CLI 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="MultiPost 多平台自动发布工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 发布一篇文章到默认平台（知乎、CSDN、掘金、简书）
  python multipost_publisher.py --title "我的文章" --content "# Hello\\n这是内容"

  # 指定平台发布
  python multipost_publisher.py -t "标题" -c "内容" -p ARTICLE_ZHIHU ARTICLE_CSDN

  # 从 Markdown 文件读取内容并发布
  python multipost_publisher.py -t "AI技术趋势2026" -f article.md

  # 列出所有支持的平台
  python multipost_publisher.py --list-platforms
        """,
    )
    parser.add_argument("-t", "--title", help="文章标题（必填，除非使用 --list-platforms）")
    parser.add_argument("-c", "--content", help="文章内容（纯文本或 Markdown）")
    parser.add_argument("-f", "--file", help="从 Markdown 文件读取内容")
    parser.add_argument(
        "-p", "--platforms", nargs="+",
        help=f"目标平台。可选值: {', '.join(PLATFORM_MAP.keys())}",
    )
    parser.add_argument("--list-platforms", action="store_true", help="列出所有支持的平台")
    parser.add_argument("--html", help="直接指定 HTML 内容（可选，不指定则自动转换）")
    parser.add_argument("--mode", choices=["article", "dynamic"], default="article",
                        help="发布模式: article(文章) 或 dynamic(动态)，默认 article")
    parser.add_argument("--json-output", action="store_true",
                        help="以 JSON 格式输出结果（便于程序调用）")

    args = parser.parse_args()

    # 列出平台
    if args.list_platforms:
        print("\n=== 支持的平台列表 ===\n")
        current_type = None
        for key, info in PLATFORM_MAP.items():
            if info["type"] != current_type:
                current_type = info["type"]
                type_label = {"article": "【文章类】", "dynamic": "【动态类】"}
                print(f"\n{type_label.get(current_type, current_type)}:")
            print(f"  {key:30s} → {info['name']}")
        print()
        return

    # 参数校验
    if not args.title and not args.file:
        parser.error("需要提供 --title 或使用 --file 指定文件")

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

    title = args.title or (Path(args.file).stem if args.file else "未命名文章")

    # 执行发布
    client = MultiPostClient(API_KEY, CLIENT_ID)

    try:
        if args.mode == "dynamic":
            result = client.publish_dynamic(title, content, platforms=args.platforms)
        else:
            html_content = args.html
            result = client.publish_article(
                title=title,
                content=content,
                html_content=html_content,
                platforms=args.platforms,
            )

        if args.json_output:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            task_id = result.get("data", {}).get("taskId", "未知")
            status = result.get("data", {}).get("status", "未知")
            print(f"\n✅ 发布任务创建成功!")
            print(f"   任务ID: {task_id}")
            print(f"   状态:   {status}")
            print(f"   标题:   {title}")
            print(f"\n提示: 任务将在你的 MultiPost 浏览器扩展中自动执行")

    except (MultiPostError, ConnectionError, ValueError) as e:
        if args.json_output:
            print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        else:
            print(f"\n❌ 发布失败: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
