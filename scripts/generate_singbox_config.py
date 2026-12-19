#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import base64
import json
import os
import re
import sys
import urllib.parse

# 与 generate_singbox_json.py 保持一致：sing-box 的 uTLS 指纹与 SS 加密方式白名单。
# 订阅里会混进 fp=unsafe 之类非法指纹、method=Telegramid 之类伪装 ss 链接，
# 不校验会让 sing-box check 直接 FATAL。
ALLOWED_FINGERPRINTS = {
    'chrome', 'firefox', 'edge', 'safari', '360', 'qq', 'ios', 'android', 'random', 'randomized',
}
SS_CIPHERS = {
    '2022-blake3-aes-128-gcm',
    '2022-blake3-aes-256-gcm',
    '2022-blake3-chacha20-poly1305',
    'none',
    'aes-128-gcm', 'aes-192-gcm', 'aes-256-gcm',
    'chacha20-ietf-poly1305', 'xchacha20-ietf-poly1305',
    'aes-128-ctr', 'aes-192-ctr', 'aes-256-ctr',
    'aes-128-cfb', 'aes-192-cfb', 'aes-256-cfb',
    'rc4-md5', 'chacha20-ietf', 'xchacha20',
}

def _add_padding(value):
    return value + '=' * (-len(value) % 4)

def _sanitize_url(url):
    return url.replace('&amp;', '&').strip()

def _parse_query(query):
    params = urllib.parse.parse_qs(query, keep_blank_values=True)
    return {k: v[-1] if v else '' for k, v in params.items()}

def _bool_param(val):
    if val is None:
        return None
    return str(val).lower() in ('1', 'true', 'yes', 'on')

def _split_list(val):
    if not val:
        return []
    return [v.strip() for v in str(val).split(',') if v.strip()]

def _build_transport(params):
    transport = (params.get('type') or params.get('transport') or '').lower()
    if transport == 'ws':
        headers = {}
        host_header = params.get('host') or params.get('hostHeader') or params.get('ws-host')
        if host_header:
            headers['Host'] = host_header
        path = params.get('path') or '/'
        out = {'type': 'ws', 'path': path}
        if headers:
            out['headers'] = headers
        return out
    if transport == 'grpc':
        service = params.get('serviceName') or params.get('service_name') or params.get('grpc_service_name') or params.get('path') or ''
        out = {'type': 'grpc'}
        if service:
            out['service_name'] = service
        return out
    return None

def _build_tls(params, server_name_hint=None, default_enabled=False):
    security = (params.get('security') or params.get('tls') or '').lower()
    sni = params.get('sni') or params.get('peer') or params.get('servername') or params.get('serverName')
    server_name = sni or server_name_hint
    allow_insecure = _bool_param(params.get('allowInsecure') or params.get('insecure'))
    alpn = _split_list(params.get('alpn'))
    fingerprint = str(params.get('fp') or '').strip().lower()

    # 显式 security=none 绝不启用 TLS；server_name_hint 只用于填 server_name，不能当成“需要 TLS”的依据
    enabled = bool(default_enabled)
    if security in ('tls', 'reality', 'xtls'):
        enabled = True
    elif security == 'none':
        enabled = False
    elif sni:
        enabled = True

    if not enabled:
        return None

    tls = {'enabled': True}
    if server_name:
        tls['server_name'] = server_name
    if allow_insecure is not None:
        tls['insecure'] = bool(allow_insecure)
    if alpn:
        tls['alpn'] = alpn

    reality_enabled = security == 'reality' or bool(params.get('pbk'))
    if reality_enabled:
        reality = {
            'enabled': True,
            'public_key': params.get('pbk') or '',
        }
        short_id = params.get('sid') or ''
        if short_id:
            reality['short_id'] = short_id
        tls['reality'] = reality

    if fingerprint not in ALLOWED_FINGERPRINTS:
        # reality 客户端强制要求 uTLS，其它场景非法/未知指纹直接省略
        fingerprint = 'chrome' if reality_enabled else ''
    if fingerprint:
        tls['utls'] = {'enabled': True, 'fingerprint': fingerprint}

    return tls

