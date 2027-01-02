"""章の図（SVG）を、画面を出さない Edge で PNG にする。使い方: py -3.13 -I tools/render_figures.py <章の番号か、ページのパス> <出力フォルダ> [--fig <図の番号,...>] [--at <秒,...>] [--width <px>] [--press]

左に明るい表示、右に暗い表示を並べた1枚を作る（片方だけを見て済ませないため）。普段のプロファイルは使わず、出力フォルダの中の空のプロファイルで動かす。
外部への通信は、名前の解決とプロキシを止めて防ぐ。出力フォルダは、リポジトリの外（一時フォルダ）にする。1章ずつ実行する（同じページの別の図と、同じ見本の別の幅は、3つまで同時でよい）。
幅は、付けなければ 880px。--width 390 で狭い画面の幅にする（幅を合わせただけの近似で、スマートフォンの確認にはならない）。
--press を付けると、画像は作らず、「最初から見る」のボタンを3回押して、すべての動きが 0 秒に戻るかと、入れ替わる2組の動きが同じかを確かめる
（押すのはこのボタンだけ。違えば終了コード 1。指やキーボードでの操作と、見た目は確かめない）。
章の番号は 8・08・ch08 のどれでもよい。間章と付録は、ページのパスで指定する。
--fig 8.3 を付けると、その番号の図だけを描く。
--at が無ければ、動く図も動きを止めて、止まった絵で描く。
--at 2,5,9 を付けると、動く図だけを、チェックを選んだ状態（ページを開いたときの状態）にし、動き始めてからその秒数の場面で止めて、1枚の画像に上から順に並べる（動きのなめらかさと、操作は見ない）。
「最初から見る」のボタンの図で、押したあとに使う同じ動きの組（名前の末尾が -again）は描かない。
場面を止める計算は、animation-delay を単独で、「.play-switch:checked ~ .diagram 」で始まるセレクタに書いた動きにだけ合う。ほかの書き方で開始のずれがある図では、描かずに終わる。
自己点検（ブラウザは起動しない）: py -3.13 -I tools/render_figures.py --self-test
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WIDTH = 880
DARK_RULE = "(prefers-color-scheme: dark)"
MOTION_RULE = " and (prefers-reduced-motion:no-preference)"


PLAYING = ".play-switch:checked ~ .diagram"
REPLAY = "最初から見る"
PRESS = """<pre id="result"></pre><script>
const lines = [...document.querySelectorAll("figure")].map(f => {
  const box = f.querySelector(".diagram"), button = f.querySelector(".play-label");
  const moves = () => document.getAnimations().filter(a => box.contains(a.effect.target));
  const all = [...box.querySelectorAll("*")];
  const shape = () => JSON.stringify(moves().map(a => [all.indexOf(a.effect.target), a.effect.getTiming().duration, a.effect.getTiming().delay, a.effect.getKeyframes()]).sort((a, b) => a[0] - b[0]));
  const first = shape(), count = moves().length;
  let back = true, same = true;
  for (let n = 0; n < 3; n++) {
    moves().forEach(a => { a.currentTime = 1500 });
    button.click();
    back = back && moves().length > 0 && moves().every(a => a.currentTime === 0);
    same = same && shape() === first;
  }
  return `${count > 0 && back && same ? "合格" : "不合格"}: 動き ${count} 本、3回とも 0 秒に戻る ${back}、2組が同じ ${same}`;
});
document.getElementById("result").textContent = lines.join("\\n");
</script>"""


def find_page(name):
    """章の番号（8・08・ch08）かパスから、ページのパスを返す。1つに決まらないときは ValueError。"""
    if m := re.fullmatch(r"(?:ch)?(\d{1,2})", name):
        found = list(pathlib.Path(ROOT, "chapters").glob(f"ch{int(m[1]):02d}-*.html"))
        if len(found) == 1:
            return str(found[0])
    elif os.path.isfile(name):
        return name
    raise ValueError(f"ページが見つからない: {name}（章の番号か、ページのパスを渡す）")


def compose(source, css, rule, at=(), only=(), press=False):
    """図だけのページを (HTML, 描く図の一覧) で返す。図の数が合わない、暗い表示の指定が無い、指定した図や動く図が無いときは ValueError。"""
    figures = re.findall(r"<figure\b[^>]*>.*?</figure>", source, flags=re.S)
    if not figures or len(figures) != source.count("<svg"):
        raise ValueError(f"図の数が合わない: figure {len(figures)}、svg {source.count('<svg')}")
    if DARK_RULE not in css:
        raise ValueError("style.css に暗い表示の指定が見つからない")
    if only:
        numbers = {m[1]: f for f in figures if (m := re.search(r"<figcaption[^>]*>\s*図((?:[A-Z]+\.)?\d+(?:[.-]\d+)?)", f))}
        if missing := [n for n in only if n not in numbers]:
            raise ValueError(f"図が無い: {missing}（ある図: {list(numbers)}）")
        figures = [numbers[n] for n in only]
    own = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", source, flags=re.S))
    # 最初から動く図も、--at が無ければ止めて描く
    figures = [re.sub(r'(<input class="play-switch"[^>]*?) checked', r"\1", f) for f in figures]
    if press:
        figures = [f.replace('<input class="play-switch"', '<input class="play-switch" checked') for f in figures if 'class="play-switch"' in f and REPLAY in f]
        if not figures:
            raise ValueError(f"「{REPLAY}」のボタンのある図が無い")
        css, own = css.replace(MOTION_RULE, ""), own.replace(MOTION_RULE, "")
        body = "".join(figures) + PRESS
    elif at:
        moving = [f for f in figures if 'class="play-switch"' in f]
        if not moving:
            raise ValueError("--at で止める図が無い")
        for value in re.findall(r"animation:([^;}]*)", own):
            if len(re.findall(r"(?<![\w.])-?[\d.]+m?s\b", value)) > 1:
                raise ValueError(f"animation: の中に開始のずれがあり、場面を正しく止められない。animation-delay に分ける: {value}")
        for selectors in re.findall(r"([^{}]+)\{[^{}]*animation-delay:[^{}]*\}", re.sub(r"/\*.*?\*/", "", own, flags=re.S)):
            for selector in map(str.strip, selectors.split(",")):
                if not selector.startswith(PLAYING + " ") or selector == PLAYING + " *":
                    raise ValueError(f"開始のずれのセレクタが弱く、場面を止める指定に負けて消える。{PLAYING} で始める: {selector}")
        own = own.replace(MOTION_RULE, "")  # OS の「動きを減らす」設定でも、場面を描けるようにする
        # 図が自分で決めた開始のずれは残し、場面の秒数だけ先へ進める
        own = re.sub(r"animation-delay:\s*(-?[\d.]+m?s)", r"animation-delay:calc(\1 - var(--scene))!important", own)
        own += f"\n{PLAYING} *{{animation-delay:calc(0s - var(--scene))!important;animation-play-state:paused!important}}"
        figures = [f.replace('<input class="play-switch"', '<input class="play-switch" checked') for f in moving]
        body = "".join(f'<div style="--scene:{t:g}s"><p>{t:g} 秒</p>{f}</div>' for t in at for f in figures)
        figures = figures * len(at)
    else:
        own += "\n.diagram *{animation:none!important}"  # 選んでいなくても動く図（「最初から見る」のボタン）も、止まった絵で描く
        body = "".join(figures)
    return (f'<!doctype html><html lang="ja"><meta charset="utf-8"><style>{css.replace(DARK_RULE, rule)}\n{own.replace(DARK_RULE, rule)}</style>'
            f'<body><main><div class="wrap"><section class="chapter-section">{body}</section></div></main></body></html>'), figures


def side_by_side(pages, height, width=WIDTH):
    """明るい表示と暗い表示のページを、左右に並べたページを返す。"""
    frames = "".join(f'<iframe src="{p}" style="border:0;flex:none;width:{width}px;height:{height}px"></iframe>' for p in pages)
    return f'<!doctype html><meta charset="utf-8"><body style="margin:0;display:flex">{frames}</body>'


def run_edge(profile, *rest):
    """画面を出さず、空のプロファイルで、外部への通信を止めて Edge を動かし、--dump-dom のときだけ標準出力を返す。時間切れなら空。"""
    try:
        done = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                               "--disable-background-networking", "--disable-sync", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
                               f"--user-data-dir={profile}", *rest],
                              timeout=25, stdout=subprocess.PIPE if "--dump-dom" in rest else subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return (done.stdout or b"").decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        print("時間切れ。このフォルダをプロファイルに使う Edge の処理が残っていないかを確かめる: " + profile)
        return ""


def self_test():
    css = "@media (prefers-color-scheme: dark){:root{--a:1}}"
    still = '<figure><svg viewBox="0 0 8 1"></svg><figcaption>図9-1 甲</figcaption></figure>'
    style = "<style>@media screen and (prefers-reduced-motion:no-preference){.own{animation:a 2s linear infinite}.play-switch:checked ~ .diagram .late{animation-delay:-.4s}}</style>"
    moving = style + '<figure><input class="play-switch" type="checkbox" checked><svg viewBox="0 0 8 1"></svg><figcaption>図9-10 乙</figcaption></figure>'
    page, figures = compose(still + moving, css, "all", [5.0, 7.5])
    alone = compose(still + moving, css, "not all", only=["9-1"])
    ok = {"ページの style を読む": ".own{animation:a 2s linear infinite}" in page, "選んだ状態にする": page.count('class="play-switch" checked') == 2,
          "場面の秒数": "--scene:5s" in page and "--scene:7.5s" in page, "図のずれを残す": "animation-delay:calc(-.4s - var(--scene))!important" in page,
          "止める": "animation-play-state:paused" in page, "暗い表示": "@media all{" in page, "動きを減らす設定を外す": "@media screen{.own" in page,
          "動く図だけ": len(figures) == 2 and "図9-1 " not in page, "番号で選ぶ": len(alone[1]) == 1 and "図9-1 " in alone[0] and "図9-10" not in alone[0],
          "明暗を並べる": re.findall(r'src="([^"]+)"', side_by_side(["a-light.html", "a-dark.html"], 9)) == ["a-light.html", "a-dark.html"],
          "--at が無ければ止める": "checked>" not in compose(moving, css, "not all")[0] and ".diagram *{animation:none!important}" in compose(moving, css, "not all")[0],
          "--at があれば止めない": "animation:none!important" not in page,
          "--press は押すスクリプトを入れて動かす": (lambda p: PRESS in p and 'class="play-switch" checked' in p and MOTION_RULE not in p)(compose(moving.replace("<svg", REPLAY + "<svg"), css, "all", press=True)[0]),
          "設定を残す": MOTION_RULE in compose(moving, css, "all")[0]}
    for name, args in {"svg の数": (still + "<svg>", css, "all"), "図が無い": ("<p>", css, "all"), "暗い指定が無い": (still, "", "all"), "動く図が無い": (still, css, "all", [1.0]),
                       "無い番号": (still, css, "all", (), ["9-2"]), "1行の中のずれ": (moving.replace("2s linear", "2s linear -.4s"), css, "all", [1.0]),
                       "ボタンの無い図を押す": (moving, css, "all", (), (), True),
                       "弱いセレクタのずれ": (moving.replace(PLAYING + " .late", ".late"), css, "all", [1.0]),
                       "並べた中の弱いセレクタ": (moving.replace(PLAYING + " .late", PLAYING + " .late,.late"), css, "all", [1.0])}.items():
        try:
            compose(*args)
            ok[name] = False
        except ValueError:
            ok[name] = True
    ok["章の番号でもパスでも同じページ"] = len({os.path.realpath(find_page(n)) for n in ("0", "00", "ch00", find_page("0"))}) == 1
    for name in ("99", "ch", "無い.html"):
        try:
            find_page(name)
            ok[f"無いページ {name}"] = False
        except ValueError:
            ok[f"無いページ {name}"] = True
    failed = [name for name, good in ok.items() if not good]
    print(f"自己点検: 失敗 {failed}" if failed else f"自己点検: 成功（{len(ok)} 項目）")
    sys.exit(1 if failed else 0)


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("page")
    parser.add_argument("out")
    parser.add_argument("--fig", type=lambda v: v.split(","), default=[])
    parser.add_argument("--at", type=lambda v: [float(t) for t in v.split(",")], default=[])
    parser.add_argument("--width", type=int, default=WIDTH)
    parser.add_argument("--press", action="store_true")
    args = parser.parse_args()
    if not 320 <= args.width <= 1600:
        sys.exit("--width は 320〜1600 にする")
    if args.press and (args.at or args.width != WIDTH):
        sys.exit("--press は、--at・--width と一緒に使わない")
    if any(not 0 <= t < 3600 for t in args.at):
        sys.exit("--at は 0 以上の秒数にする")
    if not os.path.exists(EDGE):
        sys.exit("Edge が無い: " + EDGE)
    try:
        page = find_page(args.page)
    except ValueError as e:
        sys.exit(str(e))
    out = os.path.abspath(args.out)
    if pathlib.Path(out).resolve().is_relative_to(pathlib.Path(ROOT).resolve()):
        sys.exit("出力フォルダは、リポジトリの外（一時フォルダ）にする")
    os.makedirs(out, exist_ok=True)
    with open(page, encoding="utf-8") as f:
        source = f.read()
    with open(os.path.join(ROOT, "assets", "style.css"), encoding="utf-8") as f:
        css = f.read()
    try:
        text, figures = compose(source, css, "all", args.at, args.fig, args.press)
    except ValueError as e:
        sys.exit(str(e))
    if args.press:
        name = pathlib.Path(page).stem + "-press"
        path = pathlib.Path(out, name + ".html")
        path.write_text(text, encoding="utf-8")
        found = re.search(r'<pre id="result">(.*?)</pre>', run_edge(os.path.join(out, "profile-" + name), "--dump-dom", path.as_uri()), flags=re.S)
        lines = found[1].split("\n") if found and found[1] else []
        print("\n".join(lines) or "結果が無い")
        sys.exit(0 if len(lines) == len(figures) and all(line.startswith("合格") for line in lines) else 1)
    height = 60
    for fig in figures:
        w, h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', fig).groups())
        height += int(h * max(650, args.width - 80) / w) + (190 if args.width >= WIDTH else 330)  # 説明文の分の余裕。図は 650px より縮まない（style.css）
    height += 50 * len(figures) if args.at else 0  # 場面の秒数の行
    stem = pathlib.Path(page).stem + "".join(f"-fig{n}" for n in args.fig) + ("-at" + "_".join(f"{t:g}" for t in args.at) if args.at else "") + (f"-w{args.width}" if args.width != WIDTH else "")
    pages = {f"{stem}-{theme}.html": compose(source, css, rule, args.at, args.fig)[0] for theme, rule in (("light", "not all"), ("dark", "all"))}
    pages[f"{stem}.html"] = side_by_side(list(pages), height, args.width)
    for name, text in pages.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(text)
    png = os.path.join(out, f"{stem}.png")
    if os.path.exists(png):
        os.remove(png)
    run_edge(os.path.join(out, f"profile-{stem}"), f"--window-size={args.width * 2},{height}", f"--screenshot={png}", pathlib.Path(out, f"{stem}.html").as_uri())
    if not os.path.exists(png):
        sys.exit(f"失敗: {png}")
    print(f"図 {len(figures)} 枚（左が明るい表示、右が暗い表示）: {png}")


if __name__ == "__main__":
    main()
