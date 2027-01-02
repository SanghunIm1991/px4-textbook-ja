"""文の置き換えと末尾への追記を、一覧のファイルからまとめて行う。使い方: py -3.13 -I tools/apply_edits.py <一覧.txt> [--write]

--write で書く。書く前の検査で1つでも問題があれば、どのファイルにも書かないので、試しは要らない。書いたら git diff で読む
（書き込みの途中で失敗したときは、一部だけ書けていることがある。git diff と控えで確かめる）。付けなければ、同じ検査だけをして何も書かない。
直せるのは、Git で追跡しているリポジトリの中のファイルだけ。書く前に、章（chapters/）の控えを work/before-<一覧の名前>/<ページ>.html に作る
（check_all.sh --before には、このフォルダを渡す。同じ控えがあれば止まるので、一覧の名前を変える）。
docs/qa_log.md は追記だけを受け付ける（書いた行は書き換えない決まりのため）。切り離した記録（docs/qa_archive/）は、追記も受け付けない。

一覧の書き方（UTF-8。区切りの記号は、その行に1つだけ書く。# で始まる行は、ブロックの外でだけ注釈になる）:

@@ chapters/ch05-hardware.html
<<<<
前の文（ファイルの中で、ちょうど1か所に当たること。上のブロックから順に置き換え、その結果に対して数える）
====
後の文（空なら消す）
>>>>
@@+ docs/qa_log.md
| 2026-01-01 | 工程 | 質問内容 | 回答内容 |
@@.

@@+ は末尾への追記で、@@. の行までを足す。改行は、相手のファイルの改行（CRLF か LF）に合わせる。
QA表に足した行に、これからの進め方を言う文（「次から」「今後」など）があれば、手順書に反映したかを確かめるために出す（止めない。言い方が違う文は拾えない）。
見ないもの: 直した文の正しさと、同じことを書いたほかの箇所。
自己点検: py -3.13 -I tools/apply_edits.py --self-test
"""
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = "docs/qa_log.md"
ARCHIVE = "docs/qa_archive/"
RULE = re.compile(r"[^。|「」]*(?:次から|次の[^。、|「」]{1,12}からは|今後|これから|以後)[^。|]*")
ROW = re.compile(r"\| \d{4}-\d\d-\d\d \|(?:[^|\\\n]|\\.)+\|(?:[^|\\\n]|\\.)+\|(?:[^|\\\n]|\\.)+\|")


def parse(text):
    """一覧を [(ファイル, 前の文, 後の文)] にする。追記は、前の文が None。書き方の誤りは ValueError。"""
    edits, path, block, mode = [], None, [], None
    for i, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        if mode == "append":
            if line == "@@.":
                edits.append((path, None, "".join(b + "\n" for b in block)))
                path, mode = None, None
            else:
                block.append(line)
        elif mode == "old":
            if line == "====":
                old, block, mode = "\n".join(block), [], "new"
            else:
                block.append(line)
        elif mode == "new":
            if line == ">>>>":
                edits.append((path, old, "\n".join(block)))
                mode = None
            elif line == "====":
                raise ValueError(f"{i}行: ==== が2つある")
            else:
                block.append(line)
        elif line.startswith("@@+ "):
            path, block, mode = line[4:].strip(), [], "append"
        elif line.startswith("@@ "):
            path = line[3:].strip()
        elif line == "<<<<" and path:
            block, mode = [], "old"
        elif line.strip() and not line.startswith("#"):
            raise ValueError(f"{i}行: ブロックの外の文「{line[:40]}」")
    if mode:
        raise ValueError(f"最後のブロックが閉じていない（{path}）")
    if not edits:
        raise ValueError("置き換えも追記も無い")
    return edits


def promises(edits):
    """QA表に足す行から、これからの進め方を言う文を抜き出す。"""
    return [m.group().strip() for path, old, add in edits if path == LOG and old is None for m in RULE.finditer(add)]