def _parse_vmess(url):
    rest = url[len('vmess://'):]
    main_part = rest.split('#', 1)[0]
    # 兼容 URI 形式：vmess://uuid@host:port?params#name
    if '@' in main_part:
        parsed = urllib.parse.urlparse(url)
        params = _parse_query(parsed.query)
        uuid = urllib.parse.unquote(parsed.username or '')
        server = parsed.hostname
        port = parsed.port or 443
        if not uuid or not server:
            raise ValueError('vmess missing uuid/server')
        cipher = (params.get('encryption') or params.get('scy') or params.get('cipher') or 'auto').strip()
        if cipher == 'none':
            cipher = 'auto'
        out = {
            'type': 'vmess',
            'tag': 'proxy',
            'server': server,
            'server_port': port,
            'uuid': uuid,
            'security': cipher,
        }
        aid = params.get('aid') or params.get('alterId') or params.get('alterid')
        if aid:
            try:
                out['alter_id'] = int(aid)
            except Exception:
                pass
        tls = _build_tls(params, server_name_hint=server)
        if tls:
            out['tls'] = tls
        transport = _build_transport(params)
        if transport:
            out['transport'] = transport
        return out

    payload = _add_padding(main_part)
    try:
        decoded = base64.b64decode(payload).decode('utf-8', errors='ignore')
        data = json.loads(decoded)
    except Exception as exc:
        raise ValueError(f'vmess decode failed: {exc}') from exc

    server = data.get('add')
    port = int(data.get('port', 0)) if data.get('port') else 0
    uuid = data.get('id')
    if not server or not port or not uuid:
        raise ValueError('vmess missing server/port/uuid')

    out = {
        'type': 'vmess',
        'tag': 'proxy',
        'server': server,
        'server_port': port,
        'uuid': uuid,
        'security': data.get('scy') or 'auto',
    }
    if data.get('aid'):
        try:
            out['alter_id'] = int(data.get('aid'))
        except Exception:
            pass

    params = {
        'security': data.get('tls') or data.get('security'),
        'sni': data.get('sni') or data.get('servername'),
        'alpn': data.get('alpn'),
        'allowInsecure': data.get('allowInsecure'),
    }

    transport_type = (data.get('net') or '').lower()
    if transport_type == 'ws':
        params.update({'type': 'ws', 'path': data.get('path'), 'host': data.get('host')})
    elif transport_type == 'grpc':
        params.update({'type': 'grpc', 'serviceName': data.get('path')})

    tls = _build_tls(params, server_name_hint=server)
    if tls:
        out['tls'] = tls

    transport = _build_transport(params)
    if transport:
        out['transport'] = transport

    return out

def _parse_vless(url):
    parsed = urllib.parse.urlparse(url)
    params = _parse_query(parsed.query)
    uuid = urllib.parse.unquote(parsed.username or '')
    server = parsed.hostname
    port = parsed.port or 443
    if not uuid or not server:
        raise ValueError('vless missing uuid/server')

    out = {
        'type': 'vless',
        'tag': 'proxy',
        'server': server,
        'server_port': port,
        'uuid': uuid,
    }
    flow = params.get('flow')
    if flow:
        # sing-box 仅接受 xtls-rprx-vision；兼容带 udp443 后缀的写法，其余非法 flow 省略
        if flow == 'xtls-rprx-vision' or flow.startswith('xtls-rprx-vision'):
            out['flow'] = 'xtls-rprx-vision'

    tls = _build_tls(params, server_name_hint=server)
    if tls:
        out['tls'] = tls

    transport = _build_transport(params)
    if transport:
        out['transport'] = transport

    return out

def _parse_trojan(url):
    parsed = urllib.parse.urlparse(url)
    params = _parse_query(parsed.query)
    password = urllib.parse.unquote(parsed.username or '')
    server = parsed.hostname
    port = parsed.port or 443
    if not password or not server:
        raise ValueError('trojan missing password/server')

    out = {
        'type': 'trojan',
        'tag': 'proxy',
        'server': server,
        'server_port': port,
        'password': password,
    }

    tls = _build_tls(params, server_name_hint=server, default_enabled=True)
    if tls:
        out['tls'] = tls

    transport = _build_transport(params)
    if transport:
        out['transport'] = transport

    return out

def _b64_decode_flexible(value):
    value = urllib.parse.unquote(value).strip()
    value = _add_padding(value)
    try:
        return base64.b64decode(value).decode('utf-8', errors='ignore')
    except Exception:
        try:
            return base64.urlsafe_b64decode(value).decode('utf-8', errors='ignore')
        except Exception:
            return ''

