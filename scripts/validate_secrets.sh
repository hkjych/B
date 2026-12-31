#!/bin/bash
# Secrets 验证脚本
# 用于检查 GitHub Actions Secrets 配置情况

set -e  # 遇到错误立即退出

echo "🔐 开始验证 Secrets 配置..."
echo ""

# ============================================
# 检查可选 Secrets
# ============================================

echo "📮 检查可选配置..."

optional_count=0

if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
    echo "✅ Telegram 汇总通知已配置"
    optional_count=$((optional_count + 1))
else
    echo "ℹ️  Telegram 汇总通知未配置（可选）"
fi

if [ -n "$ABUSEIPDB_API_KEY" ]; then
    echo "✅ AbuseIPDB API Key 已配置"
    optional_count=$((optional_count + 1))
fi

if [ $optional_count -eq 0 ]; then
    echo "ℹ️  未配置可选功能（Telegram 汇总通知 / AbuseIPDB API Key）"
fi

# ============================================
# 总结
# ============================================

echo ""
echo "═══════════════════════════════════════"
echo "✅ Secrets 验证完成"
echo "═══════════════════════════════════════"
echo ""

exit 0