def plan(edits, texts):
    """texts（{ファイル: 中身}）に edits を当て、(新しい中身, 問題の一覧) を返す。"""
    new, problems = dict(texts), []
    for n, (path, old, add) in enumerate(edits, 1):
        if path not in new:
            problems.append(f"{n}: Git で追跡しているファイルではない: {path}")
            continue
        if path.startswith(ARCHIVE):
            problems.append(f"{n}: 切り離した QA表は変えない: {path}")
            continue
        nl = "\r\n" if "\r\n" in new[path] else "\n"
        if old is None:
            if not new[path].endswith("\n"):
                problems.append(f"{n}: {path} の最後の行に改行が無い")
            elif not add.strip():
                problems.append(f"{n}: 追記が空")
            elif add.replace("\n", nl) in new[path] or path == LOG and (set(add.splitlines()) - {""}) & set(new[path].splitlines()):
                problems.append(f"{n}: 同じ追記（QA表では、そのうちの1行でも）が {path} に既にある: {add[:60]}")
            elif path == LOG and (bad := [r for r in add.splitlines() if not ROW.fullmatch(r)]):
                problems.append(f"{n}: QA表の行の形（日付と、合わせて4つの欄）ではない: {bad[0][:60]}")
            else:
                new[path] += add.replace("\n", nl)
            continue
        count = new[path].count(old.replace("\n", nl)) if old else 0
        if path == LOG:
            problems.append(f"{n}: {LOG} は追記だけ（書いた行は書き換えない）")
        elif count != 1:
            problems.append(f"{n}: {path} で {count} か所に当たる: {old[:60]}")
        elif old == add:
            problems.append(f"{n}: 前と後が同じ: {old[:60]}")
        else:
            new[path] = new[path].replace(old.replace("\n", nl), add.replace("\n", nl))
    return new, problems


def self_test():
    edits = parse("# 注釈\n@@ a.html\n<<<<\n甲\n乙\n====\n丙\n>>>>\n<<<<\n丙\n====\n\n>>>>\n@@+ docs/qa_log.md\n| 2026-01-01 | a | b | c |\n@@.\n")
    ok, none = plan(edits, {"a.html": "x\r\n甲\r\n乙\r\ny\r\n", LOG: "| 表 |\n"})
    failed = []
    found = promises([(LOG, None, "| 2026-01-01 | 図 | 次の図を見せた。今後の予定 | 甲。次の動く図からは、表だけで承認を求めず、試作を見せる。乙 |\n"), ("a.html", "甲", "今後は")])
    if found != ["今後の予定", "次の動く図からは、表だけで承認を求めず、試作を見せる"]:
        failed.append(f"進め方の文 {found}")
    if none or ok != {"a.html": "x\r\n\r\ny\r\n", LOG: "| 表 |\n| 2026-01-01 | a | b | c |\n"}:
        failed.append(f"正しい一覧 {ok} {none}")
    texts = {"a.html": "甲甲\n", LOG: "| 2026-01-01 | a | b | c |\n", "b.md": "改行なし", ARCHIVE + "a.md": "| 2025-01-01 | a | b | c |\n"}
    for edit, word in [(("a.html", "甲", "乙"), "2 か所"), (("a.html", "丁", "乙"), "0 か所"), (("a.html", "", "乙"), "0 か所"), (("a.html", "甲甲", "甲甲"), "同じ"),
                       (("../c.md", "甲", "乙"), "追跡"), ((LOG, "| a |", "| z |"), "追記だけ"), ((LOG, None, "| 2026-01-01 | a | b |\n"), "4つの欄"),
                       ((LOG, None, "| 2026-01-01 | a \\| b | c |\n"), "4つの欄"), ((LOG, None, "| 2026-01-01 | a | b | c |\n"), "既にある"),
                       ((LOG, None, "| 2026-01-02 | d | e | f |\n| 2026-01-01 | a | b | c |\n"), "既にある"),
                       ((ARCHIVE + "a.md", "| a |", "| z |"), "切り離した"), ((ARCHIVE + "a.md", None, "| 2026-01-02 | d | e | f |\n"), "切り離した"),
                       (("b.md", None, "x\n"), "改行が無い"), (("a.html", None, "\n"), "空")]:
        got, problems = plan([edit], texts)
        if len(problems) != 1 or word not in problems[0] or got != texts:
            failed.append(f"止めるはずの直し {edit} {problems}")
    for broken in ("", "文だけ", "@@ a\n<<<<\n甲\n====\n乙", "@@ a\n<<<<\n甲\n====\n乙\n====\n丙\n>>>>", "<<<<\n甲\n====\n乙\n>>>>", "@@+ a\n文"):
        try:
            parse(broken)
            failed.append(f"壊れた一覧で止まらない {broken!r}")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as folder:
        for name in ("chapters", "docs", "work"):
            os.mkdir(os.path.join(folder, name))
        page, log = os.path.join(folder, "chapters", "a.html"), os.path.join(folder, LOG)
        for path, text in ((page, "甲\r\n"), (log, "表\n")):
            with open(path, "wb") as f:
                f.write(text.encode("utf-8"))
        good = "@@ chapters/a.html\n<<<<\n甲\n====\n乙\n>>>>\n"
        tracked = {"chapters/a.html", LOG}
        steps = [run(folder, tracked, good, "t", False), read(page)]
        steps += [run(folder, tracked, good + "@@+ docs/qa_log.md\n壊れた行\n@@.\n", "t", True), read(page)]
        steps += [run(folder, tracked, good, "t", True), read(page), read(os.path.join(folder, "work", "before-t", "a.html"))]
        steps += [run(folder, tracked, good.replace("甲", "乙").replace("\n乙\n>", "\n丙\n>"), "t", True), read(page)]
        if steps != [0, "甲\r\n", 1, "甲\r\n", 0, "乙\r\n", "甲\r\n", 1, "乙\r\n"]:
            failed.append(f"書き込み {steps}")
    if failed:
        sys.exit(f"自己点検: 失敗 {failed}")
    print("自己点検: 成功（問題のある一覧では、どのファイルにも書かない）")


