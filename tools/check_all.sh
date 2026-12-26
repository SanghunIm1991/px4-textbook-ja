#!/usr/bin/env bash
# 互いに依存しない点検を同時に動かし、結果を1つにまとめて出す。使い方: bash tools/check_all.sh <chapters/ のページ> [...]
# 動かすもの: 書式と文体（check_chapter.py）、HTML（static-checks.sh）、全ページのリンク、略語集との照合、tools/ の自己点検。
# 全文は work/check-<名前>.txt。画面には、点検は全文を（60行を超えたら先頭だけと全文の場所を）、自己点検は最後の1行を出す。
# 動かなかった点検（使い方の誤り、異常終了、出力なし）は「動いていない」と出し、終了コード 1。リンク切れも 1。ほかの指摘があるだけなら 0。
# 含まないもの: --seams と --compare（書き直しの前の控えが要る）、--expand、--shared、図の描画。別に行う。
set -u -o pipefail
[ $# -ge 1 ] || { echo "使い方: bash tools/check_all.sh <chapters/ のページ> [...]"; exit 2; }
cd "$(git rev-parse --show-toplevel)" || exit 1
for page in "$@"; do
  [[ "$page" == chapters/*.html && -f "$page" ]] || { echo "chapters/ のページではない: $page"; exit 2; }  # check_chapter.py は chapters/ の中のページ専用
done
static=~/.claude/skills/pages-html-page/references/static-checks.sh
mkdir -p work
names=()
start() {  # start <名前> <コマンド...>
  local name="$1"; shift
  names+=("$name")
  { "$@" > "work/check-$name.txt" 2>&1; echo $? > "work/check-$name.code"; } &
}
start page py -3.13 -I tools/check_chapter.py "$@"
for page in "$@"; do start "html-$(basename "$page" .html)" bash "$static" "$page"; done  # 1回に1ページしか見ない道具なので分ける
start links py -3.13 -I tools/check_links.py
start abbr py -3.13 -I tools/check_chapter.py --abbr
for tool in check_chapter check_links connect_chapter build_request apply_review apply_edits guard_write check_done; do
  start "self-$tool" py -3.13 -I "tools/$tool.py" --self-test
done
wait
bad=0
for name in "${names[@]}"; do
  out="work/check-$name.txt"; code=$(cat "work/check-$name.code"); rm -f "work/check-$name.code"
  case "$name" in
    self-*) last=$(tail -n 1 "$out"); echo "$name: $last"
            { [ "$code" = 0 ] && [[ "$last" == *成功* ]]; } || { echo "  動いていないか、失敗（終了コード $code、全文 $out）"; bad=1; } ;;
    *) lines=$(wc -l < "$out"); echo "== $name（終了コード $code、$lines 行）"; head -n 60 "$out"
       [ "$lines" -le 60 ] || echo "  続きがある。全文を読む: $out"
       # 指摘ありの終了コードは道具ごとに違うので、結果の行が出ているかで見分ける
       grep -qE '指摘|問題 [0-9]+ 件' "$out" && ! grep -qE 'Traceback|使い方:' "$out" || { echo "  動いていない: $name（全文 $out）"; bad=1; }
       # リンク切れは候補でなく確かな誤りなので、終了コードでも知らせる
       [ "$name" != links ] || [ "$code" = 0 ] || { echo "  リンクに問題がある（全文 $out）"; bad=1; } ;;
  esac
done
exit $bad
