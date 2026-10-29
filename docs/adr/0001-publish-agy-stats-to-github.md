# 0001. 发布 agy-stats 到 GitHub 公开仓库与架构设计

- **状态**: Accepted
- **日期**: 2026-10-29
- **决策者**: DeepJH & Antigravity Agent

---

## 背景与问题陈述 (Context)

本地开发的 `agy-stats` 是针对 Antigravity 交互日志进行 Token 消耗监控与可视化的轻量实用工具。为便于更多开发者使用与分享，需要将其从本地单脚本转化为结构正规的开源工程，发布到 GitHub 公开仓库，提供一键安装体验，并在保留极致极简（零三方依赖）特性的同时保证多环境兼容性。

---

## 决策内容 (Decision)

1. **开源协议与归属**:
   - 目标仓库为 `https://github.com/DeepJH/agy-stats`，归属于 `DeepJH`。
   - 采用国际通用的 **Apache License 2.0 (Apache-2.0)** 开源许可证。

2. **双轨分发架构**:
   - **Shell 一键安装轨**：根目录提供 `install.sh`，支持用户通过 `curl -fsSL ... | bash` 直接一键安装可执行文件到 `~/.local/bin/agy-stats`。
   - **Python 标准工程轨**：采用 PEP 621 标准规范的 `pyproject.toml`，将源码模块化放置在 `src/agy_stats/`，提供 `agy-stats` entrypoint，支持 `pipx`、`uv`、`pip` 多种包管理体系。

3. **零外部三方依赖与合规承诺**:
   - 坚持 100% 仅使用 Python 标准库，不引入任何 pip 外部依赖。
   - 100% 本地只读解析用户历史日志，绝不发起到外部服务器的网络请求，符合 Google ToS。

4. **环境可配置性**:
   - 引入 `ANTIGRAVITY_DATA_DIR` 环境变量与 `--data-dir` 参数，允许在 Docker 容器、WSL 或特殊目录结构下灵活自定义数据路径。

5. **Orca 本地集成**:
   - 本地构建完成后，通过 `orca repo add` 将仓库注册到本地 Orca 项目库中，方便后续在 Orca 中协同管理。

---

## 结果与影响 (Consequences)

- **正面收益**:
  - 用户安装极其丝滑，仅需一条 curl 命令或 pipx 即可安装运行。
  - 完全离线安全，用户无任何隐私安全泄露担忧。
  - 具备完善的单元测试和规范的项目元数据。
- **潜在代价**:
  - Web 前端看板的 Chart.js 采用公共 CDN 引入；若在纯无网络离线环境下启动 `--web`，需确保浏览器已有 CDN 缓存或优先使用功能同样强大的 CLI 终端看板。