def _parse_ss(url):
    payload = url[len('ss://'):]
    payload = payload.split('#', 1)[0]
    payload = payload.split('?', 1)[0]
    payload = urllib.parse.unquote(payload)

    if '@' not in payload:
        payload = _b64_decode_flexible(payload)
    if '@' not in payload:
        raise ValueError('ss missing userinfo')

    userinfo, server_info = payload.rsplit('@', 1)
    if ':' not in userinfo:
        # SIP002：userinfo 是 base64(method:password)，先解开再按 method:password@host:port 处理
        decoded = _b64_decode_flexible(userinfo)
        if ':' in decoded:
            userinfo = decoded

    server_info = server_info.strip().rstrip('/')
    if ':' not in userinfo or ':' not in server_info:
        raise ValueError('ss invalid format')

    method, password = userinfo.split(':', 1)
    server, port = server_info.rsplit(':', 1)
    port = int(port.strip().rstrip('/'))
    method = method.strip().lower()
    if method == 'chacha20-poly1305':
        method = 'chacha20-ietf-poly1305'
    if method not in SS_CIPHERS:
        raise ValueError(f'ss unsupported method: {method}')
    out = {
        'type': 'shadowsocks',
        'tag': 'proxy',
        'server': server,
        'server_port': port,
        'method': method,
        'password': password,
    }
    return out

def _parse_hysteria2(url):
    parsed = urllib.parse.urlparse(url)
    params = _parse_query(parsed.query)
    password = urllib.parse.unquote(parsed.username or '')
    server = parsed.hostname
    port = parsed.port or 443
    if not password or not server:
        raise ValueError('hysteria2 missing password/server')

    out = {
        'type': 'hysteria2',
        'tag': 'proxy',
        'server': server,
        'server_port': port,
        'password': password,
    }

    tls = _build_tls(params, server_name_hint=server, default_enabled=True)
    if tls:
        out['tls'] = tls

    return out

_UUID_RE = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')

def build_outbound(url):
    url = _sanitize_url(url)
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme == 'ss':
        # 部分来源把 vless 节点错标成 ss://（userinfo 是 UUID 且带 vless 参数），按 vless 解析
        body = url[len('ss://'):]
        userinfo = body.split('?', 1)[0].split('#', 1)[0]
        if '@' in userinfo and _UUID_RE.match(urllib.parse.unquote(userinfo.rsplit('@', 1)[0])):
            scheme = 'vless'
            url = 'vless://' + body
    if scheme == 'vmess':
        return _parse_vmess(url)
    if scheme == 'vless':
        return _parse_vless(url)
    if scheme == 'trojan':
        return _parse_trojan(url)
    if scheme == 'ss':
        return _parse_ss(url)
    if scheme == 'hysteria2':
        return _parse_hysteria2(url)
    raise ValueError(f'unsupported protocol: {scheme}')

def build_config(outbound, http_port, socks_port, log_level):
    return {
        'log': {'level': log_level},
        'inbounds': [
            {'type': 'http', 'tag': 'http-in', 'listen': '127.0.0.1', 'listen_port': http_port},
            {'type': 'socks', 'tag': 'socks-in', 'listen': '127.0.0.1', 'listen_port': socks_port},
        ],
        'outbounds': [
            outbound,
            {'type': 'direct', 'tag': 'direct'},
            {'type': 'block', 'tag': 'block'},
        ],
        'route': {
            'rules': [{'inbound': ['http-in', 'socks-in'], 'outbound': 'proxy'}],
            'final': 'proxy'
        }
    }

def main():
    parser = argparse.ArgumentParser(description='Generate sing-box config from probe_head.json')
    parser.add_argument('--probe-json', default='runtime/probe_head.json')
    parser.add_argument('--output', default='runtime/singbox-probe.json')
    parser.add_argument('--http-port', type=int, default=7891)
    parser.add_argument('--socks-port', type=int, default=7890)
    parser.add_argument('--log-level', default='info')
    parser.add_argument('--candidate-index', type=int, default=0)
    args = parser.parse_args()

    if not os.path.exists(args.probe_json):
        raise SystemExit(f'probe json not found: {args.probe_json}')

    with open(args.probe_json, 'r', encoding='utf-8') as f:
        data = json.load(f)

    node = data.get('node', data)
    if getattr(args, 'candidate_index', 0):
        candidates = data.get('candidates') if isinstance(data, dict) else None
        if not isinstance(candidates, list) or args.candidate_index >= len(candidates):
            count = len(candidates) if isinstance(candidates, list) else 0
            raise SystemExit(f'candidate-index {args.candidate_index} out of range (candidates={count})')
        node = candidates[args.candidate_index]
    if isinstance(node, dict):
        url = node.get('url')
    else:
        url = node

    if not url:
        raise SystemExit('probe json missing node url')

    outbound = build_outbound(url)
    outbound['tag'] = 'proxy'

    config = build_config(outbound, args.http_port, args.socks_port, args.log_level)
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=True, indent=2)

    print(args.output)

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # 不打印 Traceback：Actions 的 Python 问题匹配器会把源码行标成 error 注解
        print(f'生成配置失败: {exc}', file=sys.stderr)
        sys.exit(2)
