#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 sing-box check 自校 sub/*.json：逐条剔除校验不过的 outbound，直到整份配置通过。

用法: python scripts/sanitize_singbox_config.py --config sub/h.json --sing-box ./sing-box
退出码 0 表示配置最终通过校验（允许剔除过节点）；2 表示无法修复（工作流会记 error 注解）。
"""

import argparse
import json
import os
import re
import subprocess
import sys

OUTBOUND_ERR_RE = re.compile(r'initialize outbound\[(\d+)\]:\s*(.*)')


def run_check(singbox, config_path):
    proc = subprocess.run([singbox, 'check', '-c', config_path], capture_output=True, text=True)
    output = (proc.stdout or '') + (proc.stderr or '')
    return proc.returncode, output


def write_config(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description='用 sing-box check 剔除无法通过校验的 outbound')
    parser.add_argument('--config', required=True)
    parser.add_argument('--sing-box', default='./sing-box')
    parser.add_argument('--max-removals', type=int, default=300)
    args = parser.parse_args()

    with open(args.config, 'r', encoding='utf-8') as f:
        data = json.load(f)
    outbounds = data.get('outbounds')
    if not isinstance(outbounds, list):
        print(f'sing-box 校验失败（{args.config} 里没有 outbounds 列表）', file=sys.stderr)
        return 2

    removed = 0
    rc, output = run_check(args.sing_box, args.config)
    while rc != 0:
        if removed >= args.max_removals:
            print(f'sing-box 校验失败（{args.config} 已剔除 {removed} 个 outbound 仍未通过）:\n{output.strip()}', file=sys.stderr)
            return 2
        match = OUTBOUND_ERR_RE.search(output)
        if not match:
            print(f'sing-box 校验失败（{args.config}）且无法定位到 outbound:\n{output.strip()}', file=sys.stderr)
            return 2
        idx = int(match.group(1))
        reason = match.group(2).strip()
        if idx < 0 or idx >= len(outbounds):
            print(f'sing-box 校验失败（{args.config}）：outbound[{idx}] 越界', file=sys.stderr)
            return 2
        victim = outbounds.pop(idx)
        removed += 1
        print(f"剔除 outbound[{idx}] {victim.get('type')} {victim.get('tag')}：{reason}")
        write_config(args.config, data)
        rc, output = run_check(args.sing_box, args.config)

    if removed:
        print(f'✅ {args.config} 剔除 {removed} 个无法通过 sing-box 校验的节点后通过校验')
    else:
        print(f'✅ {args.config} sing-box 校验通过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
