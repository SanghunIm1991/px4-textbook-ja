"""動く図の CSS（2組の動きとキーフレーム）を、ページの中の「動きの表」から作る。使い方: py -3.13 -I tools/make_motion.py [--write] [<ページ> ...]

ページを付けなければ、chapters/ の全ページを見る。--write が無ければ、動きが表のとおりかを比べるだけで、違えば終了コード 1。
--write を付けると、表の下の動きを作り直して書く。表に誤りが1つでもあれば、どのページにも書かない。
表は、ページの <style> の中に注釈で書く（直すのは表だけ。表の直しは tools/apply_edits.py で行い、控えを残す）:

/* 動きの表 wq 13.5
show now1 0-3
show run 0-0.5 1.5-2
move slide fade 0:0 6:0 10.5:190 13.5:190
turn tilt 0:0 6:0 6.6:11 13.5:0
*/
（ここに、作った動きが入る。初めは空でよい）
/* 動きの表 wq 終わり */

1行目は、クラスの名前の初めの部分と、1周の秒数。show は見せる時間（ほかの時間は消す）。move は 秒:横 か 秒:横,縦（px）、turn は 秒:角度（度、時計回り）で、間は一定の速さで動く。
fade は、1周の初めと終わりだけ消して、元の位置へ飛ぶのを隠す。クラス .wq-now1 などを付けた部品が動く。
段階は show now1、now2、… で書く。ほかの show の文字が段階の途中で出入りすれば、問題として止める（読者に「何かを見逃したか」と思わせないため。動くメッセージの札〈tag〉は除く。札は、動きのクラスを付けた専用の g で囲み、四角を文字より先に書く。ほかの置き方では札も止まる）。
見ないもの: 秒数が図の意味に合うか、止まった図の見た目（opacity や transform の初めの値は、ページに手で書く）、表を使わずに手で書いた動き。
自己点検: py -3.13 -I tools/make_motion.py --self-test
"""
import glob
import os
import re
import sys
from html.parser import HTMLParser

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK = re.compile(r"/\* 動きの表 ([a-z][a-z0-9]*) ([\d.]+)\n(.*?)\n?\*/\n(.*?)/\* 動きの表 \1 終わり \*/", re.S)
GAP = 0.01  # 切り替わりの直前に置く点との差（%）。同じ値に丸まると、前の段階から薄く見える


def percent(value):
    return f"{value:.4f}".rstrip("0").rstrip(".") + "%"


def show(words, total):
    spans = []
    for word in words:
        a, b = map(float, word.split("-"))
        if not 0 <= a < b <= total or spans and a < spans[-1][1]:
            raise ValueError(f"時間の範囲か順番の誤り「{word}」")
        if spans and a == spans[-1][1]:
            a = spans.pop()[0]
        spans.append((a, b))
    if not spans:
        raise ValueError("見せる時間が無い")
    marks = [0.0] + sorted({x for span in spans for x in span if 0 < x < total})
    out = []
    for i, start in enumerate(marks):
        end = marks[i + 1] / total * 100 - GAP if i + 1 < len(marks) else 100
        if end <= start / total * 100:
            raise ValueError(f"短すぎる区間（{start:g} 秒から）")
        on = any(a <= start < b for a, b in spans)
        out.append(f"{percent(start / total * 100)},{percent(end)}{{opacity:{int(on)}}}")
    return "".join(out)


def path(kind, words, total):
    fade = words[:1] == ["fade"]
    points = [w.split(":") for w in words[fade:]]
    times = [float(t) for t, _ in points]
    if len(times) < 2 or times[0] != 0 or times[-1] != total or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("秒は、0 から1周の終わりまで、小さい順に書く")
    out = []
    for t, (_, value) in zip(times, points):
        if kind == "turn":
            how = f"rotate({float(value):g}deg)"
        else:
            x, y = (value.split(",") + ["0"])[:2]
            how = f"translate({float(x):g}px,{'0' if float(y) == 0 else f'{float(y):g}px'})"
        hide = f";opacity:{int(t not in (0, total))}" if fade else ""
        out.append(f"{percent(t / total * 100)}{{transform:{how}{hide}}}")
    return "".join(out)


