# MultiPost 全自动多平台发布工具

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

通过 [MultiPost](https://multipost.app) RESTful API + Playwright 浏览器自动化，实现**一键全自动**内容多平台分发。

## ✨ 功能特性

- 🚀 **API 发布** — 通过 REST API 一键创建多平台发布任务
- 🤖 **自动确认** — Playwright 自动点击"确认发布"按钮，跳过手动操作
- 📝 **支持文章和动态** — 长文（Markdown/HTML）+ 短动态两种模式
- 🌐 **多平台分发** — 知乎、CSDN、掘金、简书、微博、小红书、B站等
- ⏰ **定时任务集成** — 配合 WorkBuddy/Cron 实现完全无人值守
- 🔒 **持久化登录** — 首次登录后自动保存会话状态

## 📋 支持的平台

| 类型 | 平台代码 | 平台名称 |
|------|---------|---------|
| 文章 | `ARTICLE_ZHIHU` | 知乎 |
| 文章 | `ARTICLE_CSDN` | CSDN |
| 文章 | `ARTICLE_JUEJIN` | 掘金 |
| 文章 | `ARTICLE_JIANSHU` | 简书 |
| 文章 | `ARTICLE_WECHAT_MP` | 微信公众号 |
| 动态 | `DYNAMIC_ZHIHU` | 知乎想法 |
| 动态 | `DYNAMIC_WEIBO` | 微博 |
| 动态 | `DYNAMIC_XIAOHONGSHU` | 小红书 |
| 动态 | `DYNAMIC_BILIBILI` | B站动态 |
| 动态 | `DYNAMIC_X` | Twitter/X |

> 实际可用平台取决于你在 MultiPost 扩展中已绑定的账号。

## 🏗️ 架构设计

```
┌──────────────┐     ┌──────────────────┐     ┌────────────────┐
│  内容输入     │ ──→ │  multipost_       │ ──→ │  MultiPost      │
│  (文本/文件)  │     │  publisher.py     │     │  REST API       │
│              │     │  (API 调用)        │     │                 │
└──────────────┘     └────────┬─────────┘     └────────┬───────┘
                              │                        │
                              │   任务ID (taskId)       │  创建任务 PENDING
                              ▼                        ▼
                     ┌──────────────────┐     ┌────────────────┐
                     │  multipost_full_  │     │  MultiPost 扩展  │
                     │  auto.py          │     │  (浏览器轮询)    │
                     │  (整合脚本)        │     │  打开任务页面    │
                     └────────┬─────────┘     └────────┬───────┘
                              │                        │
                              ▼                        ▼
                     ┌──────────────────┐     ┌────────────────┐
                     │  multipost_auto_  │ ←── │  multipost.app  │
                     │  confirm.py       │     │  任务页面        │
                     │  (Playwright)     │     │  等待手动确认    │
                     │  自动点击按钮 ✓    │     │                 │
                     └──────────────────┘     └────────────────┘
```

## 📦 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt

# 安装 Playwright 浏览器
python -m playwright install chromium
```

### 2. 配置 API Key

```bash
# 方式一：环境变量（推荐）
export MULTIPOST_API_KEY="your-api-key-here"
export MULTIPOST_CLIENT_ID="your-client-id-here"

# 方式二：直接修改脚本顶部的常量（见各脚本文件头部）
```

### 3. 首次登录（必须）

```bash
# 弹出浏览器窗口，在 multipost.app 完成登录（只需一次）
python multipost_auto_confirm.py --login-only --no-headless
```

### 4. 开始使用

#### 一键全自动发布（推荐）

```bash
# 发布文章到默认平台（知乎、CSDN、掘金、简书）
python multipost_full_auto.py -t "文章标题" -c "文章正文内容"

# 指定平台
python multipost_full_auto.py -t "标题" -c "内容" -p ARTICLE_ZHIHU ARTICLE_CSDN

# 从 Markdown 文件读取
python multipost_full_auto.py -t "标题" -f article.md

# 发布短动态
python multipost_full_auto.py -t "今日想法" -c "动态内容" --mode dynamic -p DYNAMIC_WEIBO

# JSON 输出（方便程序调用 / CI/CD）
python multipost_full_auto.py -t "标题" -c "内容" --json-output
```

#### 分步执行（高级用户）

```bash
# Step 1: 仅创建任务
python multipost_publisher.py -t "标题" -c "内容" --json-output

# Step 2: 单独自动确认
python multipost_auto_confirm.py --task-id <返回的taskId>
```

#### 后台监控模式

```bash
# 持续运行 1 小时，自动处理所有新任务
python multipost_auto_confirm.py --watch --duration 3600
```

## 🛠️ 开发指南

### 项目结构

```
.
├── multipost_publisher.py      # 核心：MultiPost API 客户端 + CLI
├── multipost_auto_confirm.py   # 核心：Playwright 自动确认引擎
├── multipost_full_auto.py      # 整合：一键全自动发布（推荐入口）
├── requirements.txt            # Python 依赖
├── README.md                   # 本文件
├── .gitignore                  # Git 忽略规则
└── .multipost_data/            # 运行时数据（浏览器配置、截图等，gitignore）
    └── browser_profile/        # Playwright 持久化浏览器会话
```

### 作为库使用

```python
from multipost_publisher import MultiPostClient
from multipost_auto_confirm import MultiPostAutoConfirmer
import asyncio

async def publish():
    # Phase 1: API 创建任务
    client = MultiPostClient(api_key="your-key", client_id="your-id")
    result = client.publish_article("标题", "内容", platforms=["ARTICLE_ZHIHU"])
    task_id = result["data"]["taskId"]

    # Phase 2: 自动确认
    confirmer = MultiPostAutoConfirmer(headless=True)
    await confirmer.init_browser()
    confirm_result = await confirmer.confirm_task_by_id(task_id)
    print(confirm_result)
    await confirmer.close()

asyncio.run(publish())
```

### 与 WorkBuddy / 定时任务集成

本工具专为 WorkBuddy 定时自动化设计，可直接作为定时任务的执行命令：

```bash
# WorkBuddy Automation prompt 示例:
# 执行: python multipost_full_auto.py -t "{生成的标题}" -c "{生成的内容}" -p ARTICLE_ZHIHU ARTICLE_CSDN ARTICLE_JUEJIN --json-output
```

也支持标准 Cron：

```cron
# 每天早上 9 点自动发布
0 9 * * * cd /path/to/project && python multipost_full_auto.py -t "每日技术分享" -c "$(cat today_content.md)" >> publish.log 2>&1
```

## ⚠️ 注意事项

1. **API Key 安全** — 请勿将包含真实 API Key 的代码公开提交到 GitHub。使用环境变量或 `.env` 文件管理密钥。
2. **浏览器扩展要求** — 你的电脑需要安装并运行 [MultiPost 浏览器扩展](https://multipost.app)，且已登录目标平台的账号。
3. **首次运行** — 必须先执行 `--login-only` 完成一次手动登录，之后会记住登录状态。
4. **页面变更风险** — 如果 multipost.app 页面改版导致按钮选择器失效，脚本内置了基于关键词扫描的备用方案。
5. **网络要求** — 脚本需要能访问 `api.multipost.app` 和 `multipost.app`。

## 📄 License

MIT License

## 🙏 致谢

- [MultiPost](https://multipost.app) — 多平台发布工具
- [Playwright](https://playwright.dev/) — 浏览器自动化框架
- [WorkBuddy](https://www.codebuddy.cn) — AI 编程助手 & 自动化平台
