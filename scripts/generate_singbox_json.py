#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 sub/collected_nodes.txt、sub/high_quality_nodes.txt 转换为 sing-box 配置 sub/c.json、sub/h.json。

输出格式与手机备份里的 d.json 一致：顶层只有 outbounds（每个节点一个 outbound）与 endpoints。
源文件既支持明文节点 URI（每行一个），也支持 Base64 编码的节点订阅。
节点 URI 解析复用 scripts/generate_mihomo_config.py 的 build_proxy()；
sing-box 无法表达的节点（xhttp 传输、vless encryption 非 none、reality 缺 public_key、ss 加密方式不支持、ss 2022 密钥非法等）跳过。
"""

import argparse
import base64
import json
import os
import re
import sys
import urllib.parse

from generate_mihomo_config import build_proxy

ALLOWED_FINGERPRINTS = {
    'chrome', 'firefox', 'edge', 'safari', '360', 'qq', 'ios', 'android', 'random', 'randomized',
}
ALLOWED_PACKET_ENCODINGS = {'xudp', 'packetaddr'}
SS2022_KEY_LENGTH = {
    '2022-blake3-aes-128-gcm': 16,
    '2022-blake3-aes-256-gcm': 32,
    '2022-blake3-chacha20-poly1305': 32,
}


class SkipNode(Exception):
    """sing-box 无法表达 / 不合法的节点，跳过。"""


_BAD_PERCENT_RE = re.compile(r'%(?![0-9A-Fa-f]{2})')
_CTRL_CHAR_RE = re.compile(r'[\x00-\x1f\x7f]')


def _transport_path(value):
    """sing-box 会用 url.Parse 解析传输 path，非法 % 转义或控制字符会让整份配置校验失败。"""
    path = str(value)
    if _BAD_PERCENT_RE.search(path) or _CTRL_CHAR_RE.search(path):
        raise SkipNode(f'传输 path 含非法 URL 转义/控制字符: {path[:60]}')
    return path


def decode_nodes_file(path):
    """读取节点文件（明文每行一个 URI，或整份 Base64 编码的节点订阅），返回清洗后的节点 URI 列表。"""
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read().strip()
    if '://' not in content:
        padded = content + '=' * (-len(content) % 4)
        content = base64.b64decode(padded).decode('utf-8', errors='ignore')
    return [line.strip().replace('&amp;', '&') for line in content.splitlines() if line.strip()]


def _url_query(url):
    fixed = url.replace('&amp;', '&').strip()
    try:
        query = urllib.parse.urlparse(fixed).query
    except Exception:
        return {}
    return {k: v[-1] if v else '' for k, v in urllib.parse.parse_qs(query, keep_blank_values=True).items()}


def _q(params, *keys, default=None):
    for key in keys:
        value = params.get(key)
        if value not in (None, ''):
            return value
    return default


def _valid_ss2022_password(method, password):
    try:
        parts = str(password).split(':')
    except Exception:
        return False
    key_len = SS2022_KEY_LENGTH.get(method)
    if not key_len:
        return True
    if not parts or len(parts) > 9:
        return False
    for part in parts:
        if not part:
            return False
        padded = part + '=' * (-len(part) % 4)
        try:
            raw = base64.b64decode(padded, validate=True)
        except Exception:
            return False
        if len(raw) != key_len:
            return False
    return True


def _build_tls(proxy, protocol, server):
    if protocol == 'ss':
        return None
    has_tls = bool(proxy.get('tls'))
    if protocol in ('trojan', 'hysteria2'):
        has_tls = True
    if not has_tls:
        return None

    tls = {'enabled': True}
    server_name = proxy.get('servername') or proxy.get('sni') or server
    if server_name:
        tls['server_name'] = str(server_name)
    if 'skip-cert-verify' in proxy:
        tls['insecure'] = bool(proxy['skip-cert-verify'])
    elif protocol in ('vless', 'vmess'):
        tls['insecure'] = False
    alpn = proxy.get('alpn')
    if isinstance(alpn, list) and alpn:
        tls['alpn'] = [str(item) for item in alpn if str(item).strip()]

    reality_opts = proxy.get('reality-opts')
    if isinstance(reality_opts, dict):
        public_key = str(reality_opts.get('public-key') or '').strip()
        if not public_key:
            raise SkipNode('reality 缺少 public_key')
        reality = {'enabled': True, 'public_key': public_key}
        short_id = str(reality_opts.get('short-id') or '').strip()
        if short_id:
            reality['short_id'] = short_id
        tls['reality'] = reality

    fingerprint = str(proxy.get('client-fingerprint') or '').strip().lower()
    if fingerprint not in ALLOWED_FINGERPRINTS:
        if 'reality' in tls:
            # sing-box 的 reality 客户端强制要求 uTLS
            fingerprint = 'chrome'
        else:
            fingerprint = ''
    if fingerprint:
        tls['utls'] = {'enabled': True, 'fingerprint': fingerprint}
    return tls


def _build_transport(proxy, params):
    network = str(proxy.get('network') or '').strip().lower()
    if network in ('', 'tcp', 'raw'):
        return None
    if network == 'ws':
        ws_opts = proxy.get('ws-opts') or {}
        path = _transport_path(ws_opts.get('path') or _q(params, 'path', default='/'))
        transport = {'type': 'ws', 'path': path}
        headers = ws_opts.get('headers')
        if isinstance(headers, dict):
            clean_headers = {str(k): str(v) for k, v in headers.items() if v not in (None, '')}
            if clean_headers:
                transport['headers'] = clean_headers
        return transport
    if network == 'grpc':
        grpc_opts = proxy.get('grpc-opts') or {}
        service = str(grpc_opts.get('grpc-service-name') or _q(params, 'serviceName', 'service_name', default=''))
        transport = {'type': 'grpc'}
        if service:
            transport['service_name'] = service
        return transport
    if network == 'httpupgrade':
        path = _transport_path(_q(params, 'path', default='/'))
        transport = {'type': 'httpupgrade', 'path': path}
        host = _q(params, 'host', 'hostHeader', 'ws-host')
        if host:
            transport['host'] = str(host)
        return transport
    if network == 'http':
        http_opts = proxy.get('http-opts') or {}
        paths = http_opts.get('path')
        path = _transport_path(paths[0] if isinstance(paths, list) and paths else _q(params, 'path', default='/'))
        transport = {'type': 'http', 'path': path}
        hosts = http_opts.get('host')
        if hosts:
            transport['host'] = hosts
        else:
            host = _q(params, 'host', 'hostHeader')
            if host:
                transport['host'] = [h.strip() for h in str(host).split(',') if h.strip()]
        return transport
    # sing-box 不认识 xhttp 等新传输
    raise SkipNode(f'不支持的传输方式: {network}')


def build_outbound(url):
    proxy = build_proxy(url)
    protocol = str(proxy.get('type') or '').lower()
    params = _url_query(url)

    if protocol not in ('vless', 'vmess', 'trojan', 'ss', 'hysteria2'):
        raise SkipNode(f'不支持的协议: {protocol}')

    server = str(proxy.get('server') or '').strip()
    port = proxy.get('port')
    if not server or not isinstance(port, int) or not (0 < port < 65536):
        raise SkipNode('server/port 无效')

    tag = ''
    frag = urllib.parse.unquote(url.split('#', 1)[1]) if '#' in url else ''
    tag = ' '.join(frag.split()).strip() or f'{server}:{port}'

    out = {'tag': tag, 'type': '', 'server': server, 'server_port': port}
    transport = _build_transport(proxy, params)

    if protocol == 'vless':
        uuid = str(proxy.get('uuid') or '').strip()
        if not uuid:
            raise SkipNode('vless 缺少 uuid')
        encryption = str(proxy.get('encryption') or '').strip().lower()
        if encryption not in ('', 'none'):
            # sing-box 当前不支持 VLESS encryption 扩展
            raise SkipNode('vless encryption 不是 none')
        out['type'] = 'vless'
        out['uuid'] = uuid
        flow = str(proxy.get('flow') or '').strip()
        if flow:
            if flow == 'xtls-rprx-vision' or flow.startswith('xtls-rprx-vision'):
                out['flow'] = 'xtls-rprx-vision'
            # 其它未知 flow 省略，避免 sing-box 校验失败
        packet_encoding = str(proxy.get('packet-encoding') or '').strip().lower()
        if packet_encoding in ALLOWED_PACKET_ENCODINGS:
            out['packet_encoding'] = packet_encoding
        tls = _build_tls(proxy, protocol, server)
        if tls:
            out['tls'] = tls
        if transport:
            out['transport'] = transport
    elif protocol == 'vmess':
        uuid = str(proxy.get('uuid') or '').strip()
        if not uuid:
            raise SkipNode('vmess 缺少 uuid')
        out['type'] = 'vmess'
        out['uuid'] = uuid
        security = str(proxy.get('cipher') or 'auto').strip().lower()
        if security not in ('auto', 'none', 'zero', 'aes-128-gcm', 'chacha20-poly1305'):
            security = 'auto'
        out['security'] = security
        alter_id = proxy.get('alterId')
        if alter_id:
            try:
                out['alter_id'] = int(alter_id)
            except Exception:
                pass
        tls = _build_tls(proxy, protocol, server)
        if tls:
            out['tls'] = tls
        if transport:
            out['transport'] = transport
    elif protocol == 'trojan':
        password = str(proxy.get('password') or '').strip()
        if not password:
            raise SkipNode('trojan 缺少 password')
        out['type'] = 'trojan'
        out['password'] = password
        tls = _build_tls(proxy, protocol, server)
        if tls:
            out['tls'] = tls
        if transport:
            out['transport'] = transport
    elif protocol == 'ss':
        method = str(proxy.get('cipher') or '').strip()
        password = str(proxy.get('password') or '')
        if not method or not password:
            raise SkipNode('ss 缺少 method/password')
        if method in SS2022_KEY_LENGTH and not _valid_ss2022_password(method, password):
            raise SkipNode('ss 2022 密钥非法')
        out['type'] = 'shadowsocks'
        out['method'] = method
        out['password'] = password
    elif protocol == 'hysteria2':
        password = str(proxy.get('password') or '').strip()
        if not password:
            raise SkipNode('hysteria2 缺少 password')
        out['type'] = 'hysteria2'
        out['password'] = password
        tls = _build_tls(proxy, protocol, server)
        if tls:
            out['tls'] = tls
        obfs = proxy.get('obfs')
        if obfs:
            out['obfs'] = {
                'type': str(obfs),
                'password': str(proxy.get('obfs-password') or ''),
            }
    return out


def convert(src, dst):
    if not os.path.exists(src):
        print(f'⚠️ 跳过（源文件不存在）: {src}')
        return False
    nodes = decode_nodes_file(src)
    outbounds = []
    skipped = 0
    used_tags = set()
    skip_reasons = {}
    for url in nodes:
        try:
            out = build_outbound(url)
        except SkipNode as exc:
            skipped += 1
            reason = str(exc)
            skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
            continue
        except Exception as exc:
            skipped += 1
            reason = f'{type(exc).__name__}: {exc}'
            skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
            continue
        base = out['tag']
        tag = base
        idx = 2
        while tag in used_tags:
            tag = f'{base} {idx}'
            idx += 1
        used_tags.add(tag)
        out['tag'] = tag
        outbounds.append(out)

    config = {'outbounds': outbounds, 'endpoints': []}
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    with open(dst, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
        f.write('\n')

    detail = ''
    if skip_reasons:
        top = sorted(skip_reasons.items(), key=lambda kv: -kv[1])[:5]
        detail = '；跳过原因: ' + ', '.join(f'{k}×{v}' for k, v in top)
    print(f'✅ {src} -> {dst}: {len(outbounds)} 个节点（{len(nodes)} 行，跳过 {skipped} 个）{detail}')
    return True


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description='生成 sing-box 配置（c.json / h.json）')
    parser.add_argument('--sub-dir', default=os.path.join(base_dir, 'sub'))
    args = parser.parse_args()
    for src_name, dst_name in (('collected_nodes.txt', 'c.json'), ('high_quality_nodes.txt', 'h.json')):
        convert(os.path.join(args.sub_dir, src_name), os.path.join(args.sub_dir, dst_name))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # 不打印 Traceback：Actions 的 Python 问题匹配器会把源码行标成 error 注解
        print(f'生成 sing-box 配置失败: {exc}', file=sys.stderr)
        sys.exit(2)
