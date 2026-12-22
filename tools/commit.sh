#!/usr/bin/env bash
# 名指ししたファイルだけをコミットする。使い方: bash tools/commit.sh "<要約>" "<Co-Authored-By の行>" <ファイル...>
# 止まるとき: git add の失敗、名指ししたファイルとステージの一覧の不一致（変更の無いファイルを名指しした場合も）、機密語・メールアドレス・パスの検出。
# 見ていないこと: ファイルの中身が意図どおりか。push はしない。
set -u -o pipefail
[ $# -ge 3 ] || { echo "使い方: commit.sh \"<要約>\" \"<Co-Authored-By の行>\" <ファイル...>"; exit 2; }
summary="$1"; trailer="$2"; shift 2
case "$trailer" in "Co-Authored-By: "*) ;; *) echo "2つめの引数が Co-Authored-By の行でない"; exit 2 ;; esac
cd "$(git rev-parse --show-toplevel)" || exit 1
source ~/.claude/skills/git-conventions/references/push_scan_core.sh || { echo "点検のスクリプトを読み込めない"; exit 1; }
[ -n "${SECRET_PAT:-}" ] && [ -n "${MAIL_PAT:-}" ] && [ -n "${PATH_PAT:-}" ] || { echo "点検のパターンが空"; exit 1; }

git add -- "$@" || { echo "git add に失敗したので止めた"; exit 1; }
staged=$(git -c core.quotepath=off diff --cached --name-only --no-renames | LC_ALL=C sort)
named=$(printf '%s\n' "$@" | sed 's#^\./##' | LC_ALL=C sort -u)
if [ "$staged" != "$named" ]; then
  echo "名指ししたファイルとステージの一覧が合わないので止めた（< 名指しだけ、> ステージだけ）"
  diff <(echo "$named") <(echo "$staged") | grep '^[<>]'
  exit 1
fi
git diff --cached --stat
hits=$(git diff --cached -U0 | grep '^+' | grep -v '^+++' | grep -ciE "$SECRET_PAT|$MAIL_PAT|$PATH_PAT")
[ "$hits" = 0 ] || { echo "機密語などの点検に $hits 行が当たったので止めた"; exit 1; }
git commit -q -m "[claude] $summary" -m "$trailer" && git log --oneline -1
