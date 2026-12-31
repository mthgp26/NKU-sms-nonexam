#!/usr/bin/env bash
# Create or update the labels used by the submission workflow.
set -euo pipefail

repo="${1:-${GITHUB_REPOSITORY:-}}"

if [[ -z "$repo" ]]; then
  echo "usage: $0 [owner/repo] (or set GITHUB_REPOSITORY)" >&2
  exit 2
fi

ensure_label() {
  gh label create "$1" \
    --repo "$repo" \
    --color "$2" \
    --description "$3" \
    --force >/dev/null
}

ensure_label "submission:pdf" "0B6E4F" "PDF 资料投稿"
ensure_label "submission:project" "6D28D9" "GitHub 项目登记"
ensure_label "status:review" "D97706" "机器人检查通过，等待维护者审核"
ensure_label "status:approved" "16A34A" "维护者已批准，等待机器人发布"
ensure_label "status:published" "2563EB" "已发布到资料库"
ensure_label "status:invalid" "DC2626" "需要修改，尚未通过检查"
ensure_label "support:contact" "6B7280" "联系维护者、纠错或下架"

echo "投稿相关标签已就绪。"
