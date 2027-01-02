"""PreToolUse フック: 次の4つのコマンドを差し戻す。
1. 書き込みと、tools/ の点検を1回にまとめたもの（docs/workflow.md の「承認済みの操作と範囲」）。
2. LC_ALL=C.UTF-8 の付かない wc -m（Git Bash では文字数でなくバイト数を返し、日本語の文書の大きさを2倍以上に誤るため）。
3. リダイレクト（> と >>）で docs/ か chapters/ に直接書くもの（書く前の検査と控えのある tools/apply_edits.py を通すため）。
4. 共有の render-figures.py（~/.claude の pages-html-page スキル）での描画（この教科書の描画は tools/render_figures.py の図だけに限るため。docs/workflow.md の「ブラウザの起動について」）。
   パスを変数に入れるだけの行も止める。読む・検索するコマンドと、ブラウザを起動しない --self-test は通す。
   ただし、引用符の中でも、| ; & か改行のすぐ後ろに描画のコマンドを書くと、検索の語やコミットのメッセージでも止まる（言い回しを変えて打ち直す）。

登録は .claude/settings.json。標準入力の JSON の command を文字として読むだけで、何も実行しない。
書き込みとみなすもの: tools/ のスクリプトの --write、build_request.py と make_sample.py（--self-test を除く）、sed -i、tools/ の外の .py の実行（使い捨ての置換スクリプト）。
work/ の中の read_ で始まる .py は、読むだけのスクリプトとみなして通す。中身は見ないので、書き込むものにこの名前を付けない。
点検とみなすもの: tools/check_*、tools/render_figures.py。
見つけられないもの: grep などの検索とまとめた書き込み、cp・tee・使い捨てのスクリプト・PowerShell のコマンドレットでの書き込み、cd したあとの相対パスへのリダイレクト、変数で始まるパス（"$CLAUDE_PROJECT_DIR/docs/…"）へのリダイレクト、
引用符の中の > が前にあって対応がずれるもの（grep "<b>"|sort > "docs/…"）、本文での事前の説明の抜け。awk の length、wc -c のバイト数の読み違い、
find -exec や bash -c の中の wc -m と描画、ほかの道具での描画。
自分の誤り（壊れた入力など）では止めずに通す。書き方をそろえる補助で、安全の歯止めではない。
自己点検: py -3.13 -I tools/guard_write.py --self-test
"""
import json
import re
import sys

PYTHON = r"(?:py(?:\s+-3[.\d]*)?|\S*python[\d.]*(?:\.exe)?)(?:\s+-[A-Za-z]+)*\s+"
RUN = rf"(?:{PYTHON}|bash\s+|sh\s+)?"
TOOL = r"[\"']?(?:\./|\S*[/\\])?tools[/\\]"
READ = r"[\"']?(?:\./|\S*[/\\])?work[/\\](?:\S*[/\\])?read_\w+\.py\b"
WRITE = re.compile(rf"{RUN}{TOOL}\w+\.py\b.*\s--write\b|{RUN}{TOOL}(?:build_request|make_sample)\.py\b(?!\s+--self-test)|sed\s+(?:-\w+\s+)*(?:-\w*i|--in-place)|{PYTHON}(?!{TOOL}|{READ})[\"']?[^\s\"']+\.py\b")
CHECK = re.compile(rf"{RUN}{TOOL}(?:check_\w+\.(?:py|sh)|render_figures\.py)\b")
REASON = ("書き込みと点検が1回のコマンドにまとまっている。書き込みだけを先に、本文で目的・内容・危険度を説明してから実行し、"
          "点検は次のコマンドに分ける（docs/workflow.md の「承認済みの操作と範囲」）")
