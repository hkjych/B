# -*- coding: utf-8 -*-
"""抓取任务收尾汇总通知（Telegram 消息 + Actions 运行摘要）。

整个 job 跑完后只发一条 Telegram 消息：

    ✅ SmartSub 抓取完成

    抓取 1823 个 · 0.63 MB

    🕐 开始: 04:52
    ⌛ 耗时: 33 分 42 秒

    运行详情                ← 四个字即超链接

同时把同一份统计报告以 Markdown 写进 GITHUB_STEP_SUMMARY，
GitHub Actions 运行页的 Summary 区会直接显示（运行完成即见）：

    ## ✅ SmartSub 抓取完成

    **抓取 1823 个 · 0.63 MB**

    🕐 开始: 18:53

    ⌛ 耗时: 15 分 6 秒

    运行详情  ← 指向本次 Actions run 的链接

运行期间记下的报错/警告（workflow 里 scripts/note_issue.sh 与 self_check.py
写入的 runtime/run_issues.tsv）也会原样保留：以 `⚠️ ...` / `❌ ...` 行追加在
耗时之后，Telegram 消息和运行摘要里都会出现；没有则省略。

指标行只报 sub/c.txt 的节点数与文件体积：main.py 生成该文件时
已把数字记在 runtime/subscription_stats.json，这里直接读取，不重新统计；
该文件缺失时才回退为解码 c.txt 数节点。这是全流程唯一的
Telegram 发送点（工作流最后一步）；精选、可用率与订阅链接不进入消息，
运行详情不显示裸网址。

用法：
    python ./scripts/notify_summary.py            # 正常发送 + 写运行摘要
    python ./scripts/notify_summary.py --dry-run  # 只打印消息与摘要，不发送
"""

import base64
import datetime
import html
import json
import os
import re
import sys
import time

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CST = datetime.timezone(datetime.timedelta(hours=8))

# 汇总消息里的指标：抓取数量 + 体积（都来自 sub/c.txt）
CLASH_FILE = 'sub/c.txt'                               # 聚合订阅文件（Base64）
CLASH_STATS_FILE = 'runtime/subscription_stats.json'   # main.py 生成时记下的节点数与字节数
ISSUES_FILE = 'runtime/run_issues.tsv'                 # 运行期报错/警告（note_issue.sh / self_check.py 记下）


def count_clash_nodes(path):
    """解码 Base64 的 c.txt，数非空节点行；取不到返回 None。"""
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read().strip()
        padded = content + '=' * (-len(content) % 4)
        body = base64.b64decode(padded).decode('utf-8', 'ignore')
        return sum(1 for line in body.splitlines() if line.strip())
    except Exception:
        return None


def human_size(num_bytes):
    return f'{num_bytes / 1024 / 1024:.2f} MB'


def human_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f'{hours} 小时 {minutes} 分 {secs} 秒'
    if minutes:
        return f'{minutes} 分 {secs} 秒'
    return f'{secs} 秒'


def clash_metrics():
    """返回 (节点数, 字节数)。优先读 main.py 记下的统计，不重新统计。"""
    path = os.path.join(BASE, CLASH_FILE)
    size = os.path.getsize(path) if os.path.exists(path) else None
    nodes = None

    stats_path = os.path.join(BASE, CLASH_STATS_FILE)
    if os.path.exists(stats_path):
        try:
            with open(stats_path, 'r', encoding='utf-8') as f:
                stats = json.load(f)
            if isinstance(stats.get('nodes'), int):
                nodes = stats['nodes']
            if isinstance(stats.get('bytes'), int):
                size = stats['bytes']
        except Exception:
            nodes = None

    if nodes is None:
        nodes = count_clash_nodes(path)
    return nodes, size


def read_issues():
    """读取运行期记下的报错/警告，返回 [(icon, text)]（去重保序）。"""
    path = os.path.join(BASE, ISSUES_FILE)
    if not os.path.exists(path):
        return []
    issues = []
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.rstrip('\n')
                if not line.strip():
                    continue
                parts = line.split('\t', 1)
                if len(parts) == 2:
                    issues.append((parts[0].strip(), parts[1].strip()))
                else:
                    issues.append(('⚠️', line.strip()))
    except Exception:
        return []
    seen = set()
    out = []
    for icon, text in issues:
        key = (icon, text)
        if key in seen:
            continue
        seen.add(key)
        out.append((icon, text))
    return out


def status_title():
    """按 JOB_STATUS 返回 (图标, 标题)。"""
    status = os.getenv('JOB_STATUS', 'unknown').strip().lower()
    return {
        'success': ('✅', 'SmartSub 抓取完成'),
        'failure': ('❌', 'SmartSub 抓取失败'),
        'cancelled': ('⚠️', 'SmartSub 抓取被取消'),
    }.get(status, ('ℹ️', 'SmartSub 抓取结束'))