def build(prefix, seconds, table):
    """表から CSS を作る。誤りは ValueError。"""
    total, frames = float(seconds), {}
    for line in table.split("\n"):
        kind, name, *words = line.split() + ["", ""][:max(0, 2 - len(line.split()))]
        if kind not in ("show", "move", "turn") or not re.fullmatch(r"[a-z][a-z0-9]*", name):
            raise ValueError(f"読めない行「{line}」")
        if name in frames:
            raise ValueError(f"同じ名前が2つある「{name}」")
        try:
            frames[name] = show(words, total) if kind == "show" else path(kind, words, total)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from None
    sets = ((":checked", ""), (":not(:checked)", "-again"))
    rules = [f"  .play-switch{state} ~ .diagram .{prefix}-{n}{{animation:{prefix}-{n}{tail} {total:g}s linear infinite}}" for state, tail in sets for n in frames]
    keys = [f"@keyframes {prefix}-{n}{tail}{{{f}}}" for _, tail in sets for n, f in frames.items()]
    return "\n".join(["@media screen and (prefers-reduced-motion:no-preference){", *rules, "}", *keys]) + "\n"


def remake(text):
    """(作り直した中身, 表の数, 表と違う動きの名前)。"""
    plain, stale, names = text.replace("\r\n", "\n"), [], []

    def one(m):
        prefix, seconds, table, now = m.groups()
        try:
            made = build(prefix, seconds, table)
        except ValueError as e:
            raise ValueError(f"表 {prefix}: {e}") from None
        names.append(prefix)
        if made != now:
            stale.append(prefix)
        return m.group(0)[:m.start(4) - m.start()] + made + m.group(0)[m.end(4) - m.start():]

    new = BLOCK.sub(one, plain)
    if plain.count("/* 動きの表 ") != 2 * len(names):
        raise ValueError("動きの表の初めか終わりの行が読めない")
    return (new.replace("\n", "\r\n") if "\r\n" in text else new), len(names), stale


class Texts(HTMLParser):
    """文字が入っている部品のクラスを、図ごとに集める（動くメッセージの札 tag の中は除く）。"""

    def __init__(self):
        super().__init__()
        self.stack, self.names = [], set()

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if "tag" in classes and self.stack and self.stack[-1][0] == "g" and self.stack[-1][1]:
            self.stack[-1][1].append("tag")  # 札の四角は文字の前に並ぶので、囲む g ごと札とみなす。クラスの無い g と svg には広げない（札でない文字まで外れるため）
        if tag not in ("input", "br", "img", "meta", "link", "hr", "wbr", "source", "col"):
            self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        classes = {c for _, cs in self.stack for c in cs}
        if data.strip() and any(t == "text" for t, _ in self.stack) and "tag" not in classes:
            self.names |= classes


def late_texts(text):
    """段階の途中で出入りする文字。段階は show now1、now2、… の初めの秒で見分ける。"""
    plain, out = text.replace("\r\n", "\n"), []
    reader = Texts()
    reader.feed(plain)
    for prefix, seconds, table, _ in BLOCK.findall(plain):
        shows = {}
        for line in table.split("\n"):
            kind, name, *words = line.split()
            if kind == "show":
                shows[name] = [tuple(map(float, w.split("-"))) for w in words]
        edges = {0.0, float(seconds)} | {a for n, spans in shows.items() if re.fullmatch(r"now\d+", n) for a, _ in spans}
        for name, spans in shows.items():
            late = sorted({x for span in spans for x in span} - edges)
            # 続いた範囲（0-2 2-5）の境目では、見た目が変わらない
            late = [x for x in late if not (any(a == x for a, _ in spans) and any(b == x for _, b in spans))]
            if late and f"{prefix}-{name}" in reader.names:
                out.append(f"段階の途中（{'、'.join(f'{x:g}' for x in late)} 秒）で文字が変わる: {prefix}-{name}。段階の切り替わりにそろえる（読者に「何かを見逃したか」と思わせないため）")
    return out


