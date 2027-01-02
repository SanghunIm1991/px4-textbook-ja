#!/usr/bin/env bash
# 互いに依存しない点検を同時に動かし、結果を1つにまとめて出す。使い方: bash tools/check_all.sh [--before <直す前の控えのフォルダ>] <chapters/ のページ> [...]
# 動かすもの: 書式と文体（check_chapter.py）、HTML（static-checks.sh）、全ページのリンク、用語のリンクの抜け、略語集との照合、全ページの色の差（check_colors.py）、動く図の動きと表の食い違い（make_motion.py）、tools/ の自己点検。
# 全文は work/check-<名前>.txt。画面には、読む行のある点検だけを60行まで出し（超えたら全文の場所も）、問題の無い点検は最後に名前だけを、自己点検は成功した数を出す。
# 書式と文体・HTML は、最後にコミットした版と比べて増えた指摘だけを出し、前からある指摘は件数にする（tools/new_notes.py）。変えていないページと新しいページは全部を出す。
# 動かなかった点検（使い方の誤り、異常終了、出力なし）は「動いていない」と出し、終了コード 1。リンク切れ、用語のリンクの抜け、色の差の不足、動きと表の食い違いも 1。ほかの指摘があるだけなら 0。ほかの check_all.sh が動いているときは 3。
# --before を付けると、同じ名前の控えとの --compare と --seams も動かし、消えたもの（文を含む）・参照の行と、つなぎ目の数を出す。つなぎ目は全文（work/<章>-seams.txt）を読む。
# 含まないもの: --expand、--shared、図の描画。別に行う。
set -u -o pipefail
before=""; [ "${1-}" != --before ] || { before="${2-}"; shift 2 || exit 2; }
[ $# -ge 1 ] || { echo "使い方: bash tools/check_all.sh [--before <控えのフォルダ>] <chapters/ のページ> [...]"; exit 2; }
cd "$(git rev-parse --show-toplevel)" || exit 1
for page in "$@"; do
  [[ "$page" == chapters/*.html && -f "$page" ]] || { echo "chapters/ のページではない: $page"; exit 2; }  # check_chapter.py は chapters/ の中のページ専用
  [ -z "$before" ] || [ -f "$before/$(basename "$page")" ] || { echo "控えが無い: $before/$(basename "$page")"; exit 2; }
done
static=~/.claude/skills/pages-html-page/references/static-checks.sh
mkdir -p work
# 結果のファイル（work/check-*.txt）は1組だけなので、2つ同時に動くと混ざる。動いている間だけ印を置き、2つ目は止める
lock=work/check-all.lock
mkdir "$lock" 2>/dev/null || { echo "ほかの check_all.sh が動いているので止めた。動いていないのに出るときは、強制終了で残った印なので、消してからやり直す: rmdir $lock"; exit 3; }
trap 'wait; rmdir "$lock"' EXIT  # 途中で止められても、裏の点検が書き終わるまで印を残す
names=()
differ() {  # differ <ページ>: 控えとの比較とつなぎ目。画面には、読む行だけを出す
  local out; out=$(py -3.13 -I tools/check_chapter.py --compare "$before/$(basename "$1")" "$1") || return 1
  echo "$out" | grep -E '^(名前|リンク|節の番号): 消えた [1-9]|^消えた文 [1-9]|^消えた見出し|^  |^足した参照'
  out=$(py -3.13 -I tools/check_chapter.py --seams "$before/$(basename "$1")" "$1") || return 1
  echo "$out" | grep '^変わった所'
}
start() {  # start <名前> <コマンド...>
  local name="$1"; shift
  names+=("$name")
  { "$@" > "work/check-$name.txt" 2>&1; echo $? > "work/check-$name.code"; } &
}
alive() {  # 前の版の点検が壊れていたら、比べずに全部を出させる印を書く
  grep -q '指摘' "$1" && ! grep -qE 'Traceback|使い方:' "$1" || echo "前の版の点検が動いていない" >> "$1"
}
base() {  # 直しのあるページの、最後にコミットした版を同じ道具で点検する。結果は work/base-<名前>.txt
  local page old=()
  mkdir -p work/base
  for page in "$@"; do
    git diff --quiet HEAD -- "$page" 2>/dev/null || git show "HEAD:$page" > "work/base/$(basename "$page")" 2>/dev/null || continue
    git diff --quiet HEAD -- "$page" 2>/dev/null || old+=("work/base/$(basename "$page")")
  done
  : > work/base-page.txt
  [ ${#old[@]} = 0 ] || { py -3.13 -I tools/check_chapter.py "${old[@]}" > work/base-page.txt 2>&1; alive work/base-page.txt; } &
  for page in "$@"; do
    { : > "work/base-html-$(basename "$page" .html).txt"
      [[ " ${old[*]-} " != *" work/base/$(basename "$page") "* ]] || bash "$static" "work/base/$(basename "$page")" > "work/base-html-$(basename "$page" .html).txt" 2>&1
      [[ " ${old[*]-} " != *" work/base/$(basename "$page") "* ]] || alive "work/base-html-$(basename "$page" .html).txt"; } &
  done
}
start page py -3.13 -I tools/check_chapter.py "$@"
for page in "$@"; do start "html-$(basename "$page" .html)" bash "$static" "$page"; done  # 1回に1ページしか見ない道具なので分ける
base "$@"
[ -z "$before" ] || for page in "$@"; do start "differ-$(basename "$page" .html)" differ "$page"; done
start links py -3.13 -I tools/check_links.py
start abbr py -3.13 -I tools/check_chapter.py --abbr
start colors py -3.13 -I tools/check_colors.py
start motion py -3.13 -I tools/make_motion.py
start terms py -3.13 -I tools/term_links.py --per each chapters/ch*.html chapters/flight-law.html chapters/parts-assembly.html chapters/tips.html chapters/cpp-notes.html  # 用語のリンクの抜けと、対応表との違い
for tool in check_chapter check_links connect_chapter build_request apply_review apply_edits guard_write check_done new_notes render_figures split_log term_links check_colors make_sample make_motion; do
  start "self-$tool" py -3.13 -I "tools/$tool.py" --self-test
done
wait
bad=0; fine=(); tested=0
clean='対応表どおり$|^合計 [0-9]+ 件$|問題 0 件$|^指摘 0 件$|^  増えた指摘なし: '  # 問題が無いことを言う行。これだけの点検は、名前だけを出す
for name in "${names[@]}"; do
  out="work/check-$name.txt"; code=$(cat "work/check-$name.code"); rm -f "work/check-$name.code"
  case "$name" in
    self-*) last=$(tail -n 1 "$out")
            if [ "$code" = 0 ] && [[ "$last" == *成功* ]]; then tested=$((tested + 1)); else echo "$name: $last"; echo "  動いていないか、失敗（終了コード $code、全文 $out）"; bad=1; fi ;;
    *) shown="$out"
       case "$name" in page|html-*) shown="work/check-$name-new.txt"
         py -3.13 -I tools/new_notes.py "$out" "work/base-$name.txt" > "$shown" || { echo "  比べられなかったので全部を出す"; shown="$out"; } ;; esac
       trouble=""
       # 指摘ありの終了コードは道具ごとに違うので、結果の行が出ているかで見分ける
       grep -qE '指摘|問題 [0-9]+ 件|^変わった所' "$out" && ! grep -qE 'Traceback|使い方:' "$out" || trouble="動いていない: $name"
       # リンク切れ、用語のリンクの抜け、色の差の不足、動きと表の食い違いは、候補でなく確かな誤りなので、終了コードでも知らせる
       [[ "$name" != links && "$name" != terms && "$name" != colors && "$name" != motion ]] || [ "$code" = 0 ] || trouble="${trouble:-直す誤りがある}"
       if [ -z "$trouble" ] && ! grep -qvE "$clean" "$shown"; then fine+=("$name"); continue; fi
       lines=$(grep -cvE "$clean" "$shown"); echo "== $name（終了コード $code、全文 $out）"; grep -vE "$clean" "$shown" | head -n 60
       [ "$lines" -le 60 ] || echo "  続きがある。読む: $shown"
       [ -z "$trouble" ] || { echo "  $trouble（全文 $out）"; bad=1; } ;;
  esac
done
echo "問題なし: ${fine[*]-}"
echo "自己点検: $tested 個が成功"
exit $bad
