"""色が地に溶けていないかを、全ページで、明るい表示と暗い表示の両方について計算する。使い方: py -3.13 -I tools/check_colors.py

見るもの:
  1. 変数名（code）・コード（pre）・表の見出し（th）に敷いた色と、そのすぐ下の地の差。1.10 より小さければ出す
     （見えにくいと言われた枠が 1.05、指摘の無い節の中が 1.13 なので、その間にした）。
  2. 文字と、その下の地の差。4.5 より小さければ出す（アクセシビリティの一般的な目安）。
出さないと決めたもの: 表の見出しの中の変数名に敷いた色（見出しの欄全体に色が付いていて、等幅の字体で区別できるため。2027-01-02）。
同じ組み合わせは1行にまとめ、件数と最初の場所を出す。指摘があれば終了コード 1。読めない色の書き方があれば、止まって 2。
CSS の効き方は、要素名・クラス・子孫・子（>）の指定だけをまねる。見ていないもの: 図（svg）の中、:hover などの「:」や属性の付いた指定、
暗い表示の :root 以外の @media の中（ボタン・狭い画面・印刷）、透明度、画像、実際の画面での見え方。
自己点検: py -3.13 -I tools/check_colors.py --self-test
"""
import glob
import os
import re
import sys
from html.parser import HTMLParser

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CHIPS = {"code", "pre", "th"}
CHIP_MIN, TEXT_MIN = 1.10, 4.5
DARK = "(prefers-color-scheme: dark)"


def blocks(css):
    """CSS を、いちばん外側の (セレクタか @規則, 中身) に分ける。"""
    css, start, depth, head = re.sub(r"/\*.*?\*/", "", css, flags=re.S), 0, 0, ""
    for i, c in enumerate(css):
        if c == "{":
            depth += 1
            if depth == 1:
                head, start = css[start:i].strip(), i + 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                yield head, css[start:i]
                start = i + 1


def declarations(body):
    return [(k.strip(), v.strip()) for k, v in re.findall(r"([\w-]+)\s*:\s*((?:[^;()]|\([^()]*(?:\([^()]*\)[^()]*)*\))+)", body)
            if k.strip() in ("color", "background", "background-color") or k.strip().startswith("--")]


def read_css(css, dark):
    """[(詳細度, 順番, [(結び方, 要素名, クラスの集まり)], 指定)] を返す。"""
    rules = []
    for head, body in blocks(css):
        if head.startswith("@"):
            if not (dark and head.startswith("@media") and DARK in head):
                continue
            inner = [(h, b) for h, b in blocks(body)]
        else:
            inner = [(head, body)]
        for selectors, text in inner:
            found = declarations(text)
            for selector in selectors.split(",") if found else ():
                selector = selector.strip().replace(":root", "html")
                if re.search(r"[:\[+~*#]", selector):
                    continue
                parts = []
                for link, compound in re.findall(r"(>?)\s*([\w.-]+)", selector):
                    tag, *classes = compound.split(".")
                    parts.append((link, tag, set(classes)))
                weight = (sum(len(p[2]) for p in parts), sum(bool(p[1]) for p in parts))
                rules.append((weight, len(rules), parts, found))
    return rules


def matches(parts, chain):
    def fits(part, node):
        return part[1] in ("", node[0]) and part[2] <= node[1]

    def walk(i, j):  # parts[i] が chain[j] に当たったあと、残りを外側へ探す
        if i == 0:
            return True
        outer = [j - 1] if parts[i][0] == ">" else range(j - 1, -1, -1)
        return any(k >= 0 and fits(parts[i - 1], chain[k]) and walk(i - 1, k) for k in outer)
    return fits(parts[-1], chain[-1]) and walk(len(parts) - 1, len(chain) - 1)


def color(value, env):
    """(R, G, B, 不透明度) を返す。読めなければ ValueError。"""
    value = value.strip()
    if m := re.fullmatch(r"var\((--[\w-]+)\)", value):
        if m[1] not in env:
            raise ValueError(f"決めていない変数: {value}")
        return color(env[m[1]], env)
    if value in ("none", "transparent"):
        return (0, 0, 0, 0)
    if m := re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value):
        h = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        return (*(int(h[i:i + 2], 16) for i in (0, 2, 4)), 1)
    if m := re.fullmatch(r"color-mix\(in srgb,\s*(.+?)\s+([\d.]+)%,\s*(.+)\)", value):
        a, b, p = color(m[1], env), color(m[3], env), float(m[2]) / 100
        alpha = a[3] * p + b[3] * (1 - p)
        return (*((a[i] * a[3] * p + b[i] * b[3] * (1 - p)) / alpha if alpha else 0 for i in range(3)), alpha)
    raise ValueError(f"読めない色の書き方: {value}")


def over(top, ground):
    return tuple(top[i] * top[3] + ground[i] * (1 - top[3]) for i in range(3))


def contrast(a, b):
    def light(rgb):
        v = [c / 255 / 12.92 if c / 255 <= .04045 else ((c / 255 + .055) / 1.055) ** 2.4 for c in rgb]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + .05) / (low + .05)