UTF8 = r"LC_ALL=[\"']?[\w.-]*utf-?8\b"
COUNT = re.compile(r"(?:\w+=\S*\s+)*(?:xargs\s+(?:.*\s)?)?wc\s+(?:-\S+\s+)*(?:-[a-zA-Z]*m|--chars)")
COUNT_REASON = ("この環境の wc -m は、文字数でなくバイト数を返す。LC_ALL=C.UTF-8 wc -m <ファイル> と書くか、"
                "py -3.13 -I -c 'import sys; print(len(open(sys.argv[1], encoding=\"utf-8\").read()))' <ファイル> で数える")


DIRECT = re.compile(r">>?\|?\s*(?:\.[/\\]|\S*PX4Text[/\\])?(?:docs|chapters)[/\\]")
DIRECT_REASON = ("docs/ か chapters/ に、リダイレクトで直接書いている。文の直しと追記は、一覧を work/<名前>.txt に書き、"
                 "py -3.13 -I tools/apply_edits.py <一覧> --write で書く（書く前に検査する）。新しいファイルは Write ツールで作る")


# 描画の判定だけに使う式（上の PYTHON は、書き込みの判定と共通なので変えない）。-X utf8 のような値を取るオプション、do・then・timeout の後ろ、途中で引用符が閉じるパスも見る
SHARED = r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'])*(?:\"[^\"\n]*render-figures\.py\"|'[^'\n]*render-figures\.py'|render-figures\.py)"
LEAD = r"(?:(?:do|then|else|time|timeout\s+\S+|\w+=\S*)\s+)*"
RUNNER = r"(?:\"[^\"\n]*[/\\]py(?:thon[\d.]*)?(?:\.exe)?\"|'[^'\n]*[/\\]py(?:thon[\d.]*)?(?:\.exe)?'|(?:[^\s\"']*[/\\])?py(?:thon[\d.]*)?(?:\.exe)?)"
DRAW = re.compile(rf"{LEAD}&?\s*{RUNNER}(?:\s+-(?:[XW]\s+\S+|[^\sc]\S*))*\s+{SHARED}(?!\s+--self-test)|{LEAD}(?:export\s+)?\$?\w+\s*=\s*{SHARED}")
DRAW_REASON = ("共有の render-figures.py は、この教科書では使わない。描画は tools/render_figures.py の図だけに限り、ページと表の見た目は、"
               "公開したあとにユーザーに見てもらう（docs/workflow.md の「ブラウザの起動について」。ユーザーの決定）")


def without_heredoc(command):
    return re.sub(r"<<-?\s*([\"']?)(\w+)\1([^\n]*)\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", r"\3", command, flags=re.S)


def bundled(command):
    """書き込みと点検の両方が、コマンドとして含まれていれば True。ヒアドキュメントの中身は見ない。"""
    parts = [re.sub(r"^[\s({]*", "", p) for p in re.split(r"&&|\|\||[;|&\n]", without_heredoc(command))]
    return any(WRITE.match(p) for p in parts) and any(CHECK.match(p) for p in parts)


def counts_bytes(command):
    """文字数のつもりでバイト数を数える wc -m があれば True。引用符の中の文字（検索の語、メッセージ）は見ない。"""
    command = without_heredoc(command)
    if re.search(rf"\bexport\s+{UTF8}", command, re.I):
        return False
    command = re.sub(r"'[^']*'|\"(?:(?!\$\()[^\"])*\"", "Q", command)
    parts = [re.sub(r"^[\s({\"]*", "", p) for p in re.split(r"&&|\|\||\$\(|[;|&\n]", command)]
    return any(COUNT.match(p) and not re.search(UTF8, p, re.I) for p in parts)


def writes_directly(command):
    """docs/ か chapters/ へのリダイレクトがあれば True。引用符の中の文字は、リダイレクトの先のパスだけを見る。"""
    command = re.sub(r"(>>?\|?\s*)([\"'])(?=[^\s\"'])([^\"'\n]*)\2", r"\1\3", without_heredoc(command))
    return bool(DIRECT.search(re.sub(r"'[^']*'|\"(?:(?!\$\()[^\"])*\"", "Q", command)))


