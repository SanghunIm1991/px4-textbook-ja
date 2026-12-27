"""PreToolUse フック: 書き込みと、tools/ の点検を1回にまとめたコマンドを差し戻す（docs/workflow.md の「承認済みの操作と範囲」）。

登録は .claude/settings.json。標準入力の JSON の command を文字として読むだけで、何も実行しない。
書き込みとみなすもの: tools/ のスクリプトの --write、build_request.py（--self-test を除く）、sed -i、tools/ の外の .py の実行（使い捨ての置換スクリプト）。
work/ の中の read_ で始まる .py は、読むだけのスクリプトとみなして通す。中身は見ないので、書き込むものにこの名前を付けない。
点検とみなすもの: tools/check_*、tools/render_figures.py。
見つけられないもの: grep などの検索とまとめた書き込み、リダイレクトや cp での書き込み、本文での事前の説明の抜け。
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
WRITE = re.compile(rf"{RUN}{TOOL}\w+\.py\b.*\s--write\b|{RUN}{TOOL}build_request\.py\b(?!\s+--self-test)|sed\s+(?:-\w+\s+)*(?:-\w*i|--in-place)|{PYTHON}(?!{TOOL}|{READ})[\"']?[^\s\"']+\.py\b")
CHECK = re.compile(rf"{RUN}{TOOL}(?:check_\w+\.(?:py|sh)|render_figures\.py)\b")
REASON = ("書き込みと点検が1回のコマンドにまとまっている。書き込みだけを先に、本文で目的・内容・危険度を説明してから実行し、"
          "点検は次のコマンドに分ける（docs/workflow.md の「承認済みの操作と範囲」）")


def bundled(command):
    """書き込みと点検の両方が、コマンドとして含まれていれば True。ヒアドキュメントの中身は見ない。"""
    command = re.sub(r"<<-?\s*([\"']?)(\w+)\1([^\n]*)\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", r"\3", command, flags=re.S)
    parts = [re.sub(r"^[\s({]*", "", p) for p in re.split(r"&&|\|\||[;|&\n]", command)]
    return any(WRITE.match(p) for p in parts) and any(CHECK.match(p) for p in parts)


def self_test():
    stop = [
        'cat > "C:/x/abbr14.py" <<\'EOF\'\nprint(1)\nEOF\npy -3.13 -I "C:/x/abbr14.py" && py -3.13 -I tools/check_chapter.py --abbr; git status',
        "py -3.13 -I tools/connect_chapter.py 14 --write | tail -3; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/check_links.py\nsed -i 's/a/b/' chapters/a.html",
        "py -3.13 -I tools/build_request.py write 15; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/apply_review.py a.md b.html --write 322b02 && bash tools/check_published.sh d107a60",
    ]
    stop += ["py -3.13 -I work/s/figs.py; py -3.13 -I tools/check_links.py", "py -3.13 -I read_x.py; py -3.13 -I tools/check_links.py"]
    go = [
        "py -3.13 -I work/s/read_figs.py | head -3; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/connect_chapter.py 14 --write | tail -3",
        "py -3.13 -I tools/connect_chapter.py 14; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/build_request.py --self-test; py -3.13 -I tools/check_links.py",
        "py -3.13 -I tools/check_chapter.py --self-test & py -3.13 -I tools/check_links.py",
        "cat > x.py <<'EOF'\npy -3.13 -I tools/check_links.py\nEOF\npy -3.13 -I x.py",
        "grep -n 'tools/check_links.py --write' docs/workflow.md; sed -n 1,5p a.txt",
        "",
    ]
    wrong = [c for c in stop if not bundled(c)] + [c for c in go if bundled(c)]
    if wrong:
        sys.exit(f"自己点検: 失敗 {wrong}")
    print(f"自己点検: 成功（止める {len(stop)}、通す {len(go)}）")


def main():
    if sys.argv[1:] == ["--self-test"]:
        sys.stdout.reconfigure(encoding="utf-8")
        self_test()
        return
    try:
        command = json.loads(sys.stdin.buffer.read().decode("utf-8"))["tool_input"]["command"]
        stop = bundled(command)
    except Exception:
        return
    if stop:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": REASON}}))


if __name__ == "__main__":
    main()