def job_timing():
    """返回 (开始时间 HH:MM, 耗时文本)；没有 JOB_START_EPOCH 时返回 (None, None)。"""
    start_raw = os.getenv('JOB_START_EPOCH', '').strip()
    if not start_raw.isdigit():
        return None, None
    started = datetime.datetime.fromtimestamp(int(start_raw), CST)
    elapsed = int(time.time()) - int(start_raw)
    return f'{started:%H:%M}', human_duration(elapsed)


def metric_rows():
    nodes, size = clash_metrics()
    if nodes is None or size is None:
        return ['抓取 未生成']
    return [f'抓取 {nodes} 个 · {human_size(size)}']


def build_message():
    """Telegram 消息正文（HTML）。"""
    icon, title = status_title()

    lines = [f'{icon} <b>{title}</b>', '']
    lines += metric_rows()

    start_text, duration = job_timing()
    if start_text:
        lines += [
            '',
            f'🕐 开始: {start_text}',
            f'⌛ 耗时: {duration}',
        ]

    issues = read_issues()
    if issues:
        lines += ['']
        lines += [f'{icon} {html.escape(text, quote=False)}' for icon, text in issues]

    # 整行文字即超链接，点开直达 Actions run，消息里不出现裸网址
    run_url = os.getenv('RUN_URL', '').strip()
    if run_url:
        lines += ['', f'<a href="{html.escape(run_url, quote=True)}">运行详情</a>']

    return '\n'.join(lines)


def build_step_summary():
    """Actions 运行摘要（Markdown），数据与 Telegram 消息同源。"""
    icon, title = status_title()
    lines = [f'## {icon} {title}', '']

    nodes, size = clash_metrics()
    if nodes is None or size is None:
        lines.append('**抓取 未生成**')
    else:
        lines.append(f'**抓取 {nodes} 个 · {human_size(size)}**')

    start_text, duration = job_timing()
    if start_text:
        lines += ['', f'🕐 开始: {start_text}', '', f'⌛ 耗时: {duration}']

    run_url = os.getenv('RUN_URL', '').strip()
    if run_url:
        lines += ['', f'[运行详情]({run_url})']

    issues = read_issues()
    if issues:
        lines += ['', '### 运行报错与警告', '']
        lines += [f'- {icon} {text}' for icon, text in issues]

    return '\n'.join(lines)


def write_step_summary():
    """把统计报告追加到 GITHUB_STEP_SUMMARY（运行页 Summary 区显示）。"""
    path = (os.getenv('GITHUB_STEP_SUMMARY') or '').strip()
    if not path:
        print('[skip] 未设置 GITHUB_STEP_SUMMARY，跳过运行摘要')
        return True
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write('\n' + build_step_summary() + '\n')
        print('✅ 统计报告已写入 Actions 运行摘要')
        return True
    except Exception as exc:
        print(f'⚠️ 写入 Actions 运行摘要失败: {exc}')
        return False


def send_message(text):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat_id:
        print('[skip] 未配置 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，跳过汇总通知')
        return True

    api = f'https://api.telegram.org/bot{token}/sendMessage'
    payload = {
        'chat_id': chat_id,
        'text': text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
    }

    for attempt in range(1, 4):
        try:
            resp = requests.post(api, json=payload, timeout=15)
            if resp.status_code == 200 and resp.json().get('ok'):
                print(f'✅ 汇总通知已发送（{len(text)} 字符）')
                return True
            # HTML 解析失败时降级为纯文本，保证通知至少发得出去
            if resp.status_code == 400 and 'parse' in resp.text.lower():
                print('⚠️ HTML 解析被拒，降级为纯文本重发')
                payload = {
                    'chat_id': chat_id,
                    'text': re.sub(r'<[^>]+>', '', text),
                    'disable_web_page_preview': True,
                }
                resp = requests.post(api, json=payload, timeout=15)
                if resp.status_code == 200 and resp.json().get('ok'):
                    print('✅ 汇总通知已发送（纯文本降级）')
                    return True
            print(f'⚠️ 第 {attempt} 次发送失败: {resp.status_code} {resp.text[:200]}')
        except Exception as exc:
            print(f'⚠️ 第 {attempt} 次发送异常: {exc}')
        if attempt < 3:
            time.sleep(5)
    return False


if __name__ == '__main__':
    message = build_message()
    print(message)
    if '--dry-run' in sys.argv:
        print('\n----- Actions 运行摘要（Markdown） -----')
        print(build_step_summary())
        sys.exit(0)
    write_step_summary()
    sys.exit(0 if send_message(message) else 1)
