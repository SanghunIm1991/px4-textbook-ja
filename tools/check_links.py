"""全ページの中のリンクと、タグの対応を点検する（読み取りだけ）。使い方: py -3.13 -I tools/check_links.py

見るもの: 相対リンクの先のファイルと # の先の印、重なった id、開いたタグと閉じたタグの対応、
  リンクの文字の番号（第N章、実機編N、Tips集、N節、N-M節、「N. 題」）とリンクの先の一致。外部の URL は開かない。
見ていないこと: リンクの付いていない「第N章」の番号、節の番号を書いて # を付けないリンクの節、1つのリンクの中の2つめ以降の番号、
  図・表の番号、章・実機編・Tips集でないページ（略語集、目次）へ張った「第N章」。
部品の箱（class="component"）の見出しは番号を持たず、名前で指すので、ほかの箱・見出しと同じものが全ページに無いかも見る。
番号の形は、前の形（4-3節）と新しい形（14.4.3、LAW.3.1）の両方を読む（2026-12-30 から、全ページが新しい形になるまで）。
  新しい形の見出しが1つでもあるページは、すべての見出しの番号が、章の番号と id（s4-3）から決まる番号と合うかも見る（部品の箱の c- の見出しは除く）。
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
MARK = {"flight-law.html": "LAW", "parts-assembly.html": "PARTS", "tips.html": "TIPS", "abbreviations.html": "ABBR", "cpp-notes.html": "CPP"}
NEW = re.compile(r"([A-Z]+(?:\.\d+)+|\d+(?:\.\d+)+)(?=$|\s)")  # 新しい形の番号（文字の先頭）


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


def top_of(page):
    """ページの番号の先頭（14、LAW）。番号を持たないページは空。"""
    m = re.match(r"ch(\d\d)-", page)
    return str(int(m[1])) if m else MARK.get(page, "")


def headings(text):
    """[(位置, 段, id, 文字)] を返す。章の目次の見出しは除く。"""
    found = [(m.start(), m[1], (re.findall(r'\bid="([^"]+)"', m[2]) or [""])[0], html.unescape(re.sub(r"<[^>]+>", "", m[3])).strip())
             for m in re.finditer(r"<h([23])\b([^>]*)>(.*?)</h\1>", text, flags=re.S)]
    return [h for h in found if h[2] != "toc-h"]


def real_number(page, anchor, text):
    """印のある所の番号を、新しい形で返す。見出しに番号が無ければ、その前の、番号のある見出しで答える。"""
    at, real = text.find(f' id="{anchor}"'), ""
    for start, _, _, title in headings(text):
        if start > at:
            break
        if m := NEW.match(title):
            real = m[1]
        elif m := re.match(r"(\d+)(?:-(\d+))?\. ", title):
            real = ".".join(x for x in (top_of(page), m[1], m[2]) if x)
    return real


def heading_notes(page, text):
    """新しい形のページで、見出しの番号が、章の番号と並びの順から決まる番号と違うものを返す。id は変えない決まりなので、番号とずれてよい。"""
    heads, minor, notes = headings(text), 0, []
    major = -1 if any(h[2] == "s0" for h in heads) else 0  # 章と実機編は 0 から、略語集と Tips集は 1 から数える
    if not any(NEW.match(h[3]) for h in heads):
        return []
    for _, level, anchor, title in heads:
        if anchor.startswith("c-"):
            continue
        if level == "2":
            major, minor = major + 1, 0
            want = f"{top_of(page)}.{major}"
        else:
            minor += 1
            want = f"{top_of(page)}.{major}.{minor}"
        said = NEW.match(title)
        if not said or said[1] != want:
            notes.append(f"見出しの番号の違い「{title}」（並びの順からは {want}）")
    return notes


def box_notes(pages):
    """部品の箱の見出しと同じ見出しを返す。番号を除いて比べる。pages は {ファイル名: HTML}。"""
    found = []
    for name, text in pages.items():
        for start, _, _, title in headings(text):
            box = text[:start].rstrip().endswith('<div class="component">')
            found.append((re.sub(r"^(?:\d+(?:-\d+)?\. |(?:[A-Z]+|\d+)(?:\.\d+)+ )", "", title), box, name))
    titles = [t for t, _, _ in found]
    return [f"{n}: 部品の箱の見出しと同じ見出しがある「{t}」（{'、'.join(o for u, _, o in found if u == t)}）"
            for t, box, n in found if box and titles.count(t) > 1]


def number_note(label, goal, anchor, text):
    """リンクの文字の番号がリンクの先と違えば、違いを返す。text はリンクの先のページの中身。"""
    page = os.path.basename(goal)
    m = re.match(r"ch(\d\d)-", page)
    place = f"第{int(m[1])}章" if m else {"flight-law.html": "実機編1", "parts-assembly.html": "実機編2", "tips.html": "Tips集", "cpp-notes.html": "補章"}.get(page)
    said = re.search(r"第\d+章|実機編\d+|Tips集|補章", label)
    said = said[0] if said else ""
    if not said and not anchor and m and (title := re.match(r"(?:← )?(\d+)\. ", label)):
        said = f"第{title[1]}章"
    if said and place and said != place:
        return f"文字は {said}、先は {place}"
    if anchor and (new := NEW.match(label)) and new[1] != (real := real_number(page, anchor, text)):
        return f"文字は {new[1]}、先は {real}"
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
        notes += [f"{name}: {n}" for n in heading_notes(os.path.basename(path), text)]
        tags = Tags()
        tags.feed(text)
        notes += [f"{name}: {b}" for b in tags.bad]
        if tags.open:
            notes.append(f"{name}: 閉じていないタグ {tags.open}")
    notes += box_notes({os.path.relpath(p, root): t for p, t in pages.items()})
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
    new = '<h2 id="toc-h">目次</h2><h2 id="s0">14.0 甲</h2><h2 id="s1">14.1 一</h2><h2 id="s2">14.2 二</h2><h2 id="s3">14.3 三</h2><h2 id="s4">14.4 乙</h2><h3 id="s4-1">14.4.1 四</h3><h3 id="s4-2">14.4.2 五</h3><h3 id="s4-3">14.4.3 丙</h3><h3 id="c-fft">丁</h3><h2 id="summary">14.5 まとめ</h2><h2 id="sources">14.6 出典</h2>'
    law = '<h2 id="s1">LAW.1 甲</h2><h3 id="s1-1">LAW.1.1 乙</h3>'
    good = [("14.4.3", "ch14-a.html", "s4-3", new), ("14.4 乙", "ch14-a.html", "s4", new), ("14.4.3", "ch14-a.html", "c-fft", new), ("14.5 まとめ", "ch14-a.html", "summary", new),
            ("14.4.3", "ch14-a.html", "s4-3", ch), ("LAW.1.1", "flight-law.html", "s1-1", law)]
    wrong = [("14.4.2", "ch14-a.html", "s4-3", new), ("13.4.3", "ch14-a.html", "s4-3", ch), ("14.4", "ch14-a.html", "s4-3", new), ("14.6 まとめ", "ch14-a.html", "summary", new),
             ("TIPS.1.1", "flight-law.html", "s1-1", law)]
    missed += [g for g in good if number_note(*g)] + [w for w in wrong if not number_note(*w)]
    abbr = '<h2 id="index">ABBR.1 索引</h2><h2 id="px4">ABBR.2 甲</h2><h2 id="sources">ABBR.3 出典</h2><h3 id="sources-a">ABBR.3.1 乙</h3><h3 id="sources-b">ABBR.3.2 丙</h3>'
    missed += heading_notes("abbreviations.html", abbr) + heading_notes("flight-law.html", '<h2 id="s0">LAW.0 甲</h2><h2 id="s1">LAW.1 乙</h2><h2 id="summary">LAW.2 まとめ</h2>')
    missed += heading_notes("ch14-a.html", new) + heading_notes("flight-law.html", law) + heading_notes("ch14-a.html", ch)
    moved = '<h2 id="s0">14.0 甲</h2><h2 id="s1">14.1 乙</h2><h3 id="s1-1">14.1.1 丙</h3><div id="s1-2">枠</div><h3 id="s1-3">14.1.2 丁</h3>'  # 1.2 を枠に移し、id を変えずに番号を詰めた形
    if heading_notes("ch14-a.html", moved) or number_note("14.1.2", "ch14-a.html", "s1-3", moved) or len(heading_notes("ch14-a.html", moved.replace("14.1.2", "14.1.3"))) != 1:
        missed.append("節を枠に移した後の番号")
    box = '<div class="component">\n  <h3 id="c-a">{}</h3></div>'
    if box_notes({"a": '<h3 id="s1-1">1-1. 役割: 甲</h3>' + box.format("甲"), "b": '<h2 id="s1">1. 役割</h2><h2 id="s2">2. 役割</h2>' + box.format("乙")}):
        missed.append("箱の見出し: 重なりが無いのに指摘した")
    for other in ('<h3 id="s1-1">1-1. 甲</h3>', '<h3 id="s1-1"><span class="sec-no">9.1.1</span> 甲</h3>'):
        if len(box_notes({"a": box.format("甲"), "b": other})) != 1:
            missed.append(f"箱の見出し: 重なりを見落とした {other}")
    if len(box_notes({"a": box.format("甲"), "b": box.format("甲")})) != 2:
        missed.append("箱どうしの重なり")
    for bad in (new.replace("14.4.3", "14.4.2"), new.replace("14.5 ", ""), new.replace("14.6 ", "14.7 "), new.replace("14.4 ", "13.4 ")):
        if len(heading_notes("ch14-a.html", bad)) != 1:
            missed.append(bad)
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
