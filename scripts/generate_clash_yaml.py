#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 sub/collected_nodes.txt、sub/high_quality_nodes.txt 转换为 Clash/mihomo 配置 sub/c.yaml、sub/h.yaml。

输出格式与 Clash/mihomo 配置模板一致：
  mixed-port / allow-lan / mode / log-level / ipv6 / external-controller
  proxies（mihomo 原始节点格式）
  proxy-groups（固定 7 组：总模式、自动选择、手动选择、延迟最低、故障转移、负载均衡、国内直连）
  rules（GEOIP,CN + MATCH）
源文件既支持明文节点 URI（每行一个），也支持 Base64 编码的节点订阅；
节点 URI 解析复用 scripts/generate_mihomo_config.py 的 build_proxy()；无法解析的截断/坏行跳过。
"""

import argparse
import base64
import os
import sys
import urllib.parse

import yaml

from generate_mihomo_config import build_proxy

PROXY_GROUPS = [
    {
        'name': '🔰 总模式',
        'type': 'select',
        'proxies': ['♻️ 自动选择', '🚀 手动选择', '⏳ 延迟最低', '🔁 故障转移', '⚖️ 负载均衡', '🇨🇳 国内直连'],
    },
    {
        'name': '♻️ 自动选择',
        'type': 'url-test',
        'url': 'https://www.gstatic.com/generate_204',
        'interval': 300,
        'tolerance': 50,
        'include-all-proxies': True,
    },
    {
        'name': '🚀 手动选择',
        'type': 'select',
        'include-all-proxies': True,
    },
    {
        'name': '⏳ 延迟最低',
        'type': 'url-test',
        'url': 'https://www.gstatic.com/generate_204',
        'interval': 300,
        'tolerance': 0,
        'lazy': False,
        'include-all-proxies': True,
    },
    {
        'name': '🔁 故障转移',
        'type': 'fallback',
        'url': 'https://www.gstatic.com/generate_204',
        'interval': 300,
        'include-all-proxies': True,
    },
    {
        'name': '⚖️ 负载均衡',
        'type': 'load-balance',
        'url': 'https://www.gstatic.com/generate_204',
        'interval': 300,
        'strategy': 'round-robin',
        'include-all-proxies': True,
    },
    {
        'name': '🇨🇳 国内直连',
        'type': 'select',
        'proxies': ['DIRECT', 'REJECT'],
    },
]
RULES = ['GEOIP,CN,🇨🇳 国内直连', 'MATCH,🔰 总模式']
GROUP_NAMES = {g['name'] for g in PROXY_GROUPS}


def decode_subscription_file(path):
    """读取节点文件（明文每行一个 URI，或整份 Base64 编码的节点订阅），返回清洗后的节点 URI 列表。"""
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read().strip()
    if '://' not in content:
        padded = content + '=' * (-len(content) % 4)
        content = base64.b64decode(padded).decode('utf-8', errors='ignore')
    return [line.strip().replace('&amp;', '&') for line in content.splitlines() if line.strip()]


def build_proxies(nodes):
    proxies = []
    used_names = set()
    skipped = 0
    for url in nodes:
        try:
            proxy = build_proxy(url)
        except Exception:
            skipped += 1
            continue
        frag = urllib.parse.unquote(url.split('#', 1)[1]) if '#' in url else ''
        name = ' '.join(frag.split()).strip() or f"{proxy.get('server')}:{proxy.get('port')}"
        base = name
        idx = 2
        while name in used_names or name in GROUP_NAMES:
            name = f'{base} {idx}'
            idx += 1
        used_names.add(name)
        proxy['name'] = name
        proxies.append(proxy)
    return proxies, skipped


def build_config(proxies):
    return {
        'mixed-port': 7890,
        'allow-lan': False,
        'mode': 'rule',
        'log-level': 'info',
        'ipv6': False,
        'external-controller': '127.0.0.1:9090',
        'proxies': proxies,
        'proxy-groups': PROXY_GROUPS,
        'rules': RULES,
    }


def convert(src, dst):
    if not os.path.exists(src):
        print(f'⚠️ 跳过（源文件不存在）: {src}')
        return False
    nodes = decode_subscription_file(src)
    proxies, skipped = build_proxies(nodes)
    config = build_config(proxies)
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    with open(dst, 'w', encoding='utf-8') as f:
        yaml.safe_dump(config, f, allow_unicode=True, sort_keys=False)
    print(f'✅ {src} -> {dst}: {len(proxies)} 个节点（{len(nodes)} 行，跳过 {skipped} 行无效/截断节点）')
    return True


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description='生成 Clash/mihomo 订阅配置（c.yaml / h.yaml）')
    parser.add_argument('--sub-dir', default=os.path.join(base_dir, 'sub'))
    args = parser.parse_args()
    for src_name, dst_name in (('collected_nodes.txt', 'c.yaml'), ('high_quality_nodes.txt', 'h.yaml')):
        convert(os.path.join(args.sub_dir, src_name), os.path.join(args.sub_dir, dst_name))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # 不打印 Traceback：Actions 的 Python 问题匹配器会把源码行标成 error 注解
        print(f'生成 Clash 配置失败: {exc}', file=sys.stderr)
        sys.exit(2)
