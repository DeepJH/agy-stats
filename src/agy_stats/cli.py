#!/usr/bin/env python3
"""
agy-stats: Antigravity Token 消耗统计与可视化看板
- 100% 本地只读解析，绝不外发网络请求，完全符合 Google ToS。
- CLI 默认呈现 24小时、近7天、近30天 核心概览，趋势图与 Top 会话排行呈现近7天。
- Web 默认呈现近 24 小时，按钮顺序：24小时、今天、昨天、7日、30日，并支持自选起止区间。
- 终端严格感知 Unicode 宽字符与 Emoji；静默屏蔽 Linux/Chromium GTK 启动日志。
- 支持 ANTIGRAVITY_DATA_DIR 环境变量与 --data-dir 命令行参数自定义数据源目录。
"""

import argparse
import glob
import json
import os
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from collections import defaultdict
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOX_WIDTH = 70


def get_default_base_dir():
    """获取默认的 Antigravity 数据根目录"""
    return os.environ.get("ANTIGRAVITY_DATA_DIR", os.path.expanduser("~/.gemini/antigravity-cli"))


def get_default_orca_sessions_dir():
    """获取 Orca 托管的 Antigravity CLI 会话根目录"""
    return os.path.expanduser("~/.config/orca/agy-sessions")


def _is_data_dir(path):
    """判断目录是否为有效的 Antigravity 数据目录"""
    return (
        os.path.isdir(os.path.join(path, "brain"))
        or os.path.exists(os.path.join(path, "conversation_summaries.db"))
    )


def _expand_data_dir(path):
    """展开单个数据目录；若传入的是多会话父目录（如 agy-sessions），则展开其有效子目录"""
    d = os.path.expanduser(path)
    if _is_data_dir(d):
        return [d]
    if os.path.isdir(d):
        children = [
            c for c in sorted(glob.glob(os.path.join(d, "*")))
            if os.path.isdir(c) and _is_data_dir(c)
        ]
        if children:
            return children
    return [d]


def resolve_paths(custom_base_dir=None):
    """解析数据库和 brain 日志目录的绝对路径"""
    base_dir = os.path.expanduser(custom_base_dir) if custom_base_dir else get_default_base_dir()
    db_path = os.path.join(base_dir, "conversation_summaries.db")
    log_dir = os.path.join(base_dir, "brain")
    return db_path, log_dir


def resolve_all_paths(custom_base_dir=None):
    """解析所有有效数据源的 (db_path, log_dir) 列表，兼容新版 Orca 隔离会话目录"""
    if custom_base_dir:
        dirs = _expand_data_dir(custom_base_dir)
    elif "ANTIGRAVITY_DATA_DIR" in os.environ:
        dirs = _expand_data_dir(os.environ["ANTIGRAVITY_DATA_DIR"])
    else:
        dirs = []
        default_dir = os.path.expanduser("~/.gemini/antigravity-cli")
        if os.path.exists(default_dir):
            dirs.append(default_dir)
        orca_dir = get_default_orca_sessions_dir()
        if os.path.isdir(orca_dir):
            for c in sorted(glob.glob(os.path.join(orca_dir, "*"))):
                if os.path.isdir(c) and _is_data_dir(c):
                    dirs.append(c)
        if not dirs:
            dirs.append(default_dir)

    seen = set()
    result = []
    for d in dirs:
        real = os.path.realpath(d)
        if real in seen:
            continue
        seen.add(real)
        result.append((os.path.join(d, "conversation_summaries.db"), os.path.join(d, "brain")))
    return result


def _normalize_paths(paths, default_index):
    """将单个路径、路径列表或 None 统一归一化为路径列表"""
    if paths is None:
        return [pair[default_index] for pair in resolve_all_paths()]
    if isinstance(paths, str):
        return [paths]
    return list(paths)


def _collect_transcript_paths(log_dirs):
    """扫描多个 brain 日志目录并去重所有 transcript.jsonl 路径"""
    seen = set()
    paths = []
    for ld in log_dirs:
        if not ld:
            continue
        for p in glob.glob(os.path.join(ld, "*", ".system_generated", "logs", "transcript.jsonl")):
            real = os.path.realpath(p)
            if real in seen:
                continue
            seen.add(real)
            paths.append(p)
    return paths


# ---------------------------------------------------------------------------
# 字符显示宽度与终端对齐工具
# ---------------------------------------------------------------------------

def char_width(c):
    """计算单个字符在等宽终端下的显示宽度（列数）"""
    if ord(c) < 32 or (0x7F <= ord(c) < 0xA0):
        return 0
    ea = unicodedata.east_asian_width(c)
    if ea in ("W", "F"):
        return 2
    cp = ord(c)
    # Emoji 常见码点范围
    if (0x1F300 <= cp <= 0x1FAD6) or (0x2600 <= cp <= 0x27BF) or (0x2B50 <= cp <= 0x2B55):
        return 2
    return 1


def str_width(s):
    """计算字符串的终端视觉列宽"""
    return sum(char_width(c) for c in s)


def truncate_to_width(s, max_w, suffix=".."):
    """按视觉列宽截断字符串，确保不破坏对齐"""
    if str_width(s) <= max_w:
        return s
    target = max_w - str_width(suffix)
    cur_w = 0
    res = []
    for c in s:
        cw = char_width(c)
        if cur_w + cw > target:
            break
        res.append(c)
        cur_w += cw
    return "".join(res) + suffix


def pad_to_width(s, target_w, align="left"):
    """将字符串按终端列宽填充空格到指定宽度"""
    w = str_width(s)
    pad = max(0, target_w - w)
    if align == "right":
        return " " * pad + s
    elif align == "center":
        left = pad // 2
        right = pad - left
        return " " * left + s + " " * right
    return s + " " * pad


def box_line(s, inner_w=BOX_WIDTH):
    """生成带左右边框的终端行，确保整体视觉严格等宽"""
    return "│" + pad_to_width(s, inner_w) + "│"


