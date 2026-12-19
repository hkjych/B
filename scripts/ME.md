# SmartSub - 全能代理订阅聚合与质量筛选工具

🚀 **基于 GitHub Actions 的自动化抓取、去重与节点质量监测系统**

SmartSub 旨在为您提供最纯净、稳定的代理体验。它能自动遍历 Telegram 频道、GitHub 仓库及各类网页，智能捕获并聚合订阅链接。内置先进的**节点质量过滤器**，自动剔除高风险 IP、高延迟节点及重复内容，实时生成 **Base64 聚合订阅**（`sub/c.txt`、`sub/h.txt`）、**Clash/mihomo 配置**（`sub/c.yaml`、`sub/h.yaml`）、**sing-box 配置**（`sub/c.json`、`sub/h.json`）及 **Sub-Store** 专用文件；Loon、Quantumult X、v2rayN 等客户端可直接导入 Base64 聚合订阅。

[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-自动化部署-green)](https://github.com/features/actions)
[![Python](https://img.shields.io/badge/Python-3.x-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-GPL--3.0-orange)](../LICENSE)

---

## 🗂️ 项目结构

```
B/
├── .env.example                    # 环境变量模板（Telegram / AbuseIPDB / CN 探测）
├── scripts/                        # 全部 Python 脚本与配置文件
│   ├── config.yaml                 # 唯一配置入口
│   ├── main.py                     # 抓取订阅源、聚合与统计
│   ├── node_quality_filter.py      # 节点测速、评分与筛选（同步生成 sub/high_quality_nodes.txt 与 sub/h.txt）
│   ├── generate_clash_yaml.py      # collected_nodes.txt → sub/c.yaml，high_quality_nodes.txt → sub/h.yaml（Clash/mihomo 配置）
│   ├── generate_singbox_json.py    # collected_nodes.txt → sub/c.json，high_quality_nodes.txt → sub/h.json（sing-box 配置）
│   ├── sanitize_singbox_config.py  # sing-box 校验器：逐条剔除 sing-box check 不过的 outbound（工作流调用）
│   ├── pre_check.py                # 运行目录初始化
│   ├── utils.py                    # 公共工具（SSRF 检测、Base64 等）
│   ├── verify_subscription.py      # 订阅文件格式校验
│   ├── self_check.py               # 配置自检
│   ├── clean_sources.py            # 清理失效 / 低质量来源
│   ├── notify_summary.py           # 收尾 Telegram 汇总通知 + Actions 运行摘要
│   ├── note_issue.sh               # 记录运行报错/警告（注解 + runtime/run_issues.tsv）
│   ├── generate_singbox_config.py / generate_mihomo_config.py  # 探测头单节点配置生成 + 节点 URI 解析（build_proxy）
│   ├── download_singbox.py / download_mihomo.py  # 自动解析并下载最新 release（按版本缓存 + 网页兜底）
│   ├── validate_secrets.sh         # 可选 Secrets 概况检查（Telegram / AbuseIPDB）
│   └── ME.md                       # 本文档：配置参数详解 / Telegram 通知 / 节点来源 / 故障排查
├── .github/workflows/fetch.yml     # GitHub Actions 工作流（名称：SmartSub）
├── .gitignore / .editorconfig / LICENSE
├── requirements.txt / requirements-lock.txt
├── sub/                            # 每轮抓取产物（由 Actions 提交回仓库；当前 12 个文件）
└── runtime/                        # 运行期临时文件（.gitignore 忽略）
```

---

## ✨ 核心特性

### 🌐 全方位抓取
- ✅ **多源采集**：自动聚合 Telegram 频道、GitHub 仓库、直连 URL 及网页模糊抓取（来源统一配置在 `scripts/config.yaml` 的 `tgchannel` / `subscribe` / `web_pages`）
- ✅ **智能提取**：深度解析页面内容，自动识别 `vmess://`, `ss://`, `trojan://`, `vless://`, `hysteria2://` 等协议
- ✅ **去重机制**：URL 级去重 + 全局节点去重池（`unique_nodes`），重复的订阅链接与节点只保留一份（早期文件级 MD5 去重已废弃）
- ✅ **GitHub 用户去重**：同一 GitHub 用户的多个订阅链接仅保留一个，减少噪音
- ✅ **安全防护**：内置 SSRF 防护（拦截 localhost / 内网地址）与敏感凭据检测

### 🎯 深度质量控制
- ✅ **智能评分系统**：节点评分机制，根据协议类型（Hysteria2/VLESS 优先）、地区（白名单外或黑名单内扣分）、IP 风险值、延迟与可选 CN 延迟加分动态评分
- ✅ **高级风控过滤**：
  - **钓鱼防护**：自动识别高风险 TLD (.tk, .xyz 等) 和钓鱼关键词
  - **IP 纯净度检测**：集成 IP-API / AbuseIPDB，识别机房 IP、高风险 IP 和滥用 IP
  - **ASN/ORG/ISP 黑名单**：支持按 ASN 或运营商关键字降分或直接丢弃（`mode: score / filter`）
- ✅ **连接性测试**：检测节点连通性与延迟（当前不测下载速度），确保节点可用性
- ✅ **动态探测头**：从当次抓取节点中盲选最快节点作为临时跳板，模拟更真实链路（候选取自本轮 `sub/sub_all_url_check.txt`，抽样前只保留生成器能表达的节点：传输限 tcp/raw/ws/grpc，排除 xhttp/httpupgrade 与 vless 附加 encryption；按延迟排出前 15 个候选，工作流逐个尝试）
- ✅ **区域策略**：支持白名单（优选地区）和黑名单（屏蔽地区），可设为降分或丢弃

### 🛡️ 自动清理与维护
- ✅ **失效订阅自动清理**：识别 HTTP ≥ 400 状态码（404/410 等）、空订阅、节点过少与垃圾内容，失效链接写入 `sub/blacklist.txt`，后续轮次自动跳过
- ✅ **资源熔断保护**：
  - **流式下载限制**：单文件最大 3MB，防止内存溢出
  - **文件大小控制**：节点库上限 10000 条、黑名单 50000 条、失效日志 1MB 轮转
- ✅ **来源健康检查**：`runtime/source_health.json` 记录失效与低质量来源，供 `scripts/clean_sources.py` 清理

### ⚡ 高性能架构
- ✅ **极速并发**：64 线程池 + 16 路页面并发（TG 频道 / web_pages 并行抓取），秒级处理成百上千个订阅源
- ✅ **分批测速**：首批按保底数×3 取批（当前 900 个），达标即停；未达标按每批 2000 个补测，累计上限 20000 个节点
- ✅ **五协议支持**：仅保留 vmess, ss, trojan, vless, hysteria2

### ⚙️ 自动化部署
- ✅ **GitHub Actions 集成**：每 4 小时自动运行，也可手动触发
- ✅ **完全配置化**：所有参数可在 `scripts/config.yaml` 灵活调整
- ✅ **安全依赖**：已升级到最新版本，修复所有已知安全漏洞

---

## 🚀 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/hkjych/B.git
cd B
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

**依赖管理说明**:
- `requirements.txt`: 使用 `>=` 允许小版本更新，获取安全补丁（requests、PyYAML、tqdm、loguru、urllib3、httpx）
- `requirements-lock.txt`: 与 `requirements.txt` 相同但**不含 `httpx`**（同样是 `>=` 约束，并非锁版本），不需要 `httpx` 时可用：
```bash
pip install -r requirements-lock.txt
```

### 3. 自检配置（可选）

```bash
python scripts/self_check.py
```

用于快速检查配置合法性、协议范围与订阅源重复项。

### 4. 运行程序

```bash
python scripts/main.py
```

首次运行将自动：
- 抓取订阅源
- 验证订阅质量
- 过滤失效和低质量订阅
- 生成聚合文件

本地手动完整流程（Actions 里还会用 sing-box / mihomo 起本地代理再测节点）：

```bash
python scripts/main.py                        # 抓取与聚合 → sub/
python scripts/node_quality_filter.py --probe-only   # 可选：生成动态探测头
python scripts/node_quality_filter.py         # 测速筛选 → sub/high_quality_nodes.txt + sub/h.txt（Base64）
python scripts/generate_clash_yaml.py          # 生成 Clash 配置：collected_nodes.txt → sub/c.yaml，high_quality_nodes.txt → sub/h.yaml
python scripts/generate_singbox_json.py        # 生成 sing-box 配置：collected_nodes.txt → sub/c.json，high_quality_nodes.txt → sub/h.json
# 可选校验（需本机已安装对应内核）
mihomo -t -f sub/c.yaml && mihomo -t -f sub/h.yaml
sing-box check -c sub/c.json && sing-box check -c sub/h.json
```

---

## 🧭 流程图

```mermaid
graph TD
  A[scripts/main.py 抓取订阅/节点] --> B[sub/collected_nodes.txt · sub/sub_all.yaml]
  B --> C[scripts/node_quality_filter.py --probe-only]
  C --> D[runtime/probe_head.json]
  D --> E[sing-box 本地代理]
  E -->|校验或连通失败| E2[mihomo 本地代理]
  E --> F[scripts/node_quality_filter.py 全量筛选]
  E2 --> F
  F --> G[sub/high_quality_nodes.txt · sub/h.txt · runtime/quality_report.json]
  G --> H[scripts/generate_clash_yaml.py · scripts/generate_singbox_json.py → sub/c.yaml·h.yaml·c.json·h.json]
```

---

## ⚙️ 配置说明

编辑 `scripts/config.yaml` 自定义抓取源和质量控制参数。下面按分组列出 `scripts/config.yaml` 的当前主要参数与说明。当前配置：`tgchannel` 107 条、`subscribe` 20 条、`web_pages` 5 条、`subconverter_backends` 4 个、`sub_convert_apis` 4 个。项目仅支持 5 种协议：`vmess / ss / trojan / vless / hysteria2`。

### 1) 订阅源配置

```yaml
# Telegram 频道列表
tgchannel:
  - https://t.me/example_channel
  - https://t.me/another_channel

# 直连订阅源（GitHub 或其他稳定 URL）
subscribe:
  - https://raw.githubusercontent.com/user/repo/main/sub.yaml

# 网页模糊抓取（博客、论坛、任何网页）
web_pages:
  - https://example.com/free-vpn-list
```

- `tgchannel`：Telegram 频道列表，支持多种写法（完整 URL / 短链 / 频道名）。
- `subscribe`：直连订阅源（GitHub / 网站）。
- `web_pages`：网页模糊抓取源（博客、论坛等）。

### 2) 性能配置

```yaml
performance:
  max_workers: 64              # 订阅筛选 / 下载并发
  page_workers: 16             # TG 频道 + 网页抓取并发
  content_limit_mb: 3          # 下载限制（MB）
  request_timeout: 6           # 请求超时（秒）
```

- `max_workers`：订阅筛选 / 下载并发数（当前 64）。
- `page_workers`：Telegram 频道 + `web_pages` 页面抓取并发（当前 16，原来是串行；允许 1-64）。
- `content_limit_mb`：单次下载内容上限，避免超大页面耗尽内存。
- `request_timeout`：HTTP 请求超时（秒）。

### 3) 订阅采集质量控制 (Subscription Quality Control)

```yaml
quality_control:
  min_nodes: 3                 # 单个订阅最少节点数（少于此数将被过滤）
  enable_duplicate_check: true # 保留字段，代码未使用（节点级去重始终生效）
  enable_quality_check: true   # 启用基础质量检查
```

- `min_nodes`：单订阅最少节点数，低于则视为低质量。
- `enable_duplicate_check`：保留字段，代码未使用（去重按节点 URL 进行，始终生效）。
- `enable_quality_check`：订阅质量检查（空订阅、垃圾内容）。

### 4) 节点协议

```yaml
nodes:
  protocols:
    - vmess
    - ss
    - trojan
    - vless
    - hysteria2
```

说明：解析 / 提取时的协议正则在脚本里固定为这 5 种（其它协议会被忽略）；`nodes.protocols` 目前只用于 `scripts/self_check.py` 校验合法性，写错会给出 WARN。

### 5) 节点质量筛选 (quality_filter)

```yaml
quality_filter:
  max_workers: 64              # 节点连通性测试并发数
  connect_timeout: 5           # 连接超时时间 (秒)
  max_latency: 500             # 最大可接受延迟 (ms)
  min_speed: 0                 # 保留字段，代码未使用（当前不测速）

  # 智能采样与输出控制
  max_test_nodes: 5000         # 最大测试节点数
  max_output_nodes: 300        # 最终输出精选节点数
  min_guarantee: 300           # 保底数量（达到即停止测试）
  preferred_protocols_only: false  # 只测首选协议
  smart_sampling: true         # 启用智能采样算法

  # 区域策略 (Geo-IP)
  region_limit:
    enabled: true
    policy: score              # score: 降分模式 (推荐) / filter: 阻断模式
    allowed_countries: [US, KR, TW, JP, SG, CA, HK, DE] # 优选地区（不符则按 policy 扣分 / 丢弃）
    blocked_countries: [CN, IR, RU, KP]         # 风险地区（命中则按 policy 扣分 / 丢弃）

  preferred_protocols: [hysteria2, vless, trojan, vmess, ss]
```

- `max_workers`：节点连通性测试并发数（当前 64，对应异步信号量并发）。
- `connect_timeout`：连接超时（秒）。
- `max_latency`：最大可接受延迟（毫秒）。
- `min_speed`：保留字段，代码读入后未使用（当前版本不测下载速度）。
- `max_test_nodes`：最多测试节点数（当前 5000）。
- `max_output_nodes`：最终输出数量上限（当前 300）。
- `min_guarantee`：保底输出数量（当前 300；达标即停止测试）。
- `preferred_protocols_only`：只测试首选协议（`preferred_protocols` 里的协议，当前 false）。
- `preferred_protocols`：协议优先级列表（`hysteria2, vless, trojan, vmess, ss`）；评分时命中加 2 分。
- `smart_sampling`：保留字段，代码读入后未使用（实际为分批测速：首批按保底数×3 取批、之后每批 2000，达标即停，累计上限 20000）。
- `region_limit.allowed_countries`：优选地区名单（当前 `US, KR, TW, JP, SG, CA, HK, DE`）；国家不在名单内即视为地区不合格。
- `region_limit.blocked_countries`：风险地区名单（当前 `CN, RU, IR, KP`）；命中即视为地区不合格。
- `region_limit.policy`：地区不合格时，`score` 扣 50 分 / `filter` 直接丢弃。

### 6) 风险 / 钓鱼过滤 (risk_filter)

```yaml
risk_filter:
  enabled: true
  mode: score                # score: 降分 / filter: 丢弃
  penalty: 6                 # 单条规则扣分
  max_penalty: 18            # 扣分封顶
  max_path_len: 120          # path 超长视为可疑
  suspicious_tlds: [tk, xyz, top, icu, cyou, click, work, monster, gq, ml, ga, cf]
  phishing_keywords: [login, verify, account, secure, bank, payment, wallet, update, support, auth]
  allow_sni_domains: []
  allow_host_domains: []
  allow_path_keywords: []
  block_on:                  # 命中即丢弃的开关（默认全 false）
    sni_phishing: false
    host_phishing: false
    path_phishing: false
    allow_insecure: false
    security_none: false
```

- `mode`：`score`（按标记降分）/ `filter`（只要命中任一标记就丢弃）。
- `penalty` / `max_penalty`：单条标记扣分（6）与总扣分封顶（18）。
- `max_path_len`：path 超长视为可疑（当前 120）。
- `suspicious_tlds` / `phishing_keywords`：高风险域名后缀与关键词（检查 SNI、Host 头与 path）。
- `allow_*`：白名单，跳过对应域的钓鱼关键词检查。
- `block_on.*`：各标记是否直接丢弃（当前全部 `false`，只降分；`mode: filter` 时无视此项全部丢弃）。

### 7) IP 风险检测 (ip_risk_check)

```yaml
ip_risk_check:
  enabled: true
  provider: ipapi            # ipapi (免费) 或 abuseipdb (需 Key)
  check_top_nodes: 300       # 只检测前 N 个候选节点
  ipapi_behavior:
    exclude_hosting: true    # 机房 IP 降分 (保留但降低优先级)
    exclude_proxy: false     # 允许代理 IP
    exclude_mobile: false    # 允许移动网络
  max_risk_score: 50
  api_key: ""                # AbuseIPDB API Key（留空用 ipapi）
  asn_filter:
    enabled: true
    mode: score              # score: 降分 / filter: 丢弃
    penalty: 10
    asn_blacklist: []
    org_blacklist_keywords: []
    isp_blacklist_keywords: []
```

- `provider`：`ipapi`（免 Key）或 `abuseipdb`（需 Key）；选了 `abuseipdb` 但没配 `api_key` / `ABUSEIPDB_API_KEY` 时会自动回退 `ipapi`。
- `ipapi` 模式优先走 `http://ip-api.com/batch`（每次最多 100 个 IP，300 个节点约 3 次请求，秒级完成）；批量接口不可用时自动退回逐条 `json/{ip}` 请求（每条间隔 1.5s，约 7-8 分钟）。
- `check_top_nodes`：只检测前 N 个候选节点（当前 300），其余不检测直接保留。
- `ipapi_behavior`：`exclude_hosting`（机房 IP 风险 50，扣 5 分）、`exclude_proxy`（代理 IP 风险 60，扣 3 分）、`exclude_mobile`（移动 IP 风险 30，扣 2 分）；都未命中记为纯净 IP（风险 0，加 10 分）。
- `max_risk_score`：AbuseIPDB 模式的降分阈值（`abuseConfidenceScore > 50` 扣 10 分；`= 0` 加 3 分；`< 20` 加 1 分）。
- `asn_filter`：按 ASN / ORG / ISP 关键字匹配（仅 `ipapi` 模式生效），`mode: score` 每命中扣 `penalty` 分，`mode: filter` 直接丢弃。

### 8) CN 探测 / 测试代理 / 第三方拨测（可选）

```yaml
# CN 探测结果加权
cn_probe:
  enabled: false
  results_path: sub/cn_probe.json
  results_url: ""
  weight: 1.0
  max_latency: 800
  max_bonus: 6

# CN 测试代理
cn_test_proxy:
  enabled: false
  type: api            # api / http
  api_url: ""
  api_token: ""
  proxy_url: ""
  timeout: 8
  test_url: "https://www.google.com/generate_204"
  expected_status: 204
  required: true

# 第三方 CN 拨测 API
cn_probe_api:
  enabled: false
  url_template: ""
  method: GET
  timeout: 8
  headers: {}
  success_field: success
  success_values: [true, ok, 1]
  locations_path: data.locations
  location_name_field: city
  location_ok_field: ok
  ok_values: [true, ok, 1]
  require_locations: [北京, 上海, 广州]
```

- `cn_probe`：结果按 `host:port` 匹配节点——有 `cn_score` 时加分 `score/100 × max_bonus`，无分数时按 `cn_latency` 分档（<100ms 满额、<200ms 70%、<300ms 40%、<500ms 20%、> max_latency 反向扣分），最后乘以 `weight`。环境变量：`CN_PROBE_URL`（远端结果地址，优先于 `results_url`）、`CN_PROBE_TOKEN`（Bearer 鉴权）。当前默认 `enabled: false`。
- `cn_test_proxy`：用于模拟国内真实访问路径。`type: api` 时调用 `api_url`（Bearer `api_token`）；`type: http` 时经 `proxy_url` 访问 `test_url`（期望 `expected_status`）。`required: true` 时 CN 测试失败会直接丢弃节点。当前默认 `enabled: false`。
- `cn_probe_api`：按 `url_template` 调第三方拨测接口，用 `success_field` / `locations_path` / `location_*` 等字段解析返回结果。当前默认 `enabled: false`。

### 9) 动态盲选探测头 (dynamic_probe，Actions 推荐)

```yaml
dynamic_probe:
  enabled: true
  sample_size: 50
  min_success: 5
  force_proxy: true
  proxy_url: ""
  supported_protocols: [vless, trojan, vmess, ss, hysteria2]
  save_path: runtime/probe_head.json
```

- 环境变量：`DYNAMIC_PROBE_PROXY_URL`（可选，外部代理兜底）。
- 候选优先取自本轮 `sub/sub_all_url_check.txt`（订阅正文解析出的节点，真实可用率高于网页 / 频道直抓；没有该文件时退回 `sub/collected_nodes.txt`）。抽样前先过滤成 `generate_singbox_config.py` / `generate_mihomo_config.py` 能正确表达的节点——传输仅 `tcp / raw / ws / grpc`（排除 `xhttp` / `httpupgrade` 等新传输；ss 不带 `plugin`），vless 不接受 `encryption` 非 `none` 的节点；连通性测试后按延迟排序，前 15 个写进 `runtime/probe_head.json` 的 `candidates`，工作流用 `--candidate-index` 逐个起代理测试，首选不通就换下一个。

### 10) 订阅转换后端（Subconverter）

```yaml
subconverter_backends:       # 主要使用的转换后端列表
  - api.dler.io
  - sub.xeton.dev
  - api.v1.mk
  - sub.d1.mk

sub_convert_apis:            # 兼容旧配置的备用后端列表
  - api.dler.io
  - sub.xeton.dev
  - sub.id9.cc
  - sub.maoxiongnet.com
```

- `subconverter_backends`：主要使用的转换后端列表。
- `sub_convert_apis`：兼容旧配置的备用后端列表。

> 通知的配置见下一节「Telegram 汇总通知」。

---

## Telegram 汇总通知

全流程只有**一个** Telegram 发送点：GitHub Actions 整轮跑完（含提交推送）后，由 `scripts/notify_summary.py` 发一条汇总消息。项目内不保留 Discord / Server酱 / PushPlus 等其它通知渠道，通知只有 Telegram 汇总这一条。

筛选出的高质量节点（`sub/high_quality_nodes.txt`）在保存时由 `scripts/node_quality_filter.py` 同步写入 Base64 订阅文件 `sub/h.txt`（随仓库提交，可直接导入 Clash / Loon / Quantumult X / v2rayN）。

### 1. 配置 Telegram 通知

#### 创建 Telegram Bot

1. 在 Telegram 搜索 `@BotFather`
2. 发送 `/newbot` 创建 Bot，获得 **Bot Token**（格式：`123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`）
3. 给你的 Bot 发送一条消息

#### 获取 Chat ID

**方法一：使用 @userinfobot** — 搜索 `@userinfobot`，发送任意消息获得 **Chat ID**。

**方法二：通过 API** — `https://api.telegram.org/bot<YourBotToken>/getUpdates`，在返回 JSON 里找 `chat.id`。

#### 配置环境变量 / GitHub Secrets

在仓库 `Settings → Secrets and variables → Actions → New repository secret` 添加：

- `TELEGRAM_BOT_TOKEN`：Bot Token
- `TELEGRAM_CHAT_ID`：Chat ID

本地运行时可用同名环境变量：

```bash
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="your_chat_id"
```

### 2. 汇总消息示例

```
✅ SmartSub 抓取完成

抓取 1866 个 · 0.65 MB

🕐 开始: 10:12
⌛ 耗时: 4 小时 10 分 18 秒

运行详情
```

- 标题按 `JOB_STATUS` 区分：成功 `✅ SmartSub 抓取完成` / 失败 `❌ SmartSub 抓取失败` / 取消 `⚠️ SmartSub 抓取被取消`
- 「抓取」的节点数与文件体积取自 `sub/c.txt`（`scripts/main.py` 生成该文件时把数字记进 `runtime/subscription_stats.json`，通知直接读取，不重新统计）；不显示来源个数、精选节点、可用率与订阅链接
- 开始时间为北京时间（只到分），耗时按整个 job 计算
- 「运行详情」整行文字是超链接，点开直达本次 Actions run；消息里不出现裸网址
- 本地预览：`python scripts/notify_summary.py --dry-run`（同时打印 Markdown 版运行摘要）
- 同一份统计报告会写入 Actions 运行摘要（`GITHUB_STEP_SUMMARY`），运行结束后在 Actions run 页的 Summary 区显示标题、指标、开始时间、耗时、运行详情链接（以及存在时的运行报错与警告）
- 运行期间的报错与警告会保留：工作流步骤用 `scripts/note_issue.sh warn|error "消息"`、`self_check.py` 用 `warn()` / `error()` 记入 `runtime/run_issues.tsv`，同时发 `::warning::` / `::error::` 注解；收尾时以 `⚠️ ...` / `❌ ...` 行追加在耗时之后，Telegram 消息和 Summary 里都有（重复行自动去重，没有则省略）

---

## 📊 运行效果示例

当前仓库 `sub/sub_all.yaml` 记录的订阅源（2026-12-19 04:25 轮实测，`sub_all.yaml` 共 118 条）：

```
✅ 有效订阅: 115 个
   - Clash 订阅: 54 个
   - V2Ray 订阅: 58 个
   - 机场订阅: 3 个
   - 开心玩耍: 3 个（不计入 valid_count，仅存于 sub_all.yaml）
```

`scripts/main.py` 运行时还会在日志输出质量控制统计（检查总数、低质量订阅）与失效订阅数，具体数值随抓取源变化。

---

## 输出文件与节点来源

`sub/` 下的产物由工作流「提交并推送」步骤提交回仓库；`runtime/`、`sing-box`、`mihomo` 已在 `.gitignore` 中忽略；根目录的 `sub_merge*.txt` 由 `scripts/main.py` 本地生成，工作流不提交（只 `git add ./sub`）。当前 main 为 `6382567`（2026-12-19 04:25 轮，Actions 自动提交），共跟踪 38 个文件（根 6 + `.github` 1 + `scripts` 19 + `sub` 12）；下文行号以当前 `scripts/` 为准，数量为当前 `sub/`（2026-12-19 04:25 轮）的实测值，会随抓取结果波动。

### 根目录文件（本地生成）

| 文件 | 说明 |
|------|------|
| `sub_merge.txt` | **推荐** 通用聚合订阅（明文），包含所有链接和节点 |
| `sub_merge_base64.txt` | **推荐** 通用聚合订阅（Base64），可直接作为订阅链接使用 |

### `runtime/` 目录文件（运行期临时）

| 文件 | 说明 |
|------|------|
| `today.yaml` | 当日抓取的临时中转文件（运行结束即弃，不提交仓库） |
| `probe_head.json` | 动态盲选探测头（`candidates` 为前 15 个候选） |
| `quality_report.json` | 节点质量分析报告（统计、Top 10 等） |
| `source_health.json` | 来源健康状况（`clean_sources.py` 读取） |
| `stats.json` | 运行统计 |
| `subscription_stats.json` | `sub/c.txt` 的节点数与字节数（生成时记下，供收尾通知直接读取） |
| `run_issues.tsv` | 运行期报错 / 警告（`note_issue.sh` / `self_check.py` 追加，收尾通知读取） |
| `singbox-probe.json` / `mihomo-probe.yaml` | 本地探测代理配置 |
| `singbox.log` / `mihomo.log` | 本地探测代理日志 |

### 节点格式规范

高质量节点输出（`sub/high_quality_nodes.txt`）节点名为标准化命名格式：

```
{国旗Emoji} {国家代码} {协议} {序号} [CN-OK]
```

**示例**：
```
🇺🇸 US Vless 1
🇨🇦 CA Vless 3
🇯🇵 JP Vmess 12
🇸🇬 SG Trojan 20 [CN-OK]
```

**字段说明**：
- **国旗Emoji**: 节点所在国家 / 地区的旗帜（未识别时为 🌐）
- **国家代码**: ISO 3166-1 alpha-2 标准代码（US, JP, SG 等；未识别时为 UNK）
- **协议**: 节点协议类型（Vless, Vmess, Trojan, Ss, Hysteria2）
- **序号**: 按综合得分排序后的编号（1 起）
- **`[CN-OK]`**: 仅当启用 CN 探测且该节点通过时追加

节点名写入节点 URL 的 `#` 片段（VMess 写入 JSON 的 `ps` 字段）；IP 风险值、综合得分不写进节点名，只参与排序并记录在 `runtime/quality_report.json`。

> **注意**: `sub/collected_nodes.txt` 中的节点为原始格式（未重命名），仅 `high_quality_nodes.txt` 采用上述标准化格式。

### 节点质量筛选工具（`scripts/node_quality_filter.py`）

**读取优先级**：

```
1. 优先读取: sub/sub_all_url_check.txt  （若存在，只取含 '://' 的行）
2. 备用读取: sub/collected_nodes.txt    （若前者不存在）
```

**输出位置**：

```
sub/high_quality_nodes.txt     # 高质量节点列表（节点名已标准化，最多 max_output_nodes 条，当前 300）
sub/h.txt                      # high_quality_nodes.txt 的 Base64 编码（可直接导入）
runtime/quality_report.json    # 质量分析报告（统计、Top 10 等）
```

---

## 🤖 GitHub Actions 自动化

本项目完全支持 GitHub Actions，实现自动化抓取：

### 工作流说明

工作流文件位于 `.github/workflows/fetch.yml`（workflow 名称 `SmartSub`）：

1. **触发**:
   - 定时：每 4 小时运行一次（cron `0 */4 * * *`，UTC 00/04/08/12/16/20 点，即北京时间 08/12/16/20/00/04 点）
   - 手动：可在 Actions 页面手动触发（`workflow_dispatch`）
2. **并发**：同一 ref 上串行排队（`concurrency: fetch-subscriptions-${{ github.ref }}`，`cancel-in-progress: false`）
3. **超时**：整个 job 90 分钟
4. **执行流程**（步骤）:
   - 记录开始时间（`JOB_START_EPOCH`）、迁出代码、安装 Python、加载 pip 与 sing-box/mihomo 二进制缓存（缓存 key 用 `github.run_id` 滚动保存）、设置 `Asia/Shanghai` 时区、安装依赖
   - 配置自检（`scripts/self_check.py`）与可选 Secrets 概况检查（`scripts/validate_secrets.sh`，只输出 Telegram / AbuseIPDB 配置状态）
   - 抓取订阅源（`scripts/main.py`）
   - 盲选探测头（`scripts/node_quality_filter.py --probe-only`）
   - 依次尝试探测头候选（`--candidate-index` 0-14）启动 sing-box 本地代理，逐个测通为止；全部不可用再回退 mihomo 同样逐个候选尝试
   - 可选：拉取 CN 探测结果（配置 `CN_PROBE_URL` 时）
   - 筛选高质量节点（`scripts/node_quality_filter.py`，单步超时 20 分钟；同时生成 `sub/h.txt`）
   - 生成 Clash 配置（`scripts/generate_clash_yaml.py`：`sub/collected_nodes.txt` → `sub/c.yaml`，`sub/high_quality_nodes.txt` → `sub/h.yaml`）
   - 生成 sing-box 配置（`scripts/generate_singbox_json.py`：`sub/collected_nodes.txt` → `sub/c.json`，`sub/high_quality_nodes.txt` → `sub/h.json`；若本轮已下载 `./sing-box` 则再跑 `scripts/sanitize_singbox_config.py --config sub/c.json --sing-box ./sing-box`（`sub/h.json` 同法），逐条剔除 `sing-box check` 不过的 outbound 直到通过，每份最多剔除 300 个，仍不通过则记 error 注解）
   - 提交 `sub/` 产物到仓库（冲突时 `rebase -X theirs` 取本轮版本并重试）
   - 收尾推送一条 Telegram 汇总，并把同一份统计报告写入 Actions 运行摘要（`scripts/notify_summary.py`，`if: always()`）

> 代理二进制（sing-box / mihomo）在需要启动本地探测代理时会自动下载最新版：`download_singbox.py` / `download_mihomo.py` 先查 GitHub `releases/latest`（工作流把 `GITHUB_TOKEN` 传进环境，走认证额度避免匿名限流；API 失败就退回 `https://github.com/<repo>/releases/latest` 的跳转地址取 tag）。本地缓存文件按实际 tag 命名（如 `sing-box-v1.14.9-linux-amd64`、`mihomo-v1.19.35-linux-amd64`），解析到新 tag 就会重新下载，不会被旧的 `latest` 缓存卡住。

### ✅ 发布前检查

```bash
python scripts/self_check.py
```

建议在提交/发布前运行，确保配置无明显问题、协议范围一致。

### 🧹 订阅源清理

```bash
python scripts/clean_sources.py
```

依据最近一次运行生成的 `runtime/source_health.json`，自动移除 404/410 与低质量来源，并做去重。

### 首次部署

1. Fork 本仓库
2. 配置可选的 Secrets（Settings → Secrets → Actions；仓库自带的 `GITHUB_TOKEN` 用于提交与下载，无需手动配置）：
   - 可选：`TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`（汇总通知）、`ABUSEIPDB_API_KEY`、`CN_PROBE_URL` / `CN_PROBE_TOKEN`
   - 可选仓库变量：`DYNAMIC_PROBE_PROXY_URL`（本地代理失败时的兜底代理）
3. 手动触发一次工作流验证配置
4. 完成！之后将自动运行

---

## 故障排查指南

### 运行失败 / 缺少依赖

```bash
pip install -r requirements.txt
```

如果网络较慢，可使用镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

---

### 配置自检失败

```bash
python scripts/self_check.py
```

- 检查 `scripts/config.yaml` 是否存在与格式是否正确  
- 检查协议范围（仅允许 vmess/ss/trojan/vless/hysteria2）  
- 提示订阅源重复条目

自检结果只输出 `WARN` / `SELF-CHECK OK (with N warning(s))`，退出码通常仍为 0；只有配置缺失或 YAML 解析失败才返回 1。自检的 `WARN`/`ERROR` 会记入 `runtime/run_issues.tsv`（Actions 里同时发 `::warning::` / `::error::` 注解），收尾的 Telegram 消息与 Actions 运行摘要会带出这些报错与警告。

---

### 订阅源清理

```bash
python scripts/clean_sources.py
```

读取最近一次运行生成的 `runtime/source_health.json`（不存在时回退读 `sub/failed_subscriptions.log` 里的 `http_404`/`http_410` 记录），移除失效/低质量 URL 并做大小写去重。清理范围为 `tgchannel`、`subscribe`、`web_pages`、`subconverter_backends`、`sub_convert_apis` 五组列表；写回前会把原配置备份成 `scripts/config.yaml.bak`（仅首次），写回使用 `yaml.dump`，原有注释会丢失。

---

### 没有抓到订阅/节点

可能原因与处理：
1) 订阅源失效 → 检查 `scripts/config.yaml` 中的 `tgchannel/subscribe/web_pages`。  
2) 网络受限 → 设置 `HTTP_PROXY/HTTPS_PROXY`。  
3) 质量控制过严 → 调低 `quality_control.min_nodes` 或关闭 `enable_quality_check`。  

