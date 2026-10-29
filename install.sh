#!/usr/bin/env bash
#
# agy-stats 一键安装与卸载脚本
# 项目地址: https://github.com/DeepJH/agy-stats
# 开源许可证: Apache-2.0
#

set -e

REPO_RAW_URL="https://raw.githubusercontent.com/DeepJH/agy-stats/main/src/agy_stats/cli.py"
INSTALL_DIR="${BIN_DIR:-$HOME/.local/bin}"
TARGET_BIN="${INSTALL_DIR}/agy-stats"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 卸载逻辑
if [ "$1" = "--uninstall" ] || [ "$1" = "-u" ]; then
    echo -e "${YELLOW}正在卸载 agy-stats...${NC}"
    if [ -f "$TARGET_BIN" ]; then
        rm -f "$TARGET_BIN"
        echo -e "${GREEN}✅ agy-stats 已成功从 ${TARGET_BIN} 移除。${NC}"
    else
        echo -e "${BLUE}ℹ️ 未在 ${TARGET_BIN} 找到已安装的 agy-stats。${NC}"
    fi
    exit 0
fi

echo -e "${BLUE}====================================================${NC}"
echo -e "${BLUE}  🚀 安装 agy-stats (Antigravity Token 消耗统计看屏) ${NC}"
echo -e "${BLUE}====================================================${NC}"

# 1. 检查 Python 3
if ! command -v python3 &>/dev/null; then
    echo -e "${RED}❌ 错误: 未检测到 Python 3。请先安装 Python 3.8+ 后重试。${NC}"
    exit 1
fi

PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo -e "${GREEN}✓ 检测到 Python 版本: ${PY_VER}${NC}"

# 2. 准备安装目录
mkdir -p "$INSTALL_DIR"

# 3. 下载或复制可执行脚本
echo -e "📥 正在获取最新版本的 agy-stats..."

# 如果在本地仓库根目录下运行 install.sh，优先直接安装本地源码
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
if [ -f "${SCRIPT_DIR}/src/agy_stats/cli.py" ]; then
    cp "${SCRIPT_DIR}/src/agy_stats/cli.py" "$TARGET_BIN"
else
    if command -v curl &>/dev/null; then
        curl -fsSL "$REPO_RAW_URL" -o "$TARGET_BIN"
    elif command -v wget &>/dev/null; then
        wget -qO "$TARGET_BIN" "$REPO_RAW_URL"
    else
        echo -e "${RED}❌ 错误: 需要 curl 或 wget 来下载脚本。${NC}"
        exit 1
    fi
fi

# 4. 赋予可执行权限
chmod +x "$TARGET_BIN"

echo -e "${GREEN}✅ 安装成功! 可执行文件位于: ${TARGET_BIN}${NC}"

# 5. 检查 PATH
if [[ ":$PATH:" != *":$INSTALL_DIR:"* ]]; then
    echo -e "${YELLOW}⚠️ 警告: ${INSTALL_DIR} 似乎尚未添加到您的系统环境变量 PATH 中。${NC}"
    echo -e "   建议将以下配置追加到您的 Shell 配置文件 (如 ~/.bashrc 或 ~/.zshrc):"
    echo -e "   ${BLUE}export PATH=\"\$HOME/.local/bin:\$PATH\"${NC}"
    echo -e "   然后执行: ${BLUE}source ~/.bashrc${NC} 或重新开启终端。"
else
    echo -e "${GREEN}✓ PATH 检查通过!${NC}"
fi

echo -e "${BLUE}----------------------------------------------------${NC}"
echo -e "🎉 现在您可以直接在任意终端运行:"
echo -e "   ${GREEN}agy-stats${NC}         # 查看 24小时 / 7天 / 30天 概览与柱状图"
echo -e "   ${GREEN}agy-stats --watch${NC} # 终端实时循环监控"
echo -e "   ${GREEN}agy-stats --web${NC}   # 启动 Web 可视化看板"
echo -e "${BLUE}====================================================${NC}"