class Page(HTMLParser):
    def __init__(self, name, rules, theme, found):
        super().__init__()
        self.name, self.rules, self.theme, self.found = name, rules, theme, found
        self.stack, self.skip, self.seen = [], 0, {}  # stack: (要素名, クラス, 変数, 文字の色, 地の色)

    def add(self, what, ratio):
        where = next((".".join(["", *sorted(n[1])]) for n in reversed(self.stack) if n[1]), "")
        key = (self.theme, what, self.stack[-1][0], where, round(ratio, 2))
        self.found.setdefault(key, []).append(f"{self.name}:{self.getpos()[0]}")

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        if self.skip or tag in ("svg", "style", "script", "title"):
            self.skip += 1
            return
        attrs = dict(attrs)
        node = (tag, frozenset((attrs.get("class") or "").split()))
        chain = [n[:2] for n in self.stack] + [node]
        env, text, ground = self.stack[-1][2:] if self.stack else ({}, (0, 0, 0), (255, 255, 255))
        chain_key = tuple(chain)
        if chain_key not in self.seen:
            self.seen[chain_key] = [d for *_, d in sorted((r for r in self.rules if matches(r[2], chain)), key=lambda r: r[:2])]
        got = {}
        for found in self.seen[chain_key] + [declarations(attrs.get("style") or "")]:
            for k, v in found:
                got["background" if k == "background-color" else k] = v.replace("!important", "").strip()
        if own := {k: v for k, v in got.items() if k.startswith("--")}:
            env = {**env, **own}
        if got.get("color", "inherit") not in ("inherit", "currentColor"):
            text = over(color(got["color"], env), ground)
        below, above = ground, color(got.get("background", "none"), env)
        ground = over(above, ground)
        in_head = any(n[0] == "th" for n in self.stack)
        self.stack.append((*node, env, text, ground))
        if tag in CHIPS and above[3] and not (tag == "code" and in_head) and (r := contrast(ground, below)) < CHIP_MIN:
            self.add("敷いた色と地", r)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.skip:
            self.skip -= 1
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data.strip() and self.stack and not self.skip and (r := contrast(self.stack[-1][3], self.stack[-1][4])) < TEXT_MIN:
            self.add("文字と地", r)


def check(pages, css):
    """{(表示, 何の差, 要素名, いちばん近いクラス, 差): [場所]} を返す。pages は {名前: HTML}。"""
    found = {}
    for theme, dark in (("明るい表示", False), ("暗い表示", True)):
        for name, source in pages.items():
            own = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", source, flags=re.S))
            Page(name, read_css(css + "\n" + own, dark), theme, found).feed(source)
    return found


def self_test():
    css = (":root{--bg:#F4F2EC;--ink:#1B2230;--chip:#EFEDE6} @media (prefers-color-scheme: dark){:root{--bg:#12161D;--ink:#E6E9EE;--chip:#222a36}}"
           "body{background:var(--bg);color:var(--ink)} .s{background:#fff} @media print{.s{background:#000}}"
           "code{background:var(--chip)} th{background:var(--chip)} pre{background:var(--chip)} pre code{background:none} .ok{--chip:color-mix(in srgb,var(--ink) 12%,transparent)}")

    def run(body, extra=""):
        return sorted((k[0], k[1], k[2]) for k in check({"x": f"<html><body>{body}</body></html>"}, css + extra))
    chip = ("明るい表示", "敷いた色と地", "code")
    assert run("<p><code>a</code></p>") == [chip]  # 見えにくいと言われた組み合わせ
    assert run('<div class="ok"><p><code>a</code></p></div>') == []  # 直したあと
    assert run('<div class="s" style="color:#1B2230"><code style="color:#1B2230">a</code></div>') == [("暗い表示", "文字と地", "code")]
    assert run('<div class="ok"><pre><code>a</code></pre></div>') == []
    assert run('<div class="ok"><table><tr><th>b<code>a</code></th></tr></table></div>') == []
    assert ("明るい表示", "敷いた色と地", "th") in run("<table><tr><th>b</th></tr></table>")
    assert run('<div class="ok"><p class="t">a</p></div>', " .ok > .t{color:#999}") == [("明るい表示", "文字と地", "p")]
    assert run('<div class="ok"><b><p class="t">a</p></b></div>', " .ok > .t{color:#999}") == []  # 子でなければ当たらない
    assert run("<svg><text>a</text></svg><br><p>a</p>") == []
    assert run('<p class="t">a</p>', " .t{color:var(--ink)} p{color:#999}") == []  # クラスの指定が、後の要素名の指定に勝つ
    for broken in (".t{color:hsl(0 0% 0%)}", ".t{color:var(--none)}"):
        try:
            run('<p class="t">a</p>', broken)
        except ValueError:
            continue
        raise AssertionError(f"読めない色で止まらない: {broken}")
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if sys.argv[1:]:
        sys.exit(__doc__)
    pages = {}
    for path in [os.path.join(ROOT, "index.html"), *sorted(glob.glob(os.path.join(ROOT, "chapters", "*.html")))]:
        with open(path, encoding="utf-8") as f:
            pages[os.path.basename(path)] = f.read()
    with open(os.path.join(ROOT, "assets", "style.css"), encoding="utf-8") as f:
        css = f.read()
    try:
        found = check(pages, css)
    except ValueError as e:
        print(f"動いていない: {e}")
        sys.exit(2)
    for (theme, what, tag, where, ratio), places in sorted(found.items()):
        need = CHIP_MIN if what == "敷いた色と地" else TEXT_MIN
        print(f"{theme}: {what}の差 {ratio:.2f}（{need:.2f} 以上にする） {where} の中の {tag}、{len(places)} か所（最初は {places[0]}）")
    print(f"指摘 {len(found)} 件")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
