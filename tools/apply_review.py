"""レビューの修正案を章に反映する。使い方: py -3.13 -I tools/apply_review.py <指摘.md> <章.html> [--write]

指摘のファイルの書式（docs/prompts/review-chapter.md）: 「### 番号.（重さ）L行番号 題」の下に、
「前:」で終わる行＋``` の囲み、「後:」で終わる行＋``` の囲みを、組で並べる。
「前」の文が、元の章でも置き換えの途中でも1か所に決まらない組が1つでもあれば、何も書き込まない。--write が無ければ確かめるだけ。
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")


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


def main():
    args = [a for a in sys.argv[1:] if a != "--write"]
    if len(args) != 2:
        sys.exit(__doc__)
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
    if errors:
        sys.exit("書き込んでいない")
    if "--write" in sys.argv:
        temp = args[1] + ".tmp"  # 途中で失敗しても元の章を残すため、書き終えてから置き換える
        with open(temp, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("\n", "\r\n") if crlf else text)
        os.replace(temp, args[1])
        print("書き込んだ")


if __name__ == "__main__":
    main()