def self_test():
    failed = []
    figure = '/* 動きの表 wq 10\nshow now1 0-4\nshow now2 4-10\nshow a {}\n*/\n/* 動きの表 wq 終わり */</style><input class="wq-a"><svg><g class="wq-a{}">{}</g></svg>'
    for span, tag, inside, want in (("4-7", "", "<g><text>突風</text></g>", 1), ("4-10", "", "<text>突風</text>", 0), ("4-7 7-10", "", "<text>突風</text>", 0),
                                    ("5-7", "", '<rect class="tag" x="1"/><text>札</text>', 0),("5-7", "", '</g><rect class="tag" x="1"/><g class="wq-a"><text>札でない</text>', 1), ("5-7", "", '<rect x="1"/>', 0), ("5-7", "", "</g><g><text>外</text>", 0)):
        if len(late_texts(figure.format(span, tag, inside))) != want:
            failed.append(f"段階の途中の文字 {span} {inside}")
    page = "a\n/* 動きの表 wq 10\nshow now 0-2 5-10\nmove go fade 0:0 5:10,-4 10:10\nturn tip 0:0 10:-8\n*/\n/* 動きの表 wq 終わり */\nb\n"
    new, count, stale = remake(page)
    for want in ("@keyframes wq-now{0%,19.99%{opacity:1}20%,49.99%{opacity:0}50%,100%{opacity:1}}",
                 "50%{transform:translate(10px,-4px);opacity:1}100%{transform:translate(10px,0);opacity:0}", "@keyframes wq-tip-again{0%{transform:rotate(0deg)}100%{transform:rotate(-8deg)}}",
                 ".play-switch:not(:checked) ~ .diagram .wq-go{animation:wq-go-again 10s linear infinite}"):
        if want not in new:
            failed.append(f"作った動きに無い {want}")
    if (count, stale) != (1, ["wq"]) or remake(new) != (new, 1, []) or remake(new.replace("10:-8", "10:-9"))[2] != ["wq"]:
        failed.append("表との比較")
    if remake(page.replace("\n", "\r\n"))[0] != new.replace("\n", "\r\n"):
        failed.append("改行")
    for bad in ("show now 2-1", "show now 0-11", "show now 3-5 4-6", "show now", "show now 2-2.0001", "move go 0:0 5:1", "move go 1:0 10:1", "turn tip 0:0 5:x 10:1", "jump a 0-1", "show", "", "show now 0-1\nshow now 2-3"):
        try:
            build("wq", "10", bad)
            failed.append(f"止めるはずの表 {bad!r}")
        except ValueError:
            pass
    try:
        remake(page.replace("終わり", "おわり"))
        failed.append("閉じていない表")
    except ValueError:
        pass
    if failed:
        sys.exit(f"自己点検: 失敗 {failed}")
    print("自己点検: 成功")


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        return self_test()
    pages = [a for a in args if a != "--write"]
    if any(p.startswith("-") for p in pages):
        sys.exit(__doc__)
    pages = [os.path.abspath(p) for p in pages] or sorted(glob.glob(os.path.join(ROOT, "chapters", "*.html")))
    made, problems, tables = {}, [], 0
    for page in pages:
        name = os.path.basename(page)
        if os.path.dirname(page) != os.path.join(ROOT, "chapters"):
            sys.exit(f"使い方: chapters/ のページだけを渡す: {page}")
        with open(page, "rb") as f:
            text = f.read().decode("utf-8")
        try:
            new, count, stale = remake(text)
        except ValueError as e:
            problems.append(f"{name}: {e}")
            continue
        tables += count
        problems += [f"{name}: {p}" for p in late_texts(text)]
        if stale:
            made[page] = new
            if "--write" not in args:
                problems.append(f"{name}: 動きが表と違う（{'、'.join(stale)}）。--write で作り直す")
    if "--write" in args and not problems:
        for page, new in made.items():
            with open(page, "wb") as f:
                f.write(new.encode("utf-8"))
            print(f"書いた: {os.path.basename(page)}")
    for problem in problems:
        print(problem)
    print(f"動きの表 {tables} 個、問題 {len(problems)} 件")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