---

### Telegram 频道抓取失败（403/429）

- `scripts/main.py` 抓频道页是单次请求不重试，状态码 ≥400 会直接跳过该页；Telegram 有访问频控，建议降低 `performance.max_workers`（页面并发）或增加 `request_timeout`。
- 必要时使用代理环境变量：

```bash
export HTTP_PROXY="http://127.0.0.1:7890"
export HTTPS_PROXY="http://127.0.0.1:7890"
```

---

### 节点筛选结果为 0

常见原因：
1) `sub/collected_nodes.txt` 或 `sub/sub_all_url_check.txt` 为空  
2) `quality_filter.max_latency` 太低，节点都被判超时  
3) CN 测试代理失败且 `cn_test_proxy.required=true`  
4) `preferred_protocols_only: true` 只保留首选协议，或 `risk_filter.mode: filter` 命中即丢

建议：
- 先跑 `scripts/main.py` 确保输入存在  
- 放宽 `max_latency`  
- 或暂时关闭 CN 真实性检测

---

### sing-box / mihomo 下载失败

`download_singbox.py` / `download_mihomo.py` 每次运行都会解析最新 release：

- 工作流已把 `GITHUB_TOKEN` 传给下载脚本（API 认证额度，不易撞匿名限流 `HTTP 403 rate limit exceeded`）；
- API 仍失败时会退回 `releases/latest` 网页跳转取 tag 并直接拼标准资产地址（`sing-box-<ver>-linux-amd64.tar.gz` / `mihomo-linux-amd64-<tag>.gz`），日志里会有 `[warn] GitHub API releases/latest 请求失败，改用网页跳转`；
- 缓存文件按版本命名（`~/.cache/smartsub/sing-box-v1.14.9-linux-amd64` 等），如果本地仍缺新版就重新下载；
- 若两种解析方式都失败（网络断开），「启动本地探测代理」步骤会失败；「运行节点质量筛选」仍会执行（条件为 `success() || failure()`），「提交并推送」因默认成功条件不执行，收尾的「汇总通知」为 `always()` 仍会发出（标题为 `❌ SmartSub 抓取失败`）。

---

### Actions 里探测代理失败

工作流会按候选逐个尝试：先 sing-box（`--candidate-index` 0-14），全部候选都测不通再用 mihomo 同样逐个尝试，两者都失败才跳过本地代理：
- 检查 `runtime/singbox.log` 与 `runtime/mihomo.log`
- 确认 `runtime/probe_head.json` 是否生成、`candidates` 是否有多个候选（候选优先来自 `sub/sub_all_url_check.txt`；没有探测头时不会启动代理）
- 探测头只从生成器能表达的节点里抽样：传输限 `tcp / raw / ws / grpc`（`xhttp` / `httpupgrade` 等会被排除）、vless 排除带 `encryption` 非 `none` 的节点、ss 排除带 `plugin` 的节点；可打开 `runtime/probe_head.json` 抽查候选
- 需要兜底代理时在仓库 Variables 里设置 `DYNAMIC_PROBE_PROXY_URL`（Settings → Secrets and variables → Actions → Variables）
