"""図でない部品（枠・変数名・表など）の見本を、今と案を並べて作る。使い方: py -3.13 -I tools/make_sample.py <名前> <部品> [...] [--css "<案の CSS>" ...] [--narrow]

部品は「.クラス.クラス」か「要素名.クラス」。後ろに「/文字列」を付けると、その文字列をいちばん多く含むものを選ぶ（例: ".callout.ref/<pre"）。
chapters/ の実際の部品を写し、いちばん上に今の assets/style.css のまま、その下に --css の案を1つずつ当てたものを並べる。部品ごとに1つの図にする。
節の白い面の外にある部品は、ページの地の色の上に置く。
--narrow は、幅 390px の画面で見るための形（部品の幅 312px）にする。画面の幅は描くときに決まるので、必ず --width 390 と組にする。
書くのは work/sample-<名前>.html（--narrow なら work/sample-<名前>-narrow.html）だけ。ブラウザは動かさないので、続けて、別のコマンドで描く:
  py -3.13 -I tools/render_figures.py work/sample-<名前>.html <一時フォルダ>
  py -3.13 -I tools/render_figures.py work/sample-<名前>-narrow.html <一時フォルダ> --width 390
見られないもの: ページ全体の中での見え方、図の入った部品、動き。高さは文字数からの見積もりなので、下が切れていないかを画像で見る。
自己点検: py -3.13 -I tools/make_sample.py --self-test
"""
import argparse
import glob
import html
import os
import re
import sys
from html.parser import HTMLParser

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Finder(HTMLParser):
    """当たった要素を (HTML, 白い節の中か) で集める。"""

    def __init__(self, source, tag, classes):
        super().__init__()
        self.source, self.tag, self.classes, self.stack, self.found = source, tag, classes, [], []
        self.lines = [0, *(m.end() for m in re.finditer("\n", source))]
        self.feed(source)

    def place(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append((tag, set((dict(attrs).get("class") or "").split()), self.place()))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                name, classes, start = self.stack[i]
                if self.tag in ("", name) and self.classes <= classes:
                    end = self.source.index(">", self.place()) + 1
                    self.found.append((self.source[start:end], any("chapter-section" in n[1] for n in self.stack[:i])))
                del self.stack[i:]
                break


def pick(sources, wanted):
    name, _, need = wanted.partition("/")
    if not re.fullmatch(r"[a-z0-9]*(\.[\w-]+)*", name) or not name:
        raise ValueError(f"部品の書き方が違う: {wanted}")
    tag, *classes = name.split(".")
    found = [f for s in sources for f in Finder(s, tag, set(classes)).found if need in f[0] and "<svg" not in f[0]]
    if not found:
        raise ValueError(f"部品が無い（図の入ったものは除く）: {wanted}")
    return max(found, key=lambda f: (f[0].count(need) if need else 0, -len(f[0])))


def height(box, width):
    """文字数から多めに見積もる。1文字 17px、1行 33px とみなす。"""
    lines = 0
    for part in re.split(r"</(?:p|li|tr|pre|h\d|dt|dd|div)>", box):
        plain = html.unescape(re.sub(r"<[^>]+>", "", part))
        lines += plain.count("\n") + 1 if "<pre" in part else len(plain.strip()) * 17 // (width - 60) + 1
    return 70 + lines * 41


def build(sources, wanted, plans, narrow):
    width, canvas = (312, 632) if narrow else (750, 750)
    figures = []
    for number, item in enumerate(wanted, 1):
        box, inside = pick(sources, item)
        box = re.sub(r'\sid="[^"]*"', "", box)
        box = box if inside else f'<div style="background:var(--bg);padding:12px 0">{box}</div>'
        step = height(box, width) * (2 if narrow and "<table" in box else 1)
        body = "".join(f'<text class="t-b" x="0" y="{i * step + 16}">{html.escape(label)}</text><foreignObject x="0" y="{i * step + 24}" width="{width}" height="{step - 30}">'
                       f'<div xmlns="http://www.w3.org/1999/xhtml" class="plan-{i}">{box}</div></foreignObject>'
                       for i, label in enumerate(["今", *(f"案{n}" for n in range(1, len(plans) + 1))]))
        figures.append(f'<figure><div class="diagram"><svg viewBox="0 0 {canvas} {step * (len(plans) + 1)}">{body}</svg></div>'
                       f"<figcaption>図1.{number} {html.escape(item)}</figcaption></figure>")
    style = "\n".join(f".plan-{i}{{{css}}}" for i, css in enumerate(plans, 1))
    return f'<!doctype html><html lang="ja"><meta charset="utf-8"><title>見本</title><style>{style}</style>{"".join(figures)}</html>'


def self_test():
    page = ('<main><p class="lead">地の上 <code>a</code></p><section class="chapter-section"><div class="callout ref" id="x"><div>甲<br>乙</div></div>'
            '<div class="callout ref"><pre>b\nc</pre></div><div class="callout warn"><svg></svg></div></section></main>')
    assert pick([page], ".callout.ref/<pre") == ('<div class="callout ref"><pre>b\nc</pre></div>', True)
    assert pick([page], "p.lead")[1] is False
    for wrong in (".callout.warn", ".none", "a b"):
        try:
            pick([page], wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)
    out = build([page], [".callout", ".lead"], [".callout{color:red}"], False)
    assert out.count("<figure>") == out.count("<svg") == 2 and 'id="x"' not in out
    assert ".plan-1{.callout{color:red}}" in out and out.count("案1") == 2 and out.count("background:var(--bg)") == 2
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name")
    parser.add_argument("parts", nargs="+")
    parser.add_argument("--css", action="append", default=[])
    parser.add_argument("--narrow", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]+", args.name):
        sys.exit("名前は、英数字・「-」・「_」だけにする")
    sources = []
    for path in sorted(glob.glob(os.path.join(ROOT, "chapters", "*.html"))):
        with open(path, encoding="utf-8") as f:
            sources.append(f.read())
    try:
        text = build(sources, args.parts, args.css, args.narrow)
    except ValueError as e:
        sys.exit(str(e))
    path = os.path.join(ROOT, "work", f"sample-{args.name}{'-narrow' if args.narrow else ''}.html")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"書いた: {path}（部品 {len(args.parts)} 個、案 {len(args.css)} 個）")


if __name__ == "__main__":
    main()
