#!/usr/bin/env bash
# push のあと、変えたページの公開版が手元と一致するまで、全ページを同時に確かめる。使い方: bash tools/check_published.sh <push の前のコミット>
# 見るのは、指定したコミットから origin/master までに変わった index.html・chapters/・assets/。3分で一致しなければ「不一致」を出し、終了コード 1。
# 一致したら、docs/handoff.md の、公開で古くなりうる言い方（まだ push していない、確認待ち、〜も済み など）を表示する。言い方が違う古い記述は出ない。
# 結果は work/published-<origin/master>.txt に、日時と範囲を付けて追記する（変わったページが無いときは残さない。レビュー役が確かめられるように。work/ は Git 管理外）。
# 見ていないこと: 表示の崩れ、消したページが公開版からも消えたか。
set -u -o pipefail
[ $# -eq 1 ] || { echo "使い方: check_published.sh <push の前のコミット>"; exit 2; }
cd "$(git rev-parse --show-toplevel)" || exit 1
site=https://sanghunim1991.github.io/px4-textbook-ja
files=$(git diff --name-only --diff-filter=d "$1" origin/master -- index.html chapters assets) || exit 2
[ -n "$files" ] || { echo "変わった公開ページは無い"; exit 0; }
one() {
  local end=$((SECONDS + 180))
  while :; do
    curl -sf --max-time 20 "$site/$1?v=$(date +%s)" | cmp -s - <(git show "origin/master:$1") && { echo "一致 $1"; return 0; }
    [ $SECONDS -lt $end ] || { echo "不一致 $1"; return 1; }
    sleep 10
  done
}
main() {
pids=()
for f in $files; do one "$f" & pids+=($!); done
bad=0
for p in "${pids[@]}"; do wait "$p" || bad=1; done
[ $bad = 0 ] && { echo "== 申し送りの、古くなりうる行（直すか消す。残すなら今も正しいことを確かめる）"
  LC_ALL=C.UTF-8 grep -noE '.{0,40}(push していない|未公開|公開はまだ|未承認|承認待ち|確認待ち|選んでもらう|作業中|[はも]済み|【済み).{0,40}' docs/handoff.md || echo "  無し"; }
return $bad
}
mkdir -p work
{ echo "#### $(date "+%F %T") 範囲 $1..$(git rev-parse --short origin/master)"; main; } 2>&1 | tee -a "work/published-$(git rev-parse --short origin/master).txt"
exit "${PIPESTATUS[0]}"
