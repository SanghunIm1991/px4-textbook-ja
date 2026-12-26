"""レビューの修正案を章に反映する。使い方: py -3.13 -I tools/apply_review.py <指摘.md> <章.html> [--write <確認の番号>]

指摘のファイルの書式（docs/prompts/review-chapter.md）: 「### 番号.（重さ）L行番号 題」の下に、
「前:」で終わる行＋``` の囲み、「後:」で終わる行＋``` の囲みを、組で並べる。
「前」の文が、元の章でも置き換えの途中でも1か所に決まらない組が1つでもあれば、何も書き込まない。
指摘ごとに「- 同じ主張: L行番号・…」か「- 同じ主張: 無し」の行が要る（直しの残りを出さないため）。無ければ書き込まない。挙げた行に組が無ければ「要確認」に出す。
--write が無ければ、確かめて、高・中の指摘の根拠と、確認の番号を出すだけ。根拠を原文で確かめてから、その番号を付けて書き込む。
番号は、指摘のファイルか章が変わると変わる。根拠を読んだかどうかは、このスクリプトには分からない。
--self-test  番号が無い・古い・組が合わないときに書き込まないことと、正しく反映することを確かめる
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def parse(path):
    """(指摘の番号, 見出しの行番号の一覧) の辞書と、(番号, 前, 後) の一覧を返す。"""
    heads, blocks, num, label, buf = {}, [], None, None, None
    with open(path, encoding="utf-8") as f:
        for line in f.read().split("\n"):
            if line.strip().startswith("```"):
                if buf is None:
                    buf = []
                else:
                    if label:
                        blocks.append((num, label, "\n".join(buf)))
                    buf = label = None
            elif buf is not None:
                if re.match(r"### \d+\.", line):
                    sys.exit(f"囲みが閉じていない（「{line[:40]}」の前）")
                buf.append(line)
            elif m := re.match(r"### (\d+)\.", line):
                num = int(m.group(1))
                heads[num] = [int(x) for x in re.findall(r"(?<![A-Za-z])L(\d+)", line)]
            elif re.search(r"前(?:（[^）]*）)?[:：]\s*$", line):
                label = "前"
            elif re.search(r"後(?:（[^）]*）)?[:：]\s*$", line):
                label = "後"
    if buf is not None:
        sys.exit("最後の囲みが閉じていない")
    pairs = []
    if len(blocks) % 2:
        sys.exit("前・後の囲みの数が合わない")
    for (n1, l1, before), (n2, l2, after) in zip(blocks[::2], blocks[1::2]):
        if (l1, l2) != ("前", "後") or n1 != n2:
            sys.exit(f"指摘 {n1}: 前・後の組が崩れている")
        pairs.append((n1, before, after))
    if not pairs:
        sys.exit("前・後の組が1つも読み取れない（書式を確かめる）")
    return heads, pairs


def evidence(path):
    """高・中の指摘の見出しと根拠の行を返す。"""
    with open(path, encoding="utf-8") as f:
        blocks = re.split(r"^(?=### \d+\.)", f.read(), flags=re.M)[1:]
    rows = []
    for block in blocks:
        head = block.split("\n", 1)[0]
        if re.match(r"### \d+\.\s*（[高中]）", head):
            found = re.search(r"^- 根拠: *(.+)$", block, flags=re.M)
            rows.append(f"{head[4:]}\n    根拠: {found.group(1) if found else '書かれていない'}")
    return rows


def same_claims(path):
    """{指摘の番号: 「同じ主張」の行の中身} を返す。行が無いか、行番号も「無し」も書かれていなければ None。"""
    with open(path, encoding="utf-8") as f:
        blocks = re.split(r"^(?=### \d+\.)", f.read(), flags=re.M)[1:]
    result = {}
    for block in blocks:
        found = re.search(r"^- 同じ主張: *(.*(?<![A-Za-z])L\d.*|無し.*)$", re.sub(r"^```.*?^```", "", block, flags=re.M | re.S), flags=re.M)
        result[int(re.match(r"### (\d+)", block).group(1))] = found.group(1) if found else None
    return result


def confirm_code(*paths):
    digest = hashlib.sha256()
    for path in paths:
        with open(path, "rb") as f:
            digest.update(hashlib.sha256(f.read()).digest())
    return digest.hexdigest()[:6]


def self_test():
    review = "### 1.（高）L1 甲\n- 根拠: a.cpp:1\n- 同じ主張: L2・L3\n- 前:\n```\n<p>甲</p>\n```\n- 後:\n```\n<p>乙</p>\n```\n### 2.（低）L2 丙\n- 根拠: b\n- 同じ主張: 無し\n- 前:\n```\n丙\n```\n- 後:\n```\n```\n"
    with tempfile.TemporaryDirectory() as folder:
        paths = [os.path.join(folder, n) for n in ("review.md", "page.html")]

        def put(text, page="<p>甲</p>\r\n丙丁\r\n"):
            for path, body in zip(paths, (text, page)):
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(body)

        def run(*more):
            done = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), *paths, *more], capture_output=True, encoding="utf-8")
            with open(paths[1], encoding="utf-8", newline="") as f:
                return done.returncode, done.stdout + done.stderr, f.read()

        before = "<p>甲</p>\r\n丙丁\r\n"
        put(review)
        code, out, page = run()
        assert code == 0 and page == before and "根拠: a.cpp:1" in out and "根拠: b" not in out, out
        assert "同じ主張の行に、組が無い: [3]" in out and "指摘 2 の同じ主張" not in out, out
        number = re.search(r"確認の番号: (\w+)", out).group(1)
        for more in (["--write"], ["--write", "000000"], [number], ["--write", number, "x"]):
            code, out, page = run(*more)
            assert code != 0 and page == before, (more, out)
        put(review + "\n")  # 番号を出したあとに指摘のファイルが変わった
        code, out, page = run("--write", number)
        assert code != 0 and page == before, out
        put(review)
        code, out, page = run("--write", number)
        assert code == 0 and page == "<p>乙</p>\r\n丁\r\n", (out, page)
        for broken in (review.replace("- 同じ主張: 無し\n", ""), review.replace("同じ主張: 無し", "同じ主張: 確かめた")):
            put(broken)
            code, out, page = run()
            assert code != 0 and page == before and "指摘 2 に「同じ主張」" in out and "確認の番号" not in out, out
        put(review.replace("<p>甲</p>", "<p>無い</p>"))
        code, out, page = run()
        assert code != 0 and page == before and "確認の番号" not in out, out
    print("自己点検: 成功")


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        return self_test()
    if len(args) not in (2, 4) or args[2:3] not in ([], ["--write"]):
        sys.exit(__doc__)
    code = confirm_code(*args[:2])
    heads, pairs = parse(args[0])
    with open(args[1], encoding="utf-8", newline="") as f:
        raw = f.read()
    crlf = "\r\n" in raw
    original = text = raw.replace("\r\n", "\n")
    touched, errors = {}, 0
    for num, before, after in pairs:
        if original.count(before) != 1 or text.count(before) != 1:
            print(f"指摘 {num}: 前の文が、元の章に {original.count(before)} か所、途中で {text.count(before)} か所: {before[:60]}")
            errors += 1
            continue
        first = original.count("\n", 0, original.find(before)) + 1
        touched.setdefault(num, set()).update(range(first, first + before.count("\n") + 1))
        text = text.replace(before, after)
    print(f"指摘 {len(heads)}（レビュー役の報告の件数と照らす）、組 {len(pairs)}、一致 {len(pairs) - errors}、不一致 {errors}")
    for num, lines in heads.items():
        rest = [n for n in lines if n not in touched.get(num, set())]
        if num not in touched:
            print(f"要確認: 指摘 {num} は、反映する組が無い")
        elif rest:
            print(f"要確認: 指摘 {num} の見出しの行のうち、組が無い: {rest}")
    fixed = set().union(*touched.values())
    for num, claim in same_claims(args[0]).items():
        if claim is None:
            print(f"指摘 {num} に「同じ主張」の行が無い（同じことを書いた行を章の全体で探し、行番号か「無し」を指摘のファイルに書き足す）")
            errors += 1
        elif rest := [n for n in map(int, re.findall(r"(?<![A-Za-z])L(\d+)", claim)) if n not in fixed]:
            print(f"要確認: 指摘 {num} の同じ主張の行に、組が無い: {rest}")
    if errors:
        sys.exit("書き込んでいない")
    if len(args) == 2:
        print("\n".join(["次の根拠を原文で確かめてから書き込む（高・中）:"] + evidence(args[0]) + [f"確認の番号: {code}"]))
    elif args[3] != code:
        sys.exit("書き込んでいない: 確認の番号が違う（--write を付けずに実行し、根拠を確かめてから、出た番号を付ける）")
    else:
        temp = args[1] + ".tmp"  # 途中で失敗しても元の章を残すため、書き終えてから置き換える
        with open(temp, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("\n", "\r\n") if crlf else text)
        os.replace(temp, args[1])
        print("書き込んだ")


if __name__ == "__main__":
    main()
