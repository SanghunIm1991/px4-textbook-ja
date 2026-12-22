#!/usr/bin/env bash
# 名指ししたファイルだけをコミットする（入れ忘れと、余分なファイルの混入を防ぐ）。使い方: bash tools/commit.sh "<要約>" "<Co-Authored-By の行>" <ファイル...>
# 止まるとき: git add の失敗、名指ししたファイルとステージの一覧の不一致（変更の無いファイルを名指しした場合も）。
# 止まってもステージは残る。余分なファイルは git restore --staged <ファイル> で外してから、もう一度実行する。
# 削除と改名は、git rm・git mv を使わず作業ツリーで行い、消えたパスと新しいパスの両方を名指しする。
# 見ていないこと: ファイルの中身。push はしない。
set -u -o pipefail
[ $# -ge 3 ] || { echo "使い方: commit.sh \"<要約>\" \"<Co-Authored-By の行>\" <ファイル...>"; exit 2; }
summary="$1"; trailer="$2"; shift 2
case "$trailer" in "Co-Authored-By: "*) ;; *) echo "2つめの引数が Co-Authored-By の行でない"; exit 2 ;; esac
cd "$(git rev-parse --show-toplevel)" || exit 1

git add -- "$@" || { echo "git add に失敗したので止めた"; exit 1; }
staged=$(git -c core.quotepath=off diff --cached --name-only --no-renames | LC_ALL=C sort)
named=$(printf '%s\n' "$@" | sed 's#^\./##' | LC_ALL=C sort -u)
if [ "$staged" != "$named" ]; then
  echo "名指ししたファイルとステージの一覧が合わないので止めた（< 名指しだけ、> ステージだけ）"
  diff <(echo "$named") <(echo "$staged") | grep '^[<>]'
  echo "ステージは残っている。余分なファイルは git restore --staged <ファイル> で外す"
  exit 1
fi
git diff --cached --stat
git commit -q -m "[claude] $summary" -m "$trailer" && git log --oneline -1
