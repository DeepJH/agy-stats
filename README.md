# 🚀 agy-stats: Antigravity Token 消耗统计与可视化看板

[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Python Version](https://img.shields.io/badge/python-3.8+-brightgreen.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20WSL-orange.svg)](#)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0%20(Standard%20Library)-success.svg)](#)

> **Antigravity CLI 用户必备的 Token 消耗透视利器**。
>
> 100% 本地纯净只读解析、零外部三方依赖、终端像素级严格等宽对齐、交互式现代 Web 监控大屏。

---

## ✨ 核心特性

- 🛡️ **100% 本地安全只读**：仅对本地历史会话日志进行只读扫描，**绝不外发任何网络请求**，完全符合 Google 服务条款与企业隐私合规要求。
- 📦 **零三方依赖**：纯 Python 3 标准库打造（依赖内置 `argparse`, `sqlite3`, `http.server`, `json` 等），即装即用。
- 📟 **终端美学与严格对齐**：智能识别全角/半角字符及 Emoji 码点宽度，杜绝终端排版错位；原生输出 24h、7天、30天多维度核心指标看板与 ASCII/Unicode 趋势柱状图。
- 🌐 **交互式 Web 看板**：一键启动本地轻量 Web 看板（默认端口 `5050`），支持 Chart.js 堆叠柱状图、Token 构成环形图、活跃会话消耗榜单（可追溯会话标题与 ID），支持 24小时、今天、昨天、7日、30日以及自选起止日期筛选与平滑自动刷新。
- ⚡ **跨平台与环境适配**：支持 Linux、macOS 与 WSL；静默屏蔽 Linux/Chromium GTK 浏览器启动日志；支持 `ANTIGRAVITY_DATA_DIR` 环境变量与 `--data-dir` 自定义数据路径。

---

## 📸 运行效果预览

### 1. 终端概览效果 (默认 `agy-stats`)

```text
┌──────────────────────────────────────────────────────────────────────┐
│  🚀 Antigravity Token 消耗统计 (概览)  [08:59:17]                    │
├──────────────────────────────────────────────────────────────────────┤
│  📌 近 24 小时 (10-28 08:59 ~ 10-29 08:59):                          │
│    🌟 处理 Token:    79,600,495   ⚡ 缓存读取:  92.7%                │
│    📥 输入 (Input):   5,188,341   📤 输出 (Output):    619,693       │
│    🔄 模型交互轮次:        807 次  👥 活跃会话:              16 个   │
├──────────────────────────────────────────────────────────────────────┤
│  📌 近 7 天 (10-23 ~ 10-29):                                         │
│    🌟 处理 Token:   337,922,619   ⚡ 缓存读取:  92.8%                │
│    📥 输入 (Input):  22,087,627   📤 输出 (Output):  2,277,211       │
│    🔄 模型交互轮次:      3,828 次  👥 活跃会话:              63 个   │
├──────────────────────────────────────────────────────────────────────┤
│  📌 近 30 天 (09-30 ~ 10-29):                                        │
│    🌟 处理 Token:   708,935,659   ⚡ 缓存读取:  93.0%                │
│    📥 输入 (Input):  45,605,945   📤 输出 (Output):  4,235,107       │
│    🔄 模型交互轮次:     7,768 次  👥 活跃会话:            108 个     │
├──────────────────────────────────────────────────────────────────────┤
│  📊 近 7 天每日消耗分布 (柱状图):                                    │
│   10-23 │                        │   7,706,618 (  105 轮)            │
│   10-24 │                        │           0 (    0 轮)            │
│   10-25 │ ████                   │  34,322,255 (  592 轮)            │
│   10-26 │ ██████████████████████ │ 171,984,042 ( 1840 轮)            │
│   10-27 │ █████                  │  44,309,209 (  484 轮)            │
│   10-28 │ █████████              │  77,180,705 (  747 轮)            │
│   10-29 │                        │   2,419,790 (   60 轮)            │
└──────────────────────────────────────────────────────────────────────┘

💡 提示: 可通过 '--days 7'、'--range START END'、'--24h' 筛选区间；'--watch' 实时监控 (支持 -i 指定秒数)；'--web' 启动网页看板 (支持 -p 指定端口)；支持 '--data-dir' 自定义数据源。更多用法请查看 'agy-stats --help'。
```

### 2. Web 可视化看板 (`agy-stats --web`)

运行 `agy-stats --web` 将自动在默认浏览器中打开酷炫的深色极客风仪表盘：

- **KPI 卡片组**：实时统计总 Tokens 消耗、模型调用轮次、缓存读取量与缓存命中率百分比、输入/输出 Token 细分及占比。
- **动态图表联动**：
  - 各小时 / 每日 Token 消耗分布（输入、输出、缓存堆叠柱状图）。
  - Token 类别构成环形比例图。
- **活跃会话排行**：详细列出会话标题、会话 ID、交互轮数、Input/Output/Cache 明细及消耗进度条。
- **灵活周期切换**：一键切换 `近 24 小时 (默认)`、`今天`、`昨天`、`7日`、`30日` 或自选起止日期，支持 5s / 10s / 30s 自动刷新。

---

## ⚡ 一键安装与升级

### 方式一：Shell 一键脚本（推荐，无需环境配置）

```bash
curl -fsSL https://raw.githubusercontent.com/DeepJH/agy-stats/main/install.sh | bash
```

> **说明**：脚本将自动把独立可执行文件安装至 `~/.local/bin/agy-stats`。若该路径尚未加入系统环境变量，请将 `export PATH="$HOME/.local/bin:$PATH"` 追加到您的 `~/.bashrc` 或 `~/.zshrc` 中。

如需卸载，直接执行：
```bash
curl -fsSL https://raw.githubusercontent.com/DeepJH/agy-stats/main/install.sh | bash -s -- --uninstall
```

---

### 方式二：通过 Python 工具链安装

**通过 pipx (隔离环境，推荐):**
```bash
pipx install git+https://github.com/DeepJH/agy-stats.git
```

**通过 uv:**
```bash
uv tool install git+https://github.com/DeepJH/agy-stats.git
```

**通过 pip:**
```bash
pip install git+https://github.com/DeepJH/agy-stats.git
```

---

### 方式三：源码克隆本地安装

```bash
git clone https://github.com/DeepJH/agy-stats.git
cd agy-stats
pip install .
```

---

## 🚀 简单使用说明 (Quick Start)

安装完成后，直接在任意终端运行：

```bash
# 1. 查看 24h、7天、30天综合指标看板与近7天趋势图
agy-stats

# 2. 启动本地 Web 可视化看板（自动打开浏览器）
agy-stats --web

# 3. 终端持续刷新实时监控模式（类似 top / htop）
agy-stats --watch
```

---

## 📖 完整使用说明 (Full Usage)

### 命令行参数详解

```text
usage: agy-stats [-h] [--days DAYS] [--range START END] [--date DATE] [--24h]
                 [--web] [--port PORT] [--no-open] [--watch]
                 [--interval INTERVAL] [--data-dir DATA_DIR]
```

| 参数 | 缩写 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `--help` | `-h` | - | 显示完整帮助信息并退出 |
| `--days DAYS` | `-n` | 无 | 统计过去 N 天消耗 (如 `--days 7`, `--days 30`, `--days 1` 表示今天) |
| `--range START END` | `-r` | 无 | 统计指定自然日区间 (格式: `YYYY-MM-DD YYYY-MM-DD`) |
| `--date DATE` | `-d` | 无 | 统计单日明细 (支持 `YYYY-MM-DD`，或快捷关键词 `today`、`yesterday`) |
| `--24h` | - | - | 统计严格向前回溯 24 小时的消耗数据 |
| `--watch` | - | - | 终端持续循环刷新监控模式 |
| `--interval SEC` | `-i` | `3` | 终端持续刷新间隔秒数 (默认 3 秒) |
| `--web` | `-w` | - | 启动本地轻量 Web 可视化看板服务器 |
| `--port PORT` | `-p` | `5050` | 指定 Web 看板监听端口 |
| `--no-open` | - | - | 启动 Web 看板时不自动在浏览器中打开页面 |
| `--data-dir PATH`| - | `~/.gemini/antigravity-cli` | 自定义 Antigravity 数据根目录（支持多实例与容器挂载） |

---

### 高级使用场景示例

#### 1. 终端实时监控
在进行重度 Coding / 复杂 Agent 循环交互时，可以在分屏终端打开实时监控：
```bash
# 每 2 秒刷新一次近 24 小时监控
agy-stats --24h --watch -i 2

# 监控过去 7 天的每日消耗趋势
agy-stats --days 7 --watch
```

#### 2. 精确按自然日或区间核算
```bash
# 查看昨天的全天小时级分布明细
agy-stats --date yesterday

# 查看 2026 年国庆期间的消耗明细
agy-stats --range 2026-10-01 2026-10-07
```

#### 3. 指定端口启动 Web 看板并静默后台运行
```bash
# 使用 8080 端口启动 Web 服务且不自动弹窗
agy-stats --web --port 8080 --no-open
```

#### 4. 自定义数据路径与环境变量
若您的 Antigravity CLI 安装在自定义目录、WSL 挂载目录或多环境沙盒中：
```bash
# 方式 A: 命令行参数传参
agy-stats --data-dir /path/to/custom/antigravity-cli

# 方式 B: 设置环境变量
export ANTIGRAVITY_DATA_DIR="/path/to/custom/antigravity-cli"
agy-stats
```

---

## 🔒 工作原理与安全隐私承诺

1. **工作原理**：
   - 会话标题读取：解析 `$ANTIGRAVITY_DATA_DIR/conversation_summaries.db` SQLite 数据库。
   - Token 消耗统计：高效并发解析 `$ANTIGRAVITY_DATA_DIR/brain/*/ .system_generated/logs/transcript.jsonl` 日志中的 `input_tokens`、`output_tokens` 与 `cache_read_tokens` 字段。
2. **隐私与安全承诺**：
   - **零数据外泄**：代码库内不包含任何外部 HTTP 上传代码，不收集任何用户隐私、API Key 或代码内容。
   - **零文件修改**：对数据源执行严格的只读查询（Read-Only），绝不篡改用户的数据库或日志文件。
   - **完全合规**：符合 Google 服务条款（ToS）及通用数据安全标准。

---

## 🛠️ 本地开发与测试

运行本地单元测试：

```bash
git clone https://github.com/DeepJH/agy-stats.git
cd agy-stats
python3 -m unittest discover tests
```

---

## 📄 开源许可证

本项目基于 [Apache License 2.0](LICENSE) 开源。
欢迎提出 Issue 或 Pull Request 共同完善！
