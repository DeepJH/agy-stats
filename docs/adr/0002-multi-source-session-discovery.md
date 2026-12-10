# ADR 0002: 多数据源与 Orca 隔离会话目录自动聚合

- **日期**: 2026-12-10
- **状态**: 已实施

## 背景与原因排查

1. 用户反馈 `agy-stats` 在新版 `agy-cli`（当前系统版本 `1.5.25`）下统计不到最新消耗。
2. 经排查，`agy-cli` 的日志格式（`brain/<conversation-id>/.system_generated/logs/transcript.jsonl`）与数据库结构（`conversation_summaries.db`）在 `1.5.13` -> `1.5.25` 期间**并未失效**。
3. 实际失效原因是：**Orca 宿主环境（`~/.config/orca/agy-sessions/<session-hash>/`）为每个会话分配了独立的 `appDataDir`**，不再写入默认的 `~/.gemini/antigravity-cli/`；而 `agy-stats` 原逻辑仅扫描单一根目录，导致新会话数据全部漏统计。

## 决策

在保持 `resolve_paths()`、`get_overview_stats()`、`get_token_stats()`、`get_available_dates()` 与 `load_conversation_titles()` 原有单路径接口完全向后兼容的前提下：

1. 新增 `resolve_all_paths()`：
   - 未指定 `--data-dir` 且未设置 `ANTIGRAVITY_DATA_DIR` 时，自动聚合 `~/.gemini/antigravity-cli` 与 `~/.config/orca/agy-sessions/*` 下所有有效数据目录，并基于 `os.path.realpath` 去重。
   - 若显式传入 `--data-dir` 或 `ANTIGRAVITY_DATA_DIR` 为多会话父目录（如 `~/.config/orca/agy-sessions`），自动展开其有效子目录；若为单数据目录，则保持原行为仅读取该目录。
2. `DashboardHandler` 与 `--watch` 每次刷新重新调用 `resolve_all_paths()`，可实时发现新增的隔离会话。