def draws_page(command):
    """共有の render-figures.py を動かすか、そのパスを変数に入れていれば True。"""
    parts = [re.sub(r"^[\s({]*", "", p) for p in re.split(r"&&|\|\||[;|&\n]", without_heredoc(command))]
    return any(DRAW.match(p) for p in parts)


def self_test():
    stop = [
        'cat > "C:/x/abbr14.py" <<\'EOF\'\nprint(1)\nEOF\npy -3.13 -I "C:/x/abbr14.py" && py -3.13 -I tools/check_chapter.py --abbr; git status',
        "py -3.13 -I tools/connect_chapter.py 14 --write | tail -3; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/check_links.py\nsed -i 's/a/b/' chapters/a.html",
        "py -3.13 -I tools/build_request.py write 15; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/make_sample.py x .callout && py -3.13 -I tools/render_figures.py work/sample-x.html out",
        "py -3.13 -I tools/apply_review.py a.md b.html --write 322b02 && bash tools/check_published.sh d107a60",
    ]
    stop += ["py -3.13 -I work/s/figs.py; py -3.13 -I tools/check_links.py", "py -3.13 -I read_x.py; py -3.13 -I tools/check_links.py"]
    go = [
        "py -3.13 -I work/s/read_figs.py | head -3; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/connect_chapter.py 14 --write | tail -3",
        "py -3.13 -I tools/connect_chapter.py 14; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/build_request.py --self-test; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/make_sample.py --self-test; py -3.13 -I tools/check_colors.py",
        "py -3.13 -I tools/check_chapter.py --self-test & py -3.13 -I tools/check_links.py",
        "cat > x.py <<'EOF'\npy -3.13 -I tools/check_links.py\nEOF\npy -3.13 -I x.py",
        "grep -n 'tools/check_links.py --write' docs/workflow.md; sed -n 1,5p a.txt",
        "",
    ]
    wrong = [c for c in stop if not bundled(c)] + [c for c in go if bundled(c)]
    stop_count = [
        "wc -m docs/qa_log.md",
        "ls; wc -m /c/x/CLAUDE.md; grep -n a b.md",
        "cat a.md | wc -m",
        "wc -lm a.md",
        "wc -l -m a.md",
        "wc --chars a.md",
        "git ls-files | xargs wc -m",
        'n=$(wc -m < a.md); echo "$n"',
        'echo "大きさ $(wc -m < a.md)"',
        "LANG=C wc -m a.md",
        "LC_ALL=C.UTF-8 wc -m a.md; wc -m b.md",
    ]
    go_count = [
        "LC_ALL=C.UTF-8 wc -m docs/qa_log.md",
        "cat a.md | LC_ALL=en_US.utf8 wc -m",
        "export LC_ALL=C.UTF-8; wc -m a.md",
        "wc -l a.md",
        "wc -c a.md-m",
        "wc -l my-m.md",
        "grep -nE 'wc -m|文字数' docs/workflow.md",
        'grep -n "a|wc -m" docs/workflow.md',
        "bash tools/commit.sh 'フック: wc -m を差し戻す; wc -m' x",
        "cat > a.txt <<'EOF'\nwc -m a.md\nEOF\nls",
        "",
    ]
    wrong += [c for c in stop_count if not counts_bytes(c)] + [c for c in go_count if counts_bytes(c)]
    stop_direct = [
        "cat >> docs/qa_log.md <<'EOF'\n| 行 |\nEOF\ngit diff --stat",
        "cat <<'EOF' >> docs/qa_log.md\n| 行 |\nEOF",
        "echo a >docs/a.md",
        'echo a >> "docs/a b.md"',
        "git show HEAD:chapters/a.html > ./chapters/a.html",
        "echo a > D:/PX4Text/docs/a.md",
        "echo a >> 'D:\\PX4Text\\docs\\a.md'",
        "echo a > .\\docs\\a.md",
    ]
    go_direct = [
        "cat > work/a.txt <<'EOF'\n@@ docs/a.md\n<<<<\n甲\n====\n乙\n>>>>\necho a > docs/a.md\nEOF\nls",
        "git show HEAD:docs/a.md > work/a.md",
        "grep -n 'echo > docs/a.md' docs/workflow.md",
        'grep -c "<b>" "docs/a.md"',
        'grep "a>" docs/a.md 2>/dev/null | head',
        "cat docs/a.md > work/docs/a.md",
        "git diff --stat docs/ 2>&1",
        "",
    ]
    wrong += [c for c in stop_direct if not writes_directly(c)] + [c for c in go_direct if writes_directly(c)]
    stop_draw = [
        'O="C:/x"; R=~/.claude/skills/pages-html-page/references/render-figures.py; mkdir -p "$O/a"; (py -3.13 -I $R chapters/a.html "$O/a" --width 1200 --page; echo "code $?") & wait',
        "py -3.13 -I ~/.claude/skills/pages-html-page/references/render-figures.py chapters/a.html C:/x --page",
        'py -3.13 -I "$D/references/render-figures.py" chapters/a.html C:/x',
        "ls; PYTHONUTF8=1 py -3.13 -I 'C:/a b/render-figures.py' chapters/a.html C:/x",
        "$R = \"$HOME\\.claude\\skills\\pages-html-page\\references\\render-figures.py\"; py -3.13 -I $R chapters/a.html C:/x",
        "py -3.13 -X utf8 -I ~/a/render-figures.py chapters/a.html C:/x",
        "for f in a b; do py -3.13 -I ~/a/render-figures.py $f C:/x; done",
        "timeout 60 py -3.13 -I ~/a/render-figures.py chapters/a.html C:/x",
        'py -3.13 -I "$HOME"/a/render-figures.py chapters/a.html C:/x',
        '& "C:\\a b\\python.exe" -I ~/a/render-figures.py chapters/a.html C:/x',
    ]
    go_draw = [
        "py -3.13 -I tools/render_figures.py 3 C:/x --fig 3.1",
        "py -3.13 -I ~/.claude/skills/pages-html-page/references/render-figures.py --self-test",
        "cat ~/.claude/skills/pages-html-page/references/render-figures.py | head",
        "grep -n 'render-figures.py --page' docs/workflow.md",
        "py -3.13 -X utf8 -I ~/a/render-figures.py --self-test",
        "for f in a b; do py -3.13 -I tools/render_figures.py $f C:/x; done",
        "py -3.13 -I work/read_a.py ~/a/render-figures.py",
        "bash tools/commit.sh 'フック: render-figures.py を差し戻す' x",
        "cat > work/a.txt <<'EOF'\npy -3.13 -I render-figures.py a b\nEOF\nls",
        "",
    ]
    wrong += [c for c in stop_draw if not draws_page(c)] + [c for c in go_draw if draws_page(c)]
    if wrong:
        sys.exit(f"自己点検: 失敗 {wrong}")
    print(f"自己点検: 成功（止める {len(stop) + len(stop_count) + len(stop_direct) + len(stop_draw)}、通す {len(go) + len(go_count) + len(go_direct) + len(go_draw)}）")


def main():
    if sys.argv[1:] == ["--self-test"]:
        sys.stdout.reconfigure(encoding="utf-8")
        self_test()
        return
    try:
        command = json.loads(sys.stdin.buffer.read().decode("utf-8"))["tool_input"]["command"]
        reasons = [reason for found, reason in ((bundled(command), REASON), (counts_bytes(command), COUNT_REASON), (writes_directly(command), DIRECT_REASON), (draws_page(command), DRAW_REASON)) if found]
    except Exception:
        return
    if reasons:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": " / ".join(reasons)}}))


if __name__ == "__main__":
    main()
