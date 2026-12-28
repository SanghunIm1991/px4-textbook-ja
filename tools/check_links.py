"""全ページの中のリンクと、タグの対応を点検する（読み取りだけ）。使い方: py -3.13 -I tools/check_links.py

見るもの: 相対リンクの先のファイルと # の先の印、重なった id、開いたタグと閉じたタグの対応、
  リンクの文字の番号（第N章、実機編N、Tips集、N節、N-M節、「N. 題」）とリンクの先の一致。外部の URL は開かない。
見ていないこと: リンクの付いていない「第N章」の番号、節の番号を書いて # を付けないリンクの節、1つのリンクの中の2つめ以降の番号、
  図・表の番号、章・実機編・Tips集でないページ（略語集、目次）へ張った「第N章」。
--self-test  わざと入れた誤りを見つけることを確かめる
"""
import glob
import html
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


def number_note(label, goal, anchor, text):
    """リンクの文字の番号がリンクの先と違えば、違いを返す。text はリンクの先のページの中身。"""
    page = os.path.basename(goal)
    m = re.match(r"ch(\d\d)-", page)
    place = f"第{int(m[1])}章" if m else {"flight-law.html": "実機編1", "parts-assembly.html": "実機編2", "tips.html": "Tips集"}.get(page)
    said = re.search(r"第\d+章|実機編\d+|Tips集", label)
    said = said[0] if said else ""
    if not said and not anchor and m and (title := re.match(r"(?:← )?(\d+)\. ", label)):
        said = f"第{title[1]}章"
    if said and place and said != place:
        return f"文字は {said}、先は {place}"
    section = re.search(r"(?<![\d-])(\d+(?:-\d+)?)節", label)
    if section and anchor:
        # 節でない印（c-fft など）は、それを含む節の番号で比べる
        before = text[:text.find(f' id="{anchor}"') + len(anchor) + 6]
        real = re.findall(r'\sid="s(\d+(?:-\d+)?)"', before)
        if real and real[-1] != section[1]:
            return f"文字は {section[1]}節、先は {real[-1]}節"
    return ""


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
        for link, label in re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>', text, flags=re.S):
            target, _, anchor = link.partition("#")
            goal = os.path.normpath(os.path.join(os.path.dirname(path), target)) if target else path
            if link.startswith("http") or goal not in pages:
                continue
            label = html.unescape(re.sub(r"<[^>]+>", "", label)).strip()
            if why := number_note(label, goal, anchor, pages[goal]):
                notes.append(f"{name}: 番号の違い「{label}」{link}（{why}）")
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
    ch = '<h2 id="s4">4. 甲</h2><h3 id="s4-3">4-3. 乙</h3><h3 id="c-fft">丙</h3><h3 id="s5-1">5-1. 丁</h3>'
    good = [("第14章の4-3節", "ch14-a.html", "s4-3"), ("第14章の4-3節", "ch14-a.html", "c-fft"), ("第14章", "ch14-a.html", ""), ("4節", "ch14-a.html", "s4"),
            ("← 14. 甲", "ch14-a.html", ""), ("実機編1の4節", "flight-law.html", "s4"), ("Tips集の5-1節", "tips.html", "s5-1"), ("第14章の表14-3", "ch14-a.html", "s4-3"), ("目次", "index.html", "")]
    wrong = [("第13章の4-3節", "ch14-a.html", "s4-3"), ("第14章の4-2節", "ch14-a.html", "s4-3"), ("第14章の5節", "ch14-a.html", "s5-1"), ("第14章の5-1節", "ch14-a.html", "c-fft"),
             ("13. 甲 →", "ch14-a.html", ""), ("実機編2の4節", "flight-law.html", "s4"), ("第14章の4節", "tips.html", "s4")]
    missed = [g for g in good if number_note(*g, ch)] + [w for w in wrong if not number_note(*w, ch)]
    if missed:
        sys.exit(f"自己点検: 失敗（番号の照合） {missed}")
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
