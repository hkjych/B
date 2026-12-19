#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载最新版 sing-box（Linux amd64 二进制）。

每次运行都解析一次 latest 版本：
  1. 先查 GitHub API releases/latest（带了 GITHUB_TOKEN 就走认证额度，避免匿名限流）；
  2. API 不可用（限流/网络失败）时退回 https://github.com/<repo>/releases/latest 的
     跳转地址取 tag，再拼出标准资产地址 sing-box-<ver>-linux-amd64.tar.gz。
本地缓存按实际版本号命名（sing-box-<tag>-<arch>），拿到新 tag 就会重新下载，
不会被旧的 "latest" 缓存卡住。命中缓存的旧版本文件会被忽略。
"""
import argparse
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import urllib.request

REPO = 'SagerNet/sing-box'
API_URL = f'https://api.github.com/repos/{REPO}/releases'
UA = 'smartsub-downloader'


def _headers(json_api=True):
    headers = {'User-Agent': UA}
    if json_api:
        headers['Accept'] = 'application/vnd.github+json'
    token = (os.getenv('GITHUB_TOKEN') or '').strip()
    if token:
        headers['Authorization'] = f'Bearer {token}'
    return headers


def _download_json(url):
    req = urllib.request.Request(url, headers=_headers())
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _download_file(url, path):
    req = urllib.request.Request(url, headers=_headers(json_api=False))
    with urllib.request.urlopen(req, timeout=300) as resp, open(path, 'wb') as f:
        shutil.copyfileobj(resp, f)


def _latest_tag_from_web():
    """用 releases/latest 的 302 跳转地址拿 tag，不消耗 GitHub API 额度。"""
    url = f'https://github.com/{REPO}/releases/latest'
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        final_url = resp.geturl()
    m = re.search(r'/releases/tag/([^/?#]+)', final_url)
    return m.group(1) if m else None


def _latest_release(arch):
    """返回 latest release 的 {tag_name, assets}；API 失败时用网页跳转兜底。"""
    try:
        rel = _download_json(f'{API_URL}/latest')
        if rel.get('assets'):
            return rel
    except Exception as e:
        print(f'[warn] GitHub API releases/latest 请求失败，改用网页跳转: {e}')
    tag = _latest_tag_from_web()
    if not tag:
        raise SystemExit('Cannot resolve latest sing-box release')
    ver = tag.lstrip('v')
    name = f'sing-box-{ver}-{arch}.tar.gz'
    return {
        'tag_name': tag,
        'assets': [{
            'name': name,
            'browser_download_url': f'https://github.com/{REPO}/releases/download/{tag}/{name}',
        }],
    }


def _pick_asset(release, arch):
    """优先选标准资产 sing-box-<ver>-<arch>.tar.gz，其次选名字含 arch 的 .tar.gz。"""
    ver = str(release.get('tag_name') or '').lstrip('v')
    preferred = f'sing-box-{ver}-{arch}.tar.gz'
    assets = release.get('assets', [])
    for asset in assets:
        if asset.get('name') == preferred and asset.get('browser_download_url'):
            return asset['browser_download_url']
    for asset in assets:
        name = asset.get('name', '')
        if arch in name and name.endswith('.tar.gz'):
            return asset.get('browser_download_url')
    return None


def _find_binary(root):
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            if name == 'sing-box':
                return os.path.join(dirpath, name)
    return None


def _default_cache_dir():
    return os.path.join(os.path.expanduser('~'), '.cache', 'smartsub')


def _cache_path(cache_dir, version, arch):
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, f'sing-box-{version}-{arch}')


def main():
    parser = argparse.ArgumentParser(description='Download sing-box binary')
    parser.add_argument('--output', default='sing-box')
    parser.add_argument('--version', default='latest')
    parser.add_argument('--arch', default='linux-amd64')
    parser.add_argument('--cache-dir', default=None)
    args = parser.parse_args()

    output = os.path.abspath(args.output)
    if os.path.exists(output):
        print(output)
        return

    if args.version == 'latest':
        release = _latest_release(args.arch)
    else:
        releases = _download_json(API_URL)
        release = None
        for item in releases:
            if item.get('tag_name') == args.version:
                release = item
                break
        if not release:
            raise SystemExit(f'Cannot find sing-box release: {args.version}')

    version = str(release.get('tag_name') or args.version)
    cache_dir = args.cache_dir or os.getenv('SMARTSUB_CACHE_DIR') or _default_cache_dir()
    cache_path = _cache_path(cache_dir, version, args.arch)
    if os.path.exists(cache_path):
        os.makedirs(os.path.dirname(output), exist_ok=True)
        shutil.copyfile(cache_path, output)
        os.chmod(output, os.stat(output).st_mode | stat.S_IEXEC)
        print(output)
        return

    url = _pick_asset(release, args.arch)
    if not url:
        raise SystemExit(f'Cannot find asset for {args.arch} in {version}')

    with tempfile.TemporaryDirectory() as tmpdir:
        tar_path = os.path.join(tmpdir, 'sing-box.tar.gz')
        _download_file(url, tar_path)
        with tarfile.open(tar_path, 'r:gz') as tar:
            tar.extractall(tmpdir)

        binary = _find_binary(tmpdir)
        if not binary:
            raise SystemExit('sing-box binary not found in archive')

        os.makedirs(os.path.dirname(output), exist_ok=True)
        shutil.copyfile(binary, output)
        os.chmod(output, os.stat(output).st_mode | stat.S_IEXEC)
        try:
            shutil.copyfile(output, cache_path)
            os.chmod(cache_path, os.stat(cache_path).st_mode | stat.S_IEXEC)
        except Exception:
            pass

    print(output)


if __name__ == '__main__':
    main()
