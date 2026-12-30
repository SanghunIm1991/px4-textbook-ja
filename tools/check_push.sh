#!/usr/bin/env bash
# push の前の点検。PC 共通の点検（機密語・メールアドレス・パス・作成者・公開範囲）と、「公開の前に」と決めた約束の表示を、続けて行う。使い方: bash tools/check_push.sh
# 約束は、docs/handoff.md の「公開の前に」を含む行をそのまま出す。済んだかは判定しないので、読んで決める（docs/workflow.md の手順9）。
# QA表が5万文字を超えたら知らせる（終了コードには入れない。docs/workflow.md の「QA表の切り離し」）。
# 読むだけで、push はしない。終了コードは共通の点検のもの（0 = 止める理由なし、1 = 確かめが要る、2 = 動いていない）。約束を読めなければ 2。
# 結果は work/push-<HEAD>.txt に、日時と範囲を付けて追記する（レビュー役が、点検をしたかを確かめられるように。work/ は Git 管理外）。
# 見ていないこと: 別の言葉で書いた約束、QA表だけに書いた約束。
set -u -o pipefail
[ $# -eq 0 ] || { echo "使い方: bash tools/check_push.sh"; exit 2; }
cd "$(git rev-parse --show-toplevel)" || exit 2

main() {
bash ~/.claude/skills/git-conventions/references/push_scan_core.sh --expect-public origin/master..HEAD
code=$?

echo "== 「公開の前に」と決めた約束（docs/handoff.md）"
grep -n '公開の前に' docs/handoff.md
case $? in
  0) echo "  残っているものがあれば、push の前にユーザーに伝え、このまま公開してよいかを尋ねる（push を先に頼まれていても同じ）" ;;
  1) echo "  無い" ;;
  *) echo "  読めなかった"; code=2 ;;
esac
echo "== QA表の大きさ（docs/qa_log.md。5万文字を超えたら、作業の区切りで切り離す）"
py -3.13 -I -c 'import sys; n = len(open("docs/qa_log.md", encoding="utf-8").read()); sys.stdout.reconfigure(encoding="utf-8"); print(f"  {n:,} 文字" + ("。超えている" if n > 50000 else ""))' || echo "  数えられなかった"
echo "終了コード $code"
return $code
}
mkdir -p work
{ echo "#### $(date "+%F %T") 範囲 $(git rev-parse --short origin/master)..$(git rev-parse --short HEAD)（同じなら、push のあとに動かしたもの）"; main; } 2>&1 | tee -a "work/push-$(git rev-parse --short HEAD).txt"
exit "${PIPESTATUS[0]}"
