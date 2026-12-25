"""全ページの中のリンクと、タグの対応を点検する（読み取りだけ）。使い方: py -3.13 -I tools/check_links.py

見るもの: 相対リンクの先のファイルと # の先の印、重なった id、開いたタグと閉じたタグの対応。外部の URL は開かない。
--self-test  わざと入れた誤りを見つけることを確かめる
"""
import glob
import html.parser
import os
import re
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOID = {"meta", "link", "br", "img", "hr", "input"}


class Tags(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.open, self.bad = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.open and self.open[-1] == tag:
            self.open.pop()
        else:
            self.bad.append(f"タグの対応 </{tag}>（{self.getpos()[0]}行）")


def check(root):
    files = sorted(glob.glob(os.path.join(root, "chapters", "*.html"))) + [os.path.join(root, "index.html")]
    pages, notes = {}, []
    for path in files:
        with open(path, encoding="utf-8") as f:
            pages[os.path.normpath(path)] = f.read()
    ids = {p: re.findall(r'\sid="([^"]+)"', t) for p, t in pages.items()}
    for path, text in pages.items():
        name = os.path.relpath(path, root)
        notes += [f"{name}: id の重複 {i}" for i in sorted({i for i in ids[path] if ids[path].count(i) > 1})]
        for link in re.findall(r'href="([^"]+)"', text):
            if link.startswith("http"):
                continue
            target, _, anchor = link.partition("#")
            goal = os.path.normpath(os.path.join(os.path.dirname(path), target)) if target else path
            if not os.path.exists(goal):
                notes.append(f"{name}: リンクの先が無い {link}")
            elif anchor and anchor not in ids.get(goal, []):
                notes.append(f"{name}: リンクの先に印が無い {link}")
        tags = Tags()
        tags.feed(text)
        notes += [f"{name}: {b}" for b in tags.bad]
        if tags.open:
            notes.append(f"{name}: 閉じていないタグ {tags.open}")
    return len(pages), notes


def self_test():
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(os.path.join(root, "chapters"))
        for name, text in {"index.html": '<p id="a">x<br></p><a href="chapters/b.html#s1">y</a><svg><line x="1"/></svg>',
                           "chapters/b.html": '<p id="s1"></p><p id="s1"></p><a href="#no"></a><a href="no.html"></a><a href="../index.html#a"></a><div></p></div><div>'}.items():
            with open(os.path.join(root, name), "w", encoding="utf-8") as f:
                f.write(text)
        notes = check(root)[1]
    want = ["id の重複 s1", "印が無い #no", "先が無い no.html", "タグの対応 </p>", "閉じていないタグ ['div']"]
    if len(notes) != len(want) or not all(any(w in n for n in notes) for w in want):
        sys.exit(f"自己点検: 失敗 {notes}")
    print("自己点検: 成功")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif sys.argv[1:]:
        sys.exit(__doc__)
    else:
        count, found = check(ROOT)
        print("\n".join(found + [f"{count} ページ、問題 {len(found)} 件"]))
        sys.exit(1 if found else 0)
