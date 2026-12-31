"""点検の結果を、最後にコミットした版の結果と比べ、増えた指摘だけを出す。使い方: py -3.13 -I tools/new_notes.py <今の結果> <前の結果>

tools/check_all.sh が呼ぶ。結果は「== ページ名」の行で始まるかたまりの並び（check_chapter.py と static-checks.sh の形）。
行番号の違いは無視し、同じ文の指摘は個数で比べる。前からある指摘は件数だけを出す。出す行の無いページは、最後にページ名をまとめる（前からある指摘が残るページは、件数を付けて別の行にする。tools/check_all.sh は、この行を「問題なし」に入れない）。
隠さないもの: 前の結果に無いページの指摘（全部を出す）、切れたリンクと、無いパス・節（前からあっても出す）。
見ていないこと: 前からある指摘が正しいか。同じ文の指摘が、別の場所に移ったこと（1つ直して別の所に1つ足すと、増えた 0 件になる）。全文は <今の結果> のファイルで読む。
--self-test  作り物の結果で、増えた指摘を落とさないことを確かめる
"""
import collections
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ALWAYS = re.compile(r"リンク|が無い: |節が無い|まだ無い章|存在しない|動いていない|Traceback")
DEAD = "前の版の点検が動いていない"  # tools/check_all.sh が、前の結果に書く印
COUNT = re.compile(r"^\s*(?:-- 数えた)?指摘[: ]")
NONE = re.compile(r"\s*(?:-- 数えた)?指摘:? 0 件\s*")


def text_of(data):
    """static-checks.sh は長い行をバイトの数で切るので、行の終わりの壊れた文字を「�」にして読む。"""
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def blocks(text):
    """{ページ名: [行, ...]} を返す。最初の見出しより前の行は "" に入れる。"""
    found, name = {"": []}, ""
    for line in text.splitlines():
        if m := re.match(r"== (?:\S*/)?([\w.-]+\.html)", line):
            name = m[1]
        found.setdefault(name, []).append(line)
    return found


def key(line):
    """行番号を除いた、比べるための形を返す。"""
    return re.sub(r"^(\s*(?:[^\s\d:]+: )?)\d+行:?|(?<=\]) \d+:", r"\1", line).strip()


def fresh(new, old):
    """表示する行の一覧を返す。"""
    before, out = blocks(old), [f"  {DEAD}。増えた指摘を見分けられないので、直しのあるページも全部を出す"] if DEAD in old else []
    before, clean, remain = {} if DEAD in old else before, [], []
    for name, lines in blocks(new).items():
        if name and DEAD not in old and lines[1:] and all(NONE.fullmatch(l) or not l.strip() for l in lines[1:]):
            clean.append(name)
            continue
        if name not in before or not name:
            out += lines + ([f"  （{name} は比べる版が無いか、変わっていない。全部を出した）"] if name else [])
            continue
        left, known, added, start = collections.Counter(map(key, before[name][1:])), 0, 0, len(out)
        out.append(lines[0])
        for line in lines[1:]:
            if COUNT.match(line) or not line.strip():
                continue
            if left[key(line)] > 0:
                left[key(line)] -= 1
                known += 1
                if not ALWAYS.search(line):
                    continue
            else:
                added += 1
            out.append(line)
        if len(out) == start + 1:
            out.pop()
            remain.append(f"{name} {known} 件") if known else clean.append(name)
        else:
            out.append(f"  指摘: 増えた {added} 件、前からある {known} 件")
    return out + ([f"  増えた指摘なし。前からある指摘: {'、'.join(remain)}"] if remain else []) + ([f"  増えた指摘なし: {'、'.join(clean)}"] if clean else [])


def self_test():
    old = "== a.html: 本文 1 字\n  文体: 5行 甲\n  文体: 9行 乙\n  章の中のリンク切れ: #x\n  要確認: 節が無い 3-1節（「丙」）\n  指摘 4 件\n== chapters/b.html\n[位置（要確認）] 3: 丙\n-- 数えた指摘: 1 件"
    new = "== a.html: 本文 2 字\n  文体: 6行 甲\n  文体: 7行 甲\n  丁 8行\n  章の中のリンク切れ: #x\n  要確認: 節が無い 3-1節（「丙」）\n  指摘 5 件\n== chapters/b.html\n[位置（要確認）] 4: 丙\n[位置（要確認）] 5: 戊\n-- 数えた指摘: 2 件\n== c.html: 本文 1 字\n  文体: 1行 甲\n  指摘 1 件"
    got = fresh(new, old)
    want = ["== a.html: 本文 2 字", "  文体: 7行 甲", "  丁 8行", "  章の中のリンク切れ: #x", "  要確認: 節が無い 3-1節（「丙」）", "  指摘: 増えた 2 件、前からある 3 件", "== chapters/b.html",
            "[位置（要確認）] 5: 戊", "  指摘: 増えた 1 件、前からある 1 件", "== c.html: 本文 1 字", "  文体: 1行 甲", "  指摘 1 件", "  （c.html は比べる版が無いか、変わっていない。全部を出した）"]
    quiet = fresh("== a.html: 本文 1 字\n  文体: 6行 甲\n  指摘 1 件\n== b.html: 本文 1 字\n  指摘 0 件\n== d.html: 本文 1 字", old)
    if quiet != ["== d.html: 本文 1 字", "  （d.html は比べる版が無いか、変わっていない。全部を出した）", "  増えた指摘なし。前からある指摘: a.html 1 件", "  増えた指摘なし: b.html"]:
        sys.exit("自己点検: 失敗\n" + "\n".join(quiet))
    # tools/check_all.sh が「問題なし」とみなす行の型を読み、指摘の残る行が入らないことを確かめる
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_all.sh"), encoding="utf-8") as f:
        fine = re.compile(re.search(r"^clean='([^']+)'", f.read(), flags=re.M)[1])
    if [bool(fine.search(l)) for l in quiet[2:] + ["22 ページ、問題 0 件", "22 ページ、問題 10 件", "指摘 0 件", "指摘 10 件", "  要確認: 1行 甲"]] != [False, True, True, False, True, False, False]:
        sys.exit("自己点検: 失敗。check_all.sh の clean が、指摘の残る行を「問題なし」にするか、問題の無い行を落とす")
    broken = fresh(new, "Traceback (most recent call last):")  # 前の版の点検が壊れたら、何も隠さない
    dead = fresh(new, old + "\n" + DEAD)
    if DEAD not in dead[0] or [x for x in new.splitlines() if x not in dead] or DEAD in "".join(got) or text_of("甲乙".encode()[:-1] + b"\r\n") != "甲�\n" or got != want or [x for x in new.splitlines() if x not in broken]:
        sys.exit("自己点検: 失敗\n" + "\n".join(got))
    print("自己点検: 成功（増えた指摘を落とさず、前の結果が無いときは全部を出す）")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 3 and all(os.path.isfile(a) for a in sys.argv[1:]):
        print("\n".join(fresh(*(text_of(open(a, "rb").read()) for a in sys.argv[1:]))))
    else:
        sys.exit(__doc__)
