"""QA表の古い行を docs/qa_archive/ へ移す。使い方: py -3.13 -I tools/split_log.py <移す最後の日 YYYY-MM-DD> [--write]

付けなければ何も書かず、移す行の数、残りの文字数と、移す行のうち未解決かもしれない行（WORDS の語を含む行）を、語の前後を付けて出す。
出た行は、1行ずつ「解決済み」か「残す」かを決める（docs/workflow.md の「QA表の切り離し」）。
--write で書く。移すのは、先頭からその日までの全行。書いたあとに2つのファイルを読み直し、最後のコミットの全行と、順番も含めて一致するかを確かめる。
止まるとき: QA表にコミットしていない変更がある、移す先が既にある、日付が順に並んでいない、行の形が違う。止まったときは何も書かない。
見ないもの: WORDS の語を使わずに書いた未解決の項目。持ち越しの行と、古い行を指している文書は直さない（手で行う）。
自己点検: py -3.13 -I tools/split_log.py --self-test
"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = "docs/qa_log.md"
ARCHIVE = "docs/qa_archive"
WORDS = re.compile(r"未確認|未実施|未反映|未解決|保留|後で|後日|次回|まだ|待つ|待ち|持ち越し|残件|確かめていない|確かめられな")
DATE = re.compile(r"\| (\d{4}-\d\d-\d\d) \|")
HEAD_NOTE = re.compile(r"\d{4}-\d\d-\d\d( までの行は)")
TABLE = "|---|---|---|---|\n"


def split(text, last):
    """(QA表の残り, 切り離すファイル, 移す行, 残す行) を返す。形が合わなければ ValueError。"""
    lines = text.splitlines(keepends=True)
    if TABLE not in lines:
        raise ValueError("表の見出しが見つからない")
    top = lines.index(TABLE) + 1
    head, rows = "".join(lines[:top]), lines[top:]
    dates = [DATE.match(r) for r in rows]
    if not all(dates) or not text.endswith("\n"):
        raise ValueError("日付で始まる表の行でない行があるか、末尾に改行が無い")
    dates = [d[1] for d in dates]
    n = sum(d <= last for d in dates)
    if any(d > last for d in dates[:n]):
        raise ValueError("日付が順に並んでいないので、先頭から続けて移せない")
    if n == 0 or n == len(rows):
        raise ValueError(f"移す行が {n} 行（全 {len(rows)} 行）。日付を見直す")
    if not HEAD_NOTE.search(head):
        raise ValueError("冒頭に「<日付> までの行は」の文が無い")
    rest = HEAD_NOTE.sub(dates[n - 1] + r"\1", head, count=1) + "".join(rows[n:])
    old = (f"# QA表（{dates[0]}〜{dates[n - 1]}）\n\n"
           "`docs/qa_log.md` から、行を変えずに移した記録。追記しない。読む場面は `CLAUDE.md` の「進め方」。\n\n"
           + "".join(lines[top - 2:top]) + "".join(rows[:n]))
    return rest, old, rows[:n], rows[n:]


def rows_of(text):
    lines = text.splitlines(keepends=True)
    return lines[lines.index(TABLE) + 1:]


def suspects(rows):
    """未解決かもしれない行を [(移す行の中の番号, 日付と工程, [語の前後])] で返す。"""
    found = []
    for i, row in enumerate(rows, 1):
        near = [row[max(0, m.start() - 40):m.end() + 40].strip() for m in WORDS.finditer(row)]
        if near:
            found.append((i, " ".join(row.split("|")[1:3]).strip()[:80], near))
    return found


def self_test():
    head = "# QA表\n\n判断。2026-01-01 までの行は `docs/qa_archive/` にある。\n\n| 日付 | 工程 | 質問内容 | 回答内容 |\n" + TABLE
    rows = ["| 2026-01-02 | a | b | c |\n", "| 2026-01-03 | d | 動きは未確認 | f |\n", "| 2026-01-04 | g | h | i |\n"]
    text = head + "".join(rows)
    rest, old, moved, kept = split(text, "2026-01-03")
    ok = [moved == rows[:2], kept == rows[2:], rows_of(old) + rows_of(rest) == rows,
          "2026-01-03 までの行は" in rest, old.startswith("# QA表（2026-01-02〜2026-01-03）\n"),
          [s[0] for s in suspects(moved)] == [2], split(text, "2026-01-02")[2] == rows[:1]]
    bad = [(text, "2026-01-01"), (text, "2026-01-04"), (head + rows[1] + rows[0] + rows[2], "2026-01-02"),
           (text + "メモ\n", "2026-01-03"), (text.replace(TABLE, ""), "2026-01-03"), (text.replace(" までの行は", ""), "2026-01-03"), (text[:-1], "2026-01-03")]
    for case in bad:
        try:
            split(*case)
            ok.append(False)
        except ValueError:
            ok.append(True)
    if not all(ok):
        sys.exit(f"自己点検: 失敗 {ok}")
    print(f"自己点検: 成功（{len(ok)} 件）")


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        return self_test()
    write = "--write" in args
    args = [a for a in args if a != "--write"]
    if len(args) != 1 or not re.fullmatch(r"\d{4}-\d\d-\d\d", args[0]):
        sys.exit("使い方: py -3.13 -I tools/split_log.py <移す最後の日 YYYY-MM-DD> [--write]")
    os.chdir(ROOT)
    head = subprocess.run(["git", "show", "HEAD:" + LOG], capture_output=True, check=True).stdout.decode("utf-8")
    with open(LOG, encoding="utf-8", newline="") as f:
        if f.read() != head:
            sys.exit("QA表にコミットしていない変更があるので止めた")
    try:
        rest, old, moved, kept = split(head, args[0])
    except ValueError as e:
        sys.exit(f"止めた: {e}")
    first, last = DATE.match(moved[0])[1], DATE.match(moved[-1])[1]
    path = f"{ARCHIVE}/{first}_{last}.md"
    if os.path.exists(path):
        sys.exit(f"移す先が既にある: {path}")
    print(f"移す: {len(moved)} 行 → {path}。残す: {len(kept)} 行、{len(rest):,} 文字")
    if not write:
        found = suspects(moved)
        print(f"未解決かもしれない行: {len(found)} 行。1行ずつ「解決済み」か「残す」かを決める")
        for i, name, near in found:
            print(f"[{i}] {name}")
            for s in near:
                print(f"    …{s}…")
        print("まだ書いていない（書くときは --write）")
        return
    for name, text in ((path, old), (LOG, rest)):
        with open(name, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    got = []
    for name in (path, LOG):
        with open(name, encoding="utf-8", newline="") as f:
            got += rows_of(f.read())
    if got != rows_of(head):
        sys.exit("書いたあとの照合が一致しない。git diff で確かめる")
    print(f"書いた。最後のコミットの全 {len(got)} 行と一致")


if __name__ == "__main__":
    main()