def open_browser(url):
    """静默在后台打开系统浏览器，屏蔽 Chromium/Edge 在 Linux/GTK 下初始化产生的 stderr 报错"""
    try:
        subprocess.Popen(
            ["xdg-open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        return
    except Exception:
        pass

    try:
        import webbrowser
        null_fd = os.open(os.devnull, os.O_WRONLY)
        old_stderr = os.dup(2)
        try:
            os.dup2(null_fd, 2)
            webbrowser.open(url)
        finally:
            os.dup2(old_stderr, 2)
            os.close(old_stderr)
            os.close(null_fd)
    except Exception:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 数据层：日志扫描与 Token 统计
# ---------------------------------------------------------------------------

def load_conversation_titles(db_path=None):
    """读取 SQLite 中的会话 ID 对应标题（支持单个或多个数据库路径）"""
    db_paths = _normalize_paths(db_path, 0)
    titles = {}
    for path in db_paths:
        if path and os.path.exists(path):
            try:
                conn = sqlite3.connect(path)
                cur = conn.cursor()
                for row in cur.execute("SELECT conversation_id, title FROM conversation_summaries"):
                    if row[0] and row[1]:
                        titles[row[0]] = row[1]
                conn.close()
            except Exception:
                pass
    return titles


def get_available_dates(log_dir=None):
    """扫描所有日志，获取所有存在记录的日期列表（倒序）"""
    log_dirs = _normalize_paths(log_dir, 1)
    dates = set()
    for p in _collect_transcript_paths(log_dirs):
        try:
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    ts = d.get("created_at")
                    if ts:
                        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
                        dates.add(dt.strftime("%Y-%m-%d"))
        except Exception:
            pass
    return sorted(list(dates), reverse=True)


def get_overview_stats(db_path=None, log_dir=None):
    """单次扫描日志，同时高效计算 近24小时、近7天、近30天 的统计，且图为7天"""
    if db_path is None and log_dir is None:
        sources = resolve_all_paths()
        db_paths = [db for db, _ in sources]
        log_dirs = [ld for _, ld in sources]
    else:
        db_paths = _normalize_paths(db_path, 0)
        log_dirs = _normalize_paths(log_dir, 1)

    now_dt = datetime.now().astimezone()
    today_str = now_dt.strftime("%Y-%m-%d")
    cutoff_24h = now_dt - timedelta(hours=24)

    start_7d_dt = now_dt - timedelta(days=6)
    start_7d_str = start_7d_dt.strftime("%Y-%m-%d")

    start_30d_dt = now_dt - timedelta(days=29)
    start_30d_str = start_30d_dt.strftime("%Y-%m-%d")

    titles = load_conversation_titles(db_paths)

    # 初始化 7 日的按天槽位
    daily_7d = {}
    cur = start_7d_dt
    while cur.strftime("%Y-%m-%d") <= today_str:
        daily_7d[cur.strftime("%m-%d")] = {"input": 0, "output": 0, "cache": 0, "calls": 0}
        cur += timedelta(days=1)

    # 24小时指标
    s24_in = s24_out = s24_cac = s24_calls = 0
    sess_24h = defaultdict(lambda: {"input": 0, "output": 0, "cache": 0, "calls": 0, "title": "", "id": ""})

    # 7天指标
    s7_in = s7_out = s7_cac = s7_calls = 0
    sess_7d = defaultdict(lambda: {"input": 0, "output": 0, "cache": 0, "calls": 0, "title": "", "id": ""})

    # 30天指标
    s30_in = s30_out = s30_cac = s30_calls = 0
    sess_30d = defaultdict(lambda: {"input": 0, "output": 0, "cache": 0, "calls": 0, "title": "", "id": ""})

    paths = _collect_transcript_paths(log_dirs)
    for p in paths:
        parts = p.split(os.sep)
        sid = parts[-4] if len(parts) >= 4 else "unknown"
        try:
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    ts = d.get("created_at")
                    if not ts:
                        continue
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
                    day_str = dt.strftime("%Y-%m-%d")
                    day_key = dt.strftime("%m-%d")

                    inp = d.get("input_tokens", 0)
                    out = d.get("output_tokens", 0)
                    cac = d.get("cache_read_tokens", 0)
                    if not (inp or out or cac):
                        continue

                    # 近 24 小时判断
                    if cutoff_24h <= dt <= now_dt:
                        s24_in += inp
                        s24_out += out
                        s24_cac += cac
                        s24_calls += 1
                        sess_24h[sid]["input"] += inp
                        sess_24h[sid]["output"] += out
                        sess_24h[sid]["cache"] += cac
                        sess_24h[sid]["calls"] += 1
                        sess_24h[sid]["id"] = sid
                        sess_24h[sid]["title"] = titles.get(sid, sid[:8])

                    # 近 30 天判断
                    if start_30d_str <= day_str <= today_str:
                        s30_in += inp
                        s30_out += out
                        s30_cac += cac
                        s30_calls += 1
                        sess_30d[sid]["input"] += inp
                        sess_30d[sid]["output"] += out
                        sess_30d[sid]["cache"] += cac
                        sess_30d[sid]["calls"] += 1
                        sess_30d[sid]["id"] = sid
                        sess_30d[sid]["title"] = titles.get(sid, sid[:8])

                    # 近 7 天判断
                    if start_7d_str <= day_str <= today_str:
                        s7_in += inp
                        s7_out += out
                        s7_cac += cac
                        s7_calls += 1
                        if day_key in daily_7d:
                            daily_7d[day_key]["input"] += inp
                            daily_7d[day_key]["output"] += out
                            daily_7d[day_key]["cache"] += cac
                            daily_7d[day_key]["calls"] += 1

                        sess_7d[sid]["input"] += inp
                        sess_7d[sid]["output"] += out
                        sess_7d[sid]["cache"] += cac
                        sess_7d[sid]["calls"] += 1
                        sess_7d[sid]["id"] = sid
                        sess_7d[sid]["title"] = titles.get(sid, sid[:8])
        except Exception:
            pass

    grand_24h = s24_in + s24_out + s24_cac
    grand_7d = s7_in + s7_out + s7_cac
    grand_30d = s30_in + s30_out + s30_cac

    def format_sess_list(sess_dict, grand):
        res = []
        for sid, s in sess_dict.items():
            tot = s["input"] + s["output"] + s["cache"]
            res.append({
                "id": sid,
                "title": s["title"] if s["title"] else sid[:8],
                "input": s["input"],
                "output": s["output"],
                "cache": s["cache"],
                "total": tot,
                "calls": s["calls"],
                "percent": round((tot / grand * 100), 1) if grand > 0 else 0
            })
        res.sort(key=lambda x: x["total"], reverse=True)
        return res

    stats_24h = {
        "range_label": f"{cutoff_24h.strftime('%m-%d %H:%M')} ~ {now_dt.strftime('%m-%d %H:%M')}",
        "total_input": s24_in,
        "total_output": s24_out,
        "total_cache": s24_cac,
        "grand_total": grand_24h,
        "total_calls": s24_calls,
        "cache_ratio": round((s24_cac / grand_24h * 100), 1) if grand_24h > 0 else 0.0,
        "active_sessions_count": len(sess_24h),
    }

    stats_7d = {
        "range_label": f"{start_7d_str[5:]} ~ {today_str[5:]}",
        "now": now_dt.strftime("%H:%M:%S"),
        "total_input": s7_in,
        "total_output": s7_out,
        "total_cache": s7_cac,
        "grand_total": grand_7d,
        "total_calls": s7_calls,
        "cache_ratio": round((s7_cac / grand_7d * 100), 1) if grand_7d > 0 else 0.0,
        "active_sessions_count": len(sess_7d),
        "timeline": daily_7d,
        "sessions": format_sess_list(sess_7d, grand_7d)
    }

    stats_30d = {
        "range_label": f"{start_30d_str[5:]} ~ {today_str[5:]}",
        "total_input": s30_in,
        "total_output": s30_out,
        "total_cache": s30_cac,
        "grand_total": grand_30d,
        "total_calls": s30_calls,
        "cache_ratio": round((s30_cac / grand_30d * 100), 1) if grand_30d > 0 else 0.0,
        "active_sessions_count": len(sess_30d),
    }

    return stats_24h, stats_7d, stats_30d


def get_token_stats(mode="24h", target_date=None, days=7, start_date=None, end_date=None, db_path=None, log_dir=None):
    """
    通用 Token 统计方法：
    mode:
      - '24h': 近 24 小时 (按小时槽位，Web 默认)
      - 'date': 单个自然日 (按小时槽位 00:00 ~ 23:00)
      - 'days': 过去 N 天 (例如 7、30，多天按自然日槽位)
      - 'range': 指定起止日期 start_date ~ end_date (按自然日槽位)
    """
    if db_path is None and log_dir is None:
        sources = resolve_all_paths()
        db_paths = [db for db, _ in sources]
        log_dirs = [ld for _, ld in sources]
    else:
        db_paths = _normalize_paths(db_path, 0)
        log_dirs = _normalize_paths(log_dir, 1)

    now_dt = datetime.now().astimezone()
    today_local = now_dt.strftime("%Y-%m-%d")
    titles = load_conversation_titles(db_paths)

    granularity = "daily"
    slots = {}

    if mode == "24h":
        granularity = "hourly"
        cutoff_24h = now_dt - timedelta(hours=24)
        range_label = f"近 24 小时 ({cutoff_24h.strftime('%m-%d %H:%M')} ~ {now_dt.strftime('%m-%d %H:%M')})"
        cur_slot = cutoff_24h.replace(minute=0, second=0, microsecond=0)
        end_slot = now_dt.replace(minute=0, second=0, microsecond=0)
        while cur_slot <= end_slot:
            slots[cur_slot.strftime("%m-%d %H:00")] = {"input": 0, "output": 0, "cache": 0, "calls": 0}
            cur_slot += timedelta(hours=1)
    elif mode == "date":
        granularity = "hourly"
        if not target_date or target_date == "today":
            target_date = today_local
        elif target_date == "yesterday":
            target_date = (now_dt - timedelta(days=1)).strftime("%Y-%m-%d")
        range_label = f"指定日期: {target_date}"
        slots = {f"{h:02d}:00": {"input": 0, "output": 0, "cache": 0, "calls": 0} for h in range(24)}
    elif mode == "days":
        days = int(days) if days else 7
        if days == 1:
            granularity = "hourly"
            target_date = today_local
            range_label = f"今天 ({today_local})"
            slots = {f"{h:02d}:00": {"input": 0, "output": 0, "cache": 0, "calls": 0} for h in range(24)}
        else:
            granularity = "daily"
            start_date_dt = now_dt - timedelta(days=days - 1)
            start_date = start_date_dt.strftime("%Y-%m-%d")
            end_date = today_local
            range_label = f"过去 {days} 天 ({start_date} ~ {end_date})"
            cur = start_date_dt
            while cur.strftime("%Y-%m-%d") <= end_date:
                slots[cur.strftime("%m-%d")] = {"input": 0, "output": 0, "cache": 0, "calls": 0}
                cur += timedelta(days=1)
    elif mode == "range":
        if not start_date:
            start_date = today_local
        if not end_date:
            end_date = today_local
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        if start_date == end_date:
            granularity = "hourly"
            target_date = start_date
            range_label = f"指定日期: {start_date}"
            slots = {f"{h:02d}:00": {"input": 0, "output": 0, "cache": 0, "calls": 0} for h in range(24)}
        else:
            granularity = "daily"
            range_label = f"自选区间: {start_date} ~ {end_date}"
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            cur = start_dt
            while cur <= end_dt:
                slots[cur.strftime("%m-%d")] = {"input": 0, "output": 0, "cache": 0, "calls": 0}
                cur += timedelta(days=1)
    else:
        return get_token_stats(mode="24h", db_path=db_path, log_dir=log_dir)

    sessions = defaultdict(lambda: {"input": 0, "output": 0, "cache": 0, "calls": 0, "title": "", "id": ""})
    total_in, total_out, total_cache, total_calls = 0, 0, 0, 0

    paths = _collect_transcript_paths(log_dirs)

    for p in paths:
        parts = p.split(os.sep)
        sid = parts[-4] if len(parts) >= 4 else "unknown"
        try:
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    ts = d.get("created_at")
                    if not ts:
                        continue
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
                    rec_day = dt.strftime("%Y-%m-%d")

                    # 时间范围判定
                    if mode == "24h":
                        if dt < cutoff_24h or dt > now_dt:
                            continue
                        slot_key = dt.strftime("%m-%d %H:00")
                    elif mode == "date" or (mode in ("days", "range") and granularity == "hourly"):
                        if rec_day != target_date:
                            continue
                        slot_key = dt.strftime("%H:00")
                    else:  # daily 聚合
                        if not (start_date <= rec_day <= end_date):
                            continue
                        slot_key = dt.strftime("%m-%d")

                    inp = d.get("input_tokens", 0)
                    out = d.get("output_tokens", 0)
                    cac = d.get("cache_read_tokens", 0)
                    if inp or out or cac:
                        if slot_key not in slots:
                            slots[slot_key] = {"input": 0, "output": 0, "cache": 0, "calls": 0}

                        slots[slot_key]["input"] += inp
                        slots[slot_key]["output"] += out
                        slots[slot_key]["cache"] += cac
                        slots[slot_key]["calls"] += 1

                        sessions[sid]["input"] += inp
                        sessions[sid]["output"] += out
                        sessions[sid]["cache"] += cac
                        sessions[sid]["calls"] += 1
                        sessions[sid]["id"] = sid
                        sessions[sid]["title"] = titles.get(sid, sid[:8])

                        total_in += inp
                        total_out += out
                        total_cache += cac
                        total_calls += 1
        except Exception:
            pass

    grand_total = total_in + total_out + total_cache
    sess_list = []
    for sid, s in sessions.items():
        tot = s["input"] + s["output"] + s["cache"]
        sess_list.append({
            "id": sid,
            "title": s["title"] if s["title"] else sid[:8],
            "input": s["input"],
            "output": s["output"],
            "cache": s["cache"],
            "total": tot,
            "calls": s["calls"],
            "percent": round((tot / grand_total * 100), 1) if grand_total > 0 else 0
        })
    sess_list.sort(key=lambda x: x["total"], reverse=True)
    cache_ratio = round((total_cache / grand_total * 100), 1) if grand_total > 0 else 0.0

    return {
        "mode": mode,
        "granularity": granularity,
        "range_label": range_label,
        "now": now_dt.strftime("%H:%M:%S"),
        "total_input": total_in,
        "total_output": total_out,
        "total_cache": total_cache,
        "grand_total": grand_total,
        "total_calls": total_calls,
        "cache_ratio": cache_ratio,
        "active_sessions_count": len(sessions),
        "timeline": slots,
        "hourly": slots,
        "sessions": sess_list
    }


# ---------------------------------------------------------------------------
# 终端渲染层：默认 24h+7d+30d 看板 与 单周期看板（绝对等宽对齐）
# ---------------------------------------------------------------------------

def render_terminal_overview(s24h, s7, s30):
    """CLI 默认渲染：同时呈现 近24小时、近7天、近30天，趋势图呈现近7天"""
    lines = []
    lines.append("┌" + "─" * BOX_WIDTH + "┐")
    lines.append(box_line(f"  🚀 Antigravity Token 消耗统计 (概览)  [{s7['now']}]"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")

    # 1. 近 24 小时
    lines.append(box_line(f"  📌 近 24 小时 ({s24h['range_label']}):"))
    lines.append(box_line(f"    🌟 处理 Token: {s24h['grand_total']:>13,}   ⚡ 缓存读取: {s24h['cache_ratio']:>5.1f}%"))
    lines.append(box_line(f"    📥 输入 (Input): {s24h['total_input']:>11,}   📤 输出 (Output): {s24h['total_output']:>10,}"))
    lines.append(box_line(f"    🔄 模型交互轮次: {s24h['total_calls']:>10,} 次  👥 活跃会话: {s24h['active_sessions_count']:>15} 个"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")

    # 2. 近 7 天
    lines.append(box_line(f"  📌 近 7 天 ({s7['range_label']}):"))
    lines.append(box_line(f"    🌟 处理 Token: {s7['grand_total']:>13,}   ⚡ 缓存读取: {s7['cache_ratio']:>5.1f}%"))
    lines.append(box_line(f"    📥 输入 (Input): {s7['total_input']:>11,}   📤 输出 (Output): {s7['total_output']:>10,}"))
    lines.append(box_line(f"    🔄 模型交互轮次: {s7['total_calls']:>10,} 次  👥 活跃会话: {s7['active_sessions_count']:>15} 个"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")

    # 3. 近 30 天
    lines.append(box_line(f"  📌 近 30 天 ({s30['range_label']}):"))
    lines.append(box_line(f"    🌟 处理 Token: {s30['grand_total']:>13,}   ⚡ 缓存读取: {s30['cache_ratio']:>5.1f}%"))
    lines.append(box_line(f"    📥 输入 (Input): {s30['total_input']:>11,}   📤 输出 (Output): {s30['total_output']:>10,}"))
    lines.append(box_line(f"    🔄 模型交互轮次: {s30['total_calls']:>9,} 次  👥 活跃会话: {s30['active_sessions_count']:>14} 个"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")

    # 4. 图：近 7 天每日消耗分布
    lines.append(box_line("  📊 近 7 天每日消耗分布 (柱状图):"))
    timeline_items = list(s7["timeline"].items())
    max_tokens = max((v["input"] + v["output"] + v["cache"]) for _, v in timeline_items) if timeline_items else 0

    for day_label, v in timeline_items:
        tot = v["input"] + v["output"] + v["cache"]
        bar_len = int((tot / max_tokens) * 22) if max_tokens > 0 else 0
        bar = "█" * bar_len
        row = f"   {day_label} │ {pad_to_width(bar, 22)} │ {tot:>11,} ({v['calls']:>5} 轮)"
        lines.append(box_line(row))

    lines.append("└" + "─" * BOX_WIDTH + "┘")
    return "\n".join(lines)


def render_terminal_single(stats):
    """CLI 单周期明细看板（--days、--range、--date、--24h 专用）"""
    lines = []
    lines.append("┌" + "─" * BOX_WIDTH + "┐")
    lines.append(box_line(f"  🚀 Antigravity Token 消耗统计  [{stats['now']}]"))
    lines.append(box_line(f"  📌 统计范围: {stats['range_label']}"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")
    lines.append(box_line(f"  🌟 处理 Token 总计: {stats['grand_total']:>16,} Tokens"))
    lines.append(box_line(f"  📥 输入 (Input):    {stats['total_input']:>16,} Tokens"))
    lines.append(box_line(f"  📤 输出 (Output):   {stats['total_output']:>16,} Tokens"))
    lines.append(box_line(f"  ⚡ 缓存读取:        {stats['total_cache']:>16,} Tokens (占比: {stats['cache_ratio']:>4.1f}%)"))
    lines.append(box_line(f"  🔄 模型调用轮次:    {stats['total_calls']:>16,} 次   (活跃会话: {stats['active_sessions_count']} 个)"))
    lines.append("├" + "─" * BOX_WIDTH + "┤")

    chart_title = "📊 每日消耗分布 (柱状图):" if stats["granularity"] == "daily" else "📊 消耗分布 (柱状图):"
    lines.append(box_line(f"  {chart_title}"))

    timeline = stats["timeline"]
    if len(timeline) > 14:
        active_items = [(k, v) for k, v in timeline.items() if v["calls"] > 0]
    else:
        active_items = list(timeline.items())

    if active_items:
        max_tokens = max((v["input"] + v["output"] + v["cache"]) for _, v in active_items)
        for slot_label, v in active_items:
            tot = v["input"] + v["output"] + v["cache"]
            bar_len = int((tot / max_tokens) * 22) if max_tokens > 0 else 0
            bar = "█" * bar_len
            row = f"   {slot_label} │ {pad_to_width(bar, 22)} │ {tot:>11,} ({v['calls']:>5} 轮)"
            lines.append(box_line(row))
    else:
        lines.append(box_line("   (该时间段内暂无调用记录)"))

    lines.append("└" + "─" * BOX_WIDTH + "┘")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Web 模板与 HTTP 响应处理
# ---------------------------------------------------------------------------

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Antigravity Token 统计看板 (agy-stats)</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --primary: #38bdf8;
      --accent: #a855f7;
      --success: #10b981;
      --warning: #f59e0b;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 24px;
      min-height: 100vh;
    }
    .container { max-width: 1280px; margin: 0 auto; }
    header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      margin-bottom: 20px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--border);
    }
    .brand { display: flex; align-items: center; gap: 12px; }
    .brand h1 { font-size: 22px; font-weight: 700; }
    .badge {
      background: rgba(56, 189, 248, 0.15);
      color: var(--primary);
      padding: 4px 12px;
      border-radius: 9999px;
      font-size: 13px;
      font-weight: 600;
    }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
      background: rgba(30, 41, 59, 0.7);
      padding: 10px 16px;
      border-radius: 10px;
      border: 1px solid var(--border);
      margin-bottom: 24px;
    }
    .btn-group { display: inline-flex; border-radius: 8px; overflow: hidden; border: 1px solid var(--border); }
    .btn-toggle {
      background: var(--card);
      color: var(--text-muted);
      border: none;
      padding: 6px 14px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.2s;
    }
    .btn-toggle:not(:last-child) { border-right: 1px solid var(--border); }
    .btn-toggle.active { background: var(--primary); color: #0f172a; }
    .btn-toggle:hover:not(.active) { color: var(--text); background: #334155; }
    .date-picker {
      background: var(--card);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 5px 10px;
      border-radius: 6px;
      font-size: 13px;
      outline: none;
    }
    .btn {
      background: var(--primary);
      color: #0f172a;
      border: none;
      padding: 7px 14px;
      border-radius: 6px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.2s;
    }
    .btn:hover { opacity: 0.9; }
    select {
      background: var(--card);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 5px 10px;
      border-radius: 6px;
      font-size: 13px;
      outline: none;
    }
    .grid-kpi {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 16px;
      margin-bottom: 24px;
    }
    .kpi-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
    }
    .kpi-title { font-size: 13px; font-weight: 600; color: var(--text-muted); margin-bottom: 8px; }
    .kpi-value { font-size: 26px; font-weight: 800; font-family: ui-monospace, monospace; }
    .kpi-sub { font-size: 12px; color: var(--text-muted); margin-top: 6px; }
    .grid-charts {
      display: grid;
      grid-template-columns: 2fr 1fr;
      gap: 20px;
      margin-bottom: 24px;
    }
    @media (max-width: 900px) { .grid-charts { grid-template-columns: 1fr; } }
    .chart-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
    }
    .chart-header { margin-bottom: 16px; font-size: 15px; font-weight: 700; }
    .table-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
      overflow-x: auto;
    }
    table { width: 100%; border-collapse: collapse; text-align: left; }
    th {
      font-size: 12px;
      color: var(--text-muted);
      border-bottom: 1px solid var(--border);
      padding: 10px 12px;
      text-transform: uppercase;
    }
    td { padding: 12px; border-bottom: 1px solid rgba(51, 65, 85, 0.4); font-size: 13px; }
    tr:hover { background: rgba(255, 255, 255, 0.02); }
    .mono { font-family: ui-monospace, monospace; font-variant-numeric: tabular-nums; }
    .progress-bar-bg {
      background: #334155;
      height: 6px;
      border-radius: 3px;
      overflow: hidden;
      margin-top: 4px;
    }
    .progress-bar-fill { height: 100%; background: var(--primary); border-radius: 3px; }
    .status-dot {
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--success);
      margin-right: 6px;
      animation: pulse 2s infinite;
    }
    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>⚡ Antigravity Token 看板</h1>
        <span class="badge" id="rangeBadge">近 24 小时</span>
      </div>
      <div style="display: flex; align-items: center; gap: 16px;">
        <span style="font-size: 13px; color: var(--text-muted);">
          <span class="status-dot"></span><span id="lastUpdated">同步中...</span>
        </span>
        <button class="btn" onclick="fetchData()">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21 2v6h-6M3 12a9 9 0 0 1 15-6.7L21 8M3 22v-6h6M21 12a9 9 0 0 1-15 6.7L3 16"/></svg>
          立即刷新
        </button>
      </div>
    </header>

    <!-- 工具栏：24小时(默认)、今天、昨天、7日、30日 与 自定义起止区间 -->
    <div class="toolbar">
      <div style="font-size: 13px; font-weight: 600; color: var(--text-muted);">统计周期:</div>
      <div class="btn-group">
        <button class="btn-toggle active" id="btn24h" onclick="setMode('24h')">近 24 小时 (默认)</button>
        <button class="btn-toggle" id="btnToday" onclick="setMode('today')">今天</button>
        <button class="btn-toggle" id="btnYesterday" onclick="setMode('yesterday')">昨天</button>
        <button class="btn-toggle" id="btn7d" onclick="setMode('days', 7)">7日</button>
        <button class="btn-toggle" id="btn30d" onclick="setMode('days', 30)">30日</button>
      </div>

      <div style="display: flex; align-items: center; gap: 8px; margin-left: 8px;">
        <span style="font-size: 13px; color: var(--text-muted);">自选区间:</span>
        <input type="date" id="startDate" class="date-picker">
        <span style="color: var(--text-muted); font-size: 13px;">至</span>
        <input type="date" id="endDate" class="date-picker">
        <button class="btn" style="padding: 5px 12px; font-size: 12px;" onclick="applyCustomRange()">查询</button>
      </div>

      <div style="margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-muted);">
        <label>自动刷新:</label>
        <select id="refreshInterval">
          <option value="0">关闭</option>
          <option value="5" selected>每 5 秒</option>
          <option value="10">每 10 秒</option>
          <option value="30">每 30 秒</option>
        </select>
      </div>
    </div>

    <!-- KPI 卡片 -->
    <div class="grid-kpi">
      <div class="kpi-card" style="border-left: 4px solid var(--primary);">
        <div class="kpi-title">处理 Tokens 总计</div>
        <div class="kpi-value" id="grandTotal" style="color: var(--primary);">--</div>
        <div class="kpi-sub" id="totalCalls">-- 次模型交互</div>
      </div>
      <div class="kpi-card" style="border-left: 4px solid var(--accent);">
        <div class="kpi-title">⚡ 缓存读取 (Cache Read)</div>
        <div class="kpi-value" id="cacheTokens" style="color: var(--accent);">--</div>
        <div class="kpi-sub" id="cacheRatio">缓存命中率: --%</div>
      </div>
      <div class="kpi-card" style="border-left: 4px solid #60a5fa;">
        <div class="kpi-title">📥 输入 (Input) Tokens</div>
        <div class="kpi-value" id="inputTokens" style="color: #60a5fa;">--</div>
        <div class="kpi-sub" id="inputPercent">占比: --%</div>
      </div>
      <div class="kpi-card" style="border-left: 4px solid var(--success);">
        <div class="kpi-title">📤 输出 (Output) Tokens</div>
        <div class="kpi-value" id="outputTokens" style="color: var(--success);">--</div>
        <div class="kpi-sub" id="outputPercent">占比: --%</div>
      </div>
    </div>

    <!-- 图表区域 -->
    <div class="grid-charts">
      <div class="chart-card">
        <div class="chart-header" id="chartHeader">📊 24 小时各小时 Token 消耗分布 (堆叠柱状图)</div>
        <div style="height: 280px; position: relative;">
          <canvas id="timelineChart"></canvas>
        </div>
      </div>
      <div class="chart-card">
        <div class="chart-header">🍩 Token 构成比例</div>
        <div style="height: 280px; position: relative; display: flex; align-items: center; justify-content: center;">
          <canvas id="ratioChart"></canvas>
        </div>
      </div>
    </div>

    <!-- 会话表格 -->
    <div class="table-card">
      <div class="chart-header" style="margin-bottom: 16px;">🏆 活跃会话消耗排行 (<span id="sessionCount">0</span>)</div>
      <table>
        <thead>
          <tr>
            <th style="width: 36%;">会话名称</th>
            <th style="text-align: right;">交互轮数</th>
            <th style="text-align: right;">输入 (Input)</th>
            <th style="text-align: right;">输出 (Output)</th>
            <th style="text-align: right;">缓存读取 (Cache)</th>
            <th style="text-align: right; width: 22%;">总消耗 (占比)</th>
          </tr>
        </thead>
        <tbody id="sessionTableBody">
          <tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">加载中...</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <script>
    let currentMode = '24h';
    let currentDays = 7;
    let customStart = '';
    let customEnd = '';
    let targetDate = '';
    let timelineChartInstance = null;
    let ratioChartInstance = null;
    let refreshTimer = null;

    function formatNumber(num) {
      return (num || 0).toLocaleString();
    }

    function setMode(mode, val) {
      currentMode = mode;
      document.querySelectorAll('.btn-toggle').forEach(b => b.classList.remove('active'));

      if (mode === '24h') {
        document.getElementById('btn24h').classList.add('active');
      } else if (mode === 'today') {
        targetDate = 'today';
        document.getElementById('btnToday').classList.add('active');
      } else if (mode === 'yesterday') {
        targetDate = 'yesterday';
        document.getElementById('btnYesterday').classList.add('active');
      } else if (mode === 'days') {
        currentDays = val;
        if (val === 7) document.getElementById('btn7d').classList.add('active');
        if (val === 30) document.getElementById('btn30d').classList.add('active');
      }
      fetchData();
    }

    function applyCustomRange() {
      const start = document.getElementById('startDate').value;
      const end = document.getElementById('endDate').value;
      if (!start || !end) {
        alert('请选择完整的起始与结束日期');
        return;
      }
      if (start > end) {
        alert('起始日期不能晚于结束日期');
        return;
      }
      currentMode = 'range';
      customStart = start;
      customEnd = end;
      document.querySelectorAll('.btn-toggle').forEach(b => b.classList.remove('active'));
      fetchData();
    }

    async function fetchData() {
      let url = '/api/stats?mode=' + encodeURIComponent(currentMode);
      if (currentMode === 'days') {
        url += '&days=' + encodeURIComponent(currentDays);
      } else if (currentMode === 'range') {
        url += '&start=' + encodeURIComponent(customStart) + '&end=' + encodeURIComponent(customEnd);
      } else if (currentMode === 'today' || currentMode === 'yesterday') {
        url = '/api/stats?mode=date&date=' + encodeURIComponent(currentMode);
      } else if (currentMode === 'date') {
        url += '&date=' + encodeURIComponent(targetDate);
      }

      try {
        const res = await fetch(url);
        const data = await res.json();
        renderDashboard(data);
      } catch (err) {
        console.error("加载数据失败:", err);
      }
    }

    function renderDashboard(data) {
      document.getElementById('rangeBadge').innerText = data.range_label;
      document.getElementById('lastUpdated').innerText = '最后同步: ' + data.now;
      
      document.getElementById('grandTotal').innerText = formatNumber(data.grand_total);
      document.getElementById('totalCalls').innerText = `${formatNumber(data.total_calls)} 次模型交互 (${data.active_sessions_count} 个会话)`;
      
      document.getElementById('cacheTokens').innerText = formatNumber(data.total_cache);
      document.getElementById('cacheRatio').innerText = `缓存命中率: ${data.cache_ratio}%`;

      document.getElementById('inputTokens').innerText = formatNumber(data.total_input);
      const inPct = data.grand_total > 0 ? ((data.total_input / data.grand_total) * 100).toFixed(1) : 0;
      document.getElementById('inputPercent').innerText = `占比: ${inPct}%`;

      document.getElementById('outputTokens').innerText = formatNumber(data.total_output);
      const outPct = data.grand_total > 0 ? ((data.total_output / data.grand_total) * 100).toFixed(1) : 0;
      document.getElementById('outputPercent').innerText = `占比: ${outPct}%`;

      document.getElementById('sessionCount').innerText = data.sessions.length;

      // 动态更新柱状图标题
      document.getElementById('chartHeader').innerText = data.granularity === 'daily'
        ? '📊 每日 Token 消耗分布 (堆叠柱状图)'
        : '📊 各小时 Token 消耗分布 (堆叠柱状图)';

      // 渲染柱状图
      const timeline = data.timeline || data.hourly || {};
      const labels = Object.keys(timeline);
      const cacheData = labels.map(k => timeline[k].cache);
      const inputData = labels.map(k => timeline[k].input);
      const outputData = labels.map(k => timeline[k].output);

      if (!timelineChartInstance) {
        const ctx = document.getElementById('timelineChart').getContext('2d');
        timelineChartInstance = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: labels,
            datasets: [
              { label: '缓存读取 (Cache)', data: cacheData, backgroundColor: '#a855f7', stack: 'stack0' },
              { label: '输入 (Input)', data: inputData, backgroundColor: '#38bdf8', stack: 'stack0' },
              { label: '输出 (Output)', data: outputData, backgroundColor: '#10b981', stack: 'stack0' }
            ]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
              x: { stacked: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8', maxRotation: 45 } },
              y: { stacked: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' } }
            },
            plugins: {
              legend: { position: 'top', labels: { color: '#f8fafc', boxWidth: 12 } }
            }
          }
        });
      } else {
        timelineChartInstance.data.labels = labels;
        timelineChartInstance.data.datasets[0].data = cacheData;
        timelineChartInstance.data.datasets[1].data = inputData;
        timelineChartInstance.data.datasets[2].data = outputData;
        timelineChartInstance.update();
      }

      // 渲染环形图
      if (!ratioChartInstance) {
        const ctx2 = document.getElementById('ratioChart').getContext('2d');
        ratioChartInstance = new Chart(ctx2, {
          type: 'doughnut',
          data: {
            labels: ['缓存读取 (Cache)', '输入 (Input)', '输出 (Output)'],
            datasets: [{
              data: [data.total_cache, data.total_input, data.total_output],
              backgroundColor: ['#a855f7', '#38bdf8', '#10b981'],
              borderWidth: 0
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: 'bottom', labels: { color: '#f8fafc', boxWidth: 12 } }
            }
          }
        });
      } else {
        ratioChartInstance.data.datasets[0].data = [data.total_cache, data.total_input, data.total_output];
        ratioChartInstance.update();
      }

      // 渲染会话表格
      const tbody = document.getElementById('sessionTableBody');
      if (data.sessions.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">所选时间段内暂无调用记录</td></tr>';
        return;
      }

      tbody.innerHTML = data.sessions.map(s => `
        <tr>
          <td>
            <div style="font-weight: 600; color: #f8fafc;">${s.title}</div>
            <div style="font-size: 11px; color: var(--text-muted); font-family: monospace;">${s.id}</div>
          </td>
          <td style="text-align: right;" class="mono">${formatNumber(s.calls)}</td>
          <td style="text-align: right;" class="mono">${formatNumber(s.input)}</td>
          <td style="text-align: right;" class="mono">${formatNumber(s.output)}</td>
          <td style="text-align: right;" class="mono" style="color: #c084fc;">${formatNumber(s.cache)}</td>
          <td style="text-align: right;">
            <div class="mono" style="font-weight: 700; color: var(--primary);">${formatNumber(s.total)} (${s.percent}%)</div>
            <div class="progress-bar-bg">
              <div class="progress-bar-fill" style="width: ${s.percent}%;"></div>
            </div>
          </td>
        </tr>
      `).join('');
    }

    function setupAutoRefresh() {
      if (refreshTimer) clearInterval(refreshTimer);
      const sec = parseInt(document.getElementById('refreshInterval').value, 10);
      if (sec > 0) {
        refreshTimer = setInterval(fetchData, sec * 1000);
      }
    }

    document.getElementById('refreshInterval').addEventListener('change', setupAutoRefresh);

    // 初始化日期控件
    const todayStr = new Date().toLocaleDateString('en-CA');
    document.getElementById('endDate').value = todayStr;
    document.getElementById('endDate').max = todayStr;
    document.getElementById('startDate').max = todayStr;
    const d7 = new Date();
    d7.setDate(d7.getDate() - 6);
    document.getElementById('startDate').value = d7.toLocaleDateString('en-CA');

    fetchData();
    setupAutoRefresh();
  </script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    custom_data_dir = None

    def do_GET(self):
        sources = resolve_all_paths(self.custom_data_dir)
        db_paths = [db for db, _ in sources]
        log_dirs = [ld for _, ld in sources]
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/stats":
            qs = urllib.parse.parse_qs(parsed.query)
            mode = qs.get("mode", ["24h"])[0]
            days = int(qs.get("days", [7])[0]) if "days" in qs else 7
            target_date = qs.get("date", [None])[0]
            start_date = qs.get("start", [None])[0]
            end_date = qs.get("end", [None])[0]

            stats = get_token_stats(
                mode=mode,
                target_date=target_date,
                days=days,
                start_date=start_date,
                end_date=end_date,
                db_path=db_paths,
                log_dir=log_dirs
            )
            body = json.dumps(stats).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/dates":
            dates = get_available_dates(log_dirs)
            body = json.dumps(dates).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
        else:
            body = HTML_TEMPLATE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, format, *args):
        return


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Antigravity Token 消耗统计与可视化看板 (agy-stats)"
    )
    parser.add_argument("--days", "-n", type=int, default=None,
                        help="统计过去 N 天消耗 (如 --days 7, --days 30)")
    parser.add_argument("--range", "-r", nargs=2, metavar=("START", "END"), default=None,
                        help="统计指定自然日区间 (格式: YYYY-MM-DD YYYY-MM-DD)")
    parser.add_argument("--date", "-d", type=str, default=None,
                        help="指定单日统计 (格式: YYYY-MM-DD，或关键字 'today'、'yesterday')")
    parser.add_argument("--24h", dest="hours24", action="store_true",
                        help="统计近 24 小时")
    parser.add_argument("--web", "-w", action="store_true",
                        help="启动本地 Web 可视化看板 (支持图表、时间段筛选与自动刷新)")
    parser.add_argument("--port", "-p", type=int, default=5050,
                        help="Web 看板端口 (默认 5050)")
    parser.add_argument("--no-open", action="store_true",
                        help="启动 Web 服务但不自动在浏览器中打开")
    parser.add_argument("--watch", action="store_true",
                        help="在终端持续循环刷新")
    parser.add_argument("--interval", "-i", type=int, default=3,
                        help="终端持续刷新间隔秒数 (默认 3s)")
    parser.add_argument("--data-dir", type=str, default=None,
                        help="自定义 Antigravity 数据根目录 (默认自动聚合 ~/.gemini/antigravity-cli 与 ~/.config/orca/agy-sessions/*，或读取 $ANTIGRAVITY_DATA_DIR)")
    args = parser.parse_args()

    sources = resolve_all_paths(args.data_dir)
    db_path = [db for db, _ in sources]
    log_dir = [ld for _, ld in sources]

    if args.web:
        DashboardHandler.custom_data_dir = args.data_dir
        server_address = ("127.0.0.1", args.port)
        try:
            httpd = ThreadingHTTPServer(server_address, DashboardHandler)
        except OSError:
            print(f"❌ 端口 {args.port} 被占用，请使用 --port 指定其他端口")
            sys.exit(1)

        url = f"http://127.0.0.1:{args.port}"
        print("=" * 64)
        print("🚀 Antigravity Token 统计看板 (agy-stats) 已启动!")
        print(f"🌐 访问地址: {url}")
        print("📌 默认展示: 近 24 小时 (可在页面头部随时切换今天、昨天、7日、30日或自选区间)")
        print("⚡ 特性: 100% 本地只读解析 | 支持图表 | 完美边框对齐 | 支持平滑自动刷新")
        print("💡 按 Ctrl+C 停止服务")
        print("=" * 64)

        if not args.no_open:
            open_browser(url)

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n看板服务已退出。")
            httpd.server_close()
    elif args.watch:
        try:
            while True:
                sources = resolve_all_paths(args.data_dir)
                db_path = [db for db, _ in sources]
                log_dir = [ld for _, ld in sources]
                sys.stdout.write("\033[2J\033[H")
                if args.days:
                    stats = get_token_stats(mode="days", days=args.days, db_path=db_path, log_dir=log_dir)
                    print(render_terminal_single(stats))
                elif args.range:
                    stats = get_token_stats(mode="range", start_date=args.range[0], end_date=args.range[1], db_path=db_path, log_dir=log_dir)
                    print(render_terminal_single(stats))
                elif args.date:
                    stats = get_token_stats(mode="date", target_date=args.date, db_path=db_path, log_dir=log_dir)
                    print(render_terminal_single(stats))
                elif args.hours24:
                    stats = get_token_stats(mode="24h", db_path=db_path, log_dir=log_dir)
                    print(render_terminal_single(stats))
                else:
                    s24h, s7, s30 = get_overview_stats(db_path=db_path, log_dir=log_dir)
                    print(render_terminal_overview(s24h, s7, s30))

                print(f"\n[终端实时监控中... 每 {args.interval} 秒刷新一次，按 Ctrl+C 退出]")
                sys.stdout.flush()
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\n监控已退出。")
    else:
        # CLI 单次输出
        if args.days:
            stats = get_token_stats(mode="days", days=args.days, db_path=db_path, log_dir=log_dir)
            print(render_terminal_single(stats))
        elif args.range:
            stats = get_token_stats(mode="range", start_date=args.range[0], end_date=args.range[1], db_path=db_path, log_dir=log_dir)
            print(render_terminal_single(stats))
        elif args.date:
            stats = get_token_stats(mode="date", target_date=args.date, db_path=db_path, log_dir=log_dir)
            print(render_terminal_single(stats))
        elif args.hours24:
            stats = get_token_stats(mode="24h", db_path=db_path, log_dir=log_dir)
            print(render_terminal_single(stats))
        else:
            # 默认无参数：输出 24h + 近7天 + 近30天 概况看板，图和排行为 7 天
            s24h, s7, s30 = get_overview_stats(db_path=db_path, log_dir=log_dir)
            print(render_terminal_overview(s24h, s7, s30))
            print("\n💡 提示: 可通过 '--days 7'、'--range START END'、'--24h' 筛选区间；'--watch' 实时监控 (支持 -i 指定秒数)；'--web' 启动网页看板 (支持 -p 指定端口)；支持 '--data-dir' 自定义数据源。更多用法请查看 'agy-stats --help'。")


if __name__ == "__main__":
    main()
