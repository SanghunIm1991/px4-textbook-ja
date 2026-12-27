"""用語の公式ページへのリンクを、対応表 tools/term_links.txt から本文に付ける。使い方: py -3.13 -I tools/term_links.py --per each|section [--write] <chapters/ のページ> [...]

--per each     本文に出るたびに付ける
--per section  節（h2 の区切り。冒頭の段落も1つと数える）ごとに、最初の1回だけ付ける
既定は見るだけで、対応表どおりでないページがあれば終了コード 1。--write を付けると書き込む。
自分が付けたリンクには class="term-link" があり、毎回すべて外してから付け直す。URL の変更と細かさの変更も、同じ手順で反映される。
付けない場所: 見出し、コード、図、図表の題、表の見出し、ほかのリンクの中、ページの頭・目次・末尾、用語集、出典。
--self-test  付ける・付けない・付け直すを確かめる（ページは読まない）
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {"head", "header", "nav", "footer", "h1", "h2", "h3", "h4", "code", "pre", "svg", "figcaption", "caption", "th", "a", "script", "style"}
SKIP_SECTIONS = {"glossary", "terms", "sources"}
VOID = {"meta", "link", "br", "img", "hr", "input"}
OWN = re.compile(r'<a class="term-link" href="[^"]*">(.*?)</a>', re.S)


def read_table(text):
    table = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        term, tab, url = line.partition("\t")
        if not tab or not (url == "-" or re.fullmatch(r'https://[^\s"<>]+', url)) or term in table:
            raise ValueError(f"対応表の {number} 行が読めない: {line}")
        table[term] = url
    return table


def link(source, table, per):
    """リンクを付け直した HTML と、付けた語の一覧を返す。"""
    source = OWN.sub(r"\1", source)
    words = "|".join(re.escape(t) for t in sorted(table, key=len, reverse=True))
    find = re.compile(rf"(?<![A-Za-z0-9_-])(?:{words})(?![A-Za-z0-9_-])")
    out, stack, seen, added = [], [], set(), []

    def put(m):
        term = m.group()
        if table[term] == "-" or (per == "section" and term in seen):
            return term
        seen.add(term)
        added.append(term)
        return f'<a class="term-link" href="{table[term]}">{term}</a>'

    for part in re.split(r"(<!--.*?-->|<[^>]+>)", source, flags=re.S):
        tag = re.match(r"<(/?)([A-Za-z][A-Za-z0-9]*)", part)
        if tag:
            name = tag[2].lower()
            if tag[1]:
                if stack and stack[-1][0] == name:
                    stack.pop()
            elif name not in VOID and not part.endswith("/>"):
                area = re.search(r'aria-labelledby="([^"]+)"', part)
                stack.append((name, name in SKIP or (name == "section" and bool(area) and area[1] in SKIP_SECTIONS)))
                if name == "section":
                    seen.clear()
        elif not part.startswith("<!") and not any(skip for _, skip in stack):
            part = find.sub(put, part)
        out.append(part)
    return "".join(out), added


def self_test():
    table = read_table("# 注\n甲\thttps://a.example/\nROS 2\thttps://r.example/\nMAV\thttps://m.example/\nMAV Tool\t-\n")
    a, r = '<a class="term-link" href="https://a.example/">甲</a>', '<a class="term-link" href="https://r.example/">ROS 2</a>'
    page = ('<header><p>甲</p></header><p>甲と甲</p><section aria-labelledby="s1"><h2>甲</h2><p>甲<br>、甲 <code>甲</code> <a href="#x">甲</a> xROS 2 ROS 2 MAV_1 MAV Tool</p>'
            '<table><caption>甲</caption><tr><th>甲</th></tr></table><svg><text>甲</text><path d="M0"/></svg></section><section aria-labelledby="sources"><p>甲</p></section>')
    each, n = link(page, table, "each")
    once, m = link(page, table, "section")
    bad = 0
    for text in ("甲", "甲\thttp://a", "甲\t-\n甲\t-"):
        try:
            read_table(text)
        except ValueError:
            bad += 1
    ok = {"出るたび": n == ["甲"] * 4 + ["ROS 2"], "節ごとに1回": m == ["甲", "甲", "ROS 2"], "付ける場所": each.count(a) == 4 and each.count(r) == 1 and "xROS 2 " + r + " MAV_1 MAV Tool" in each,
          "二度目は同じ": link(each, table, "each")[0] == each, "細かさを変えられる": link(each, table, "section")[0] == once, "外すと元に戻る": OWN.sub(r"\1", each) == page,
          "URL の変更": "https://b.example/" in link(each, {**table, "甲": "https://b.example/"}, "each")[0] and a not in link(each, {**table, "甲": "https://b.example/"}, "each")[0], "壊れた表で止まる": bad == 3}
    wrong = [k for k, v in ok.items() if not v]
    print(f"自己点検: {'失敗 ' + str(wrong) if wrong else f'成功（{len(ok)} 項目）'}")
    return bool(wrong)


def main(args):
    if args == ["--self-test"]:
        return self_test()
    write = "--write" in args
    args = [a for a in args if a != "--write"]
    if len(args) < 3 or args[0] != "--per" or args[1] not in ("each", "section"):
        print(__doc__)
        return 2
    folder = os.path.join(ROOT, "chapters")
    if wrong := [p for p in args[2:] if os.path.dirname(os.path.abspath(p)) != folder or not p.endswith(".html") or not os.path.isfile(p)]:
        print(f"chapters/ のページではない: {wrong}")
        return 2
    with open(os.path.join(ROOT, "tools", "term_links.txt"), encoding="utf-8") as f:
        table = read_table(f.read())
    differ = 0
    for path in args[2:]:
        with open(path, encoding="utf-8", newline="") as f:
            old = f.read()
        new, added = link(old, table, args[1])
        counts = "、".join(f"{t} {added.count(t)}" for t in table if t in added)
        state = "対応表どおり" if new == old else "書いた" if write else "対応表どおりでない"
        differ += new != old and not write
        print(f"{os.path.basename(path)}: リンク {len(added)} 件（{counts or 'なし'}）、{state}")
        if new != old and write:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
    print(f"問題 {differ} 件")
    return int(differ > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