def read(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def run(root, tracked, text, label, write):
    """一覧を当てる。書けた（--write なしなら、当たると分かった）ら 0、問題があれば 1。"""
    try:
        edits = parse(text)
    except ValueError as e:
        print(f"一覧の書き方の誤り: {e}")
        return 1
    texts = {p: read(os.path.join(root, p)) for p in {e[0] for e in edits} & tracked}
    new, problems = plan(edits, texts)
    changed = sorted(p for p in new if new[p] != texts[p])
    copies = {p: os.path.join(root, "work", f"before-{label}", os.path.basename(p)) for p in changed if p.startswith("chapters/")}
    problems += [f"控えが既にある（一覧の名前を変える）: {c}" for c in copies.values() if os.path.exists(c)]
    if problems:
        print("\n".join(problems) + "\n何も書いていない")
        return 1
    if write:
        for path, copy in copies.items():
            os.makedirs(os.path.dirname(copy), exist_ok=True)
            with open(copy, "xb") as f:
                f.write(texts[path].encode("utf-8"))
        for path in changed:
            with open(os.path.join(root, path), "wb") as f:
                f.write(new[path].encode("utf-8"))
    print(f"{'書いた' if write else '当たる（まだ書いていない）'}: 直し {len(edits)} 件、{'、'.join(changed)}")
    for copy in copies.values() if write else ():
        print(f"控え: work/before-{label}/{os.path.basename(copy)}")
    for sentence in promises(edits):
        print(f"手順書に反映したか（決まりでなければそのまま）: {sentence[:160]}")
    return 0


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        self_test()
        return
    names = [a for a in args if a != "--write"]
    if len(names) != 1 or names[0].startswith("-"):
        sys.exit(__doc__)
    listed = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    label = os.path.splitext(os.path.basename(names[0]))[0]
    sys.exit(run(ROOT, set(listed.split("\0")) - {""}, read(names[0]), label, "--write" in args))


if __name__ == "__main__":
    main()
