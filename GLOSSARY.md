# GLOSSARY (领域术语表)

本文档记录 `agy-stats` 项目中的核心领域模型术语与定义。

| 术语 | 英文对照 | 定义与说明 |
| :--- | :--- | :--- |
| **Antigravity CLI** | Antigravity CLI | Google 内部研发的下一代智能代码助理与 Agent CLI 工具。 |
| **Brain 日志** | Brain Logs | Antigravity 运行过程中在 `~/.gemini/antigravity-cli/brain/<conversation-id>/.system_generated/logs/transcript.jsonl` 生成的结构化会话与交互流水。 |
| **会话数据库** | Conversation Summaries DB | Antigravity 本地 SQLite 数据库，用于存储所有会话 ID 与对应的标题、摘要信息。 |
| **处理 Token 总量** | Grand Total Tokens | 单个周期内模型处理的所有 Token 总和，计算公式为：`Input Tokens + Output Tokens + Cache Read Tokens`。 |
| **输入 Token** | Input Tokens | 用户发出的 Prompt、注入上下文及系统提示词所消耗的非缓存输入 Token。 |
| **输出 Token** | Output Tokens | 模型思考（CoT/Thinking）与实际生成的文本、代码和工具调用所消耗的输出 Token。 |
| **缓存读取 Token** | Cache Read Tokens | 模型从长上下文前缀缓存（Prompt Cache）中命中的 Token 数量。 |
| **缓存命中率** | Cache Ratio | 缓存 Token 在总处理 Token 中的占比：`(Cache Tokens / Grand Total Tokens) * 100%`。 |
| **等宽终端对齐** | Visual Column Width Alignment | 通过计算 ASCII 字符（1列）、CJK 全角字符（2列）与 Unicode Emoji（2列）的视觉终端物理列宽，实现终端字符边框绝对等宽与无破损截断的技术。 |
| **交互式 Web 看板** | Interactive Web Dashboard | 内置由标准库 `http.server` 驱动的本地轻量数据可视化界面，通过静态 HTML/JS 和 Chart.js 堆叠图展现统计指标。 |
