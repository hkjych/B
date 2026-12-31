#!/usr/bin/env bash
# 记录一次运行报错/警告：
#   1) 打印 GitHub Actions 注解（::warning:: / ::error::），运行页会保留为 Warning/Error；
#   2) 追加到 runtime/run_issues.tsv，收尾的 scripts/notify_summary.py 会把它们带进
#      Telegram 汇总消息和 Actions 运行摘要（Summary）。
#
# 用法: bash scripts/note_issue.sh warn "消息"
#       bash scripts/note_issue.sh error "消息"
set -u

level="${1:-warn}"
shift || true
msg="$*"

case "$level" in
  error)
    icon="❌"
    kind="error"
    ;;
  warn|warning)
    icon="⚠️"
    kind="warning"
    ;;
  *)
    echo "note_issue.sh: 未知级别 $level（应为 warn / error）" >&2
    exit 2
    ;;
esac

if [ -z "$msg" ]; then
  echo "note_issue.sh: 缺少消息内容" >&2
  exit 2
fi

printf '::%s::%s\n' "$kind" "$msg"
mkdir -p runtime
printf '%s\t%s\n' "$icon" "$msg" >> runtime/run_issues.tsv
exit 0
