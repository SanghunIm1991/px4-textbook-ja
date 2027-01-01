#!/usr/bin/env bash
# 名指ししたファイルだけをコミットする（入れ忘れと、余分なファイルの混入を防ぐ）。使い方: bash tools/commit.sh "<要約>" "<Co-Authored-By の行>" <ファイル...>
# 題の先頭の [claude] は自動で付くので、要約には書かない（書いても、二重にならないように取り除く）。
# 止まるとき: git add の失敗、名指ししたファイルとステージの一覧の不一致（変更の無いファイルを名指しした場合も）。
# 止まってもステージは残る。余分なファイルは git restore --staged <ファイル> で外してから、もう一度実行する。
# 削除と改名は、git rm・git mv を使わず作業ツリーで行い、消えたパスと新しいパスの両方を名指しする。
# 書き終えた章（chapters/ の、コミット済みのページ）を直したときは、--compare と --seams の結果（work/<章>-compare.txt・-seams.txt）が章より新しくなければ、ステージする前に止まる。
# 本編の章（chapters/chNN-）を名指ししたときは、check_done.py を動かし、抜けが 0 件でなければ、ステージする前に止まる。残すなら、理由を決まった一覧（tools/expand_ok.txt など）に書く。
# 仕上げの点検は作業ツリーを見る。理由の一覧・QA表・index.html を直しても、名指しし忘れると、止まらずに章だけがコミットされる。
# QA表を名指ししたときは、コミット済みの行（「| 20」で始まる行）が消えたか変わっていれば、ステージする前に止まる。docs/qa_archive/ に同じ行があれば、切り離しとみなして通す。
# コミットのあとに、決まりの文書と道具（CLAUDE.md、LICENSE、.claude/、tools/、docs/ の手順とひな形）が入っていれば、報告で名前を挙げるものとして出す。
# 見ていないこと: ファイルの中身、比較の結果や図の画像を読んだか、足した決まりの中身。push はしない。
set -u -o pipefail
[ $# -ge 3 ] || { echo "使い方: commit.sh \"<要約>\" \"<Co-Authored-By の行>\" <ファイル...>"; exit 2; }
summary="${1#"[claude] "}"; trailer="$2"; shift 2
case "$trailer" in "Co-Authored-By: "*) ;; *) echo "2つめの引数が Co-Authored-By の行でない"; exit 2 ;; esac
cd "$(git rev-parse --show-toplevel)" || exit 1

stale=0
for file in "$@"; do
  file="${file#./}"
  [[ "$file" == chapters/*.html && -f "$file" ]] && git cat-file -e "HEAD:$file" 2>/dev/null || continue  # 新しい章と、消したページは比べる相手が無い
  key=$(basename "$file" .html); [[ "$key" =~ ^ch[0-9][0-9] ]] && key="${BASH_REMATCH[0]}"
  for kind in compare seams; do
    [ "work/$key-$kind.txt" -nt "$file" ] || { echo "$file: 最後の直しのあとに --$kind をしていない（work/$key-$kind.txt が無いか、章より古い）"; stale=1; }
  done
done
[ $stale = 0 ] || { echo "py -3.13 -I tools/check_chapter.py --compare / --seams <work/ の控え> <章> を行い、結果を読んでから、もう一度実行する"; exit 1; }

numbers=$(for file in "$@"; do file="${file#./}"; [[ "$file" =~ ^chapters/ch([0-9][0-9])- && -f "$file" ]] && echo "${BASH_REMATCH[1]}"; done | sort -u)
if [ -n "$numbers" ]; then
  # 1章に約1秒かかるので、4つずつ同時に動かす。抜けのある章だけを出す
  echo "$numbers" | xargs -P 4 -I{} bash -c 'out=$(py -3.13 -I tools/check_done.py "$1" 2>&1) || { printf "== 第%d章\n%s\n" "$((10#$1))" "$out"; exit 1; }' _ {} \
    || { echo "仕上げの抜けがあるので止めた。直すか、理由を一覧に書いてから、もう一度実行する"; exit 1; }
fi

for file in "$@"; do
  [ "${file#./}" = docs/qa_log.md ] || continue
  rows=$(git diff --no-ext-diff --no-color HEAD -- docs/qa_log.md) || { echo "QA表の差分を読めないので止めた"; exit 1; }
  gone=$(printf '%s\n' "$rows" | tr -d '\r' | grep '^-| 20' | cut -c2- | grep -vxFf <(cat docs/qa_archive/*.md 2>/dev/null | tr -d '\r' | grep '^| 20'))
  [ -z "$gone" ] || { echo "QA表のコミット済みの行が消えたか、変わっている。元の行に戻し、訂正は新しい行で足す（git show HEAD:docs/qa_log.md で元の行を見る）"; printf '%s\n' "$gone" | LC_ALL=C.UTF-8 cut -c1-120 | sed 's/^/  /'; exit 1; }
done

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
git commit -q -m "[claude] $summary" -m "$trailer" && git log --oneline -1 || exit 1
rules=$(printf '%s\n' "$staged" | grep -E '^(CLAUDE\.md|LICENSE|\.claude/|tools/|docs/)' | grep -vE '^docs/(qa_log\.md|qa_archive/|handoff\.md)')
[ -z "$rules" ] || { echo "== ユーザーへの報告で、名前と変えた中身を挙げるもの（決まりの文書と道具）"; printf '%s\n' "$rules" | sed 's/^/  /'; }
