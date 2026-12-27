"""章の図（SVG）を、画面を出さない Edge で PNG にする。使い方: py -3.13 -I tools/render_figures.py <章.html> <出力フォルダ> [--at <秒>]

明るい表示と暗い表示の2枚を作る。普段のプロファイルは使わず、出力フォルダの中の空のプロファイルで動かす。
外部への通信は、名前の解決とプロキシを止めて防ぐ。出力フォルダは、リポジトリの外（一時フォルダ）にする。1章ずつ実行する。
確かめられるのは幅 880px の表示だけ（スマートフォンの幅は見ない）。
--at を付けると、「図を動かす」を選んだ状態にし、動き始めてからその秒数の場面で止めて描く（動きのなめらかさと、選ぶ操作は見ない）。
自己点検（ブラウザは起動しない）: py -3.13 -I tools/render_figures.py --self-test
"""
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


def compose(source, css, rule, at=None):
    """図だけのページを (HTML, 図の一覧) で返す。図の数が合わない、暗い表示の指定が無い、止める図が無いときは ValueError。"""
    figures = re.findall(r"<figure\b[^>]*>.*?</figure>", source, flags=re.S)
    if not figures or len(figures) != source.count("<svg"):
        raise ValueError(f"図の数が合わない: figure {len(figures)}、svg {source.count('<svg')}")
    if DARK_RULE not in css:
        raise ValueError("style.css に暗い表示の指定が見つからない")
    css += "\n" + "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", source, flags=re.S))
    body = "".join(figures)
    body = re.sub(r'(<input class="play-switch"[^>]*?) checked', r"\1", body)  # 最初から動く図も、--at が無ければ止めて描く
    if at is not None:
        body, n = re.subn(r'(<input class="play-switch")', r"\1 checked", body)
        if not n:
            raise ValueError("--at で止める図が無い")
        css = css.replace(MOTION_RULE, "")  # OS の「動きを減らす」設定でも、場面を描けるようにする
        css += f"\n.play-switch:checked ~ .diagram *{{animation-delay:-{at}s!important;animation-play-state:paused!important}}"
    return (f'<!doctype html><html lang="ja"><meta charset="utf-8"><style>{css.replace(DARK_RULE, rule)}</style>'
            f'<body><main><div class="wrap"><section class="chapter-section">{body}</section></div></main></body></html>'), figures


def self_test():
    css = "@media (prefers-color-scheme: dark){:root{--a:1}}"
    still = '<figure><svg viewBox="0 0 8 1"></svg></figure>'
    moving = '<style>@media screen and (prefers-reduced-motion:no-preference){.own{fill:red}}</style><figure><input class="play-switch" type="checkbox" checked><svg viewBox="0 0 8 1"></svg></figure>'
    page, figures = compose(moving, css, "all", 5.0)
    ok = [".own{fill:red}" in page, "play-switch\" checked" in page, "animation-delay:-5.0s" in page, "@media all{" in page, len(figures) == 1,
          "animation-play-state:paused" in page, "@media screen{.own" in page,
          "checked" not in compose(moving, css, "not all")[0], MOTION_RULE in compose(moving, css, "all")[0]]
    for args in ((still + "<svg>", css, "all"), ("<p>", css, "all"), (still, "", "all"), (still, css, "all", 1.0)):
        try:
            compose(*args)
            ok.append(False)
        except ValueError:
            ok.append(True)
    print("自己点検: 成功" if all(ok) else f"自己点検: 失敗 {ok}")
    sys.exit(0 if all(ok) else 1)


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    at = None
    if len(sys.argv) == 5 and sys.argv[3] == "--at" and re.fullmatch(r"\d+(\.\d+)?", sys.argv[4]):
        at = float(sys.argv[4])
    elif len(sys.argv) != 3:
        sys.exit(__doc__)
    if not os.path.exists(EDGE):
        sys.exit("Edge が無い: " + EDGE)
    page, out = sys.argv[1], os.path.abspath(sys.argv[2])
    if pathlib.Path(out).resolve().is_relative_to(pathlib.Path(ROOT).resolve()):
        sys.exit("出力フォルダは、リポジトリの外（一時フォルダ）にする")
    os.makedirs(out, exist_ok=True)
    with open(page, encoding="utf-8") as f:
        source = f.read()
    with open(os.path.join(ROOT, "assets", "style.css"), encoding="utf-8") as f:
        css = f.read()
    try:
        figures = compose(source, css, "all", at)[1]
    except ValueError as e:
        sys.exit(str(e))
    height = 60
    for fig in figures:
        w, h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', fig).groups())
        height += int(h * (WIDTH - 80) / w) + 190  # 説明文の分の余裕
    stem = pathlib.Path(page).stem + ("" if at is None else f"-at{at:g}")
    failed = 0
    for theme, rule in (("light", "not all"), ("dark", "all")):
        html_path = os.path.join(out, f"{stem}-{theme}.html")
        png = os.path.join(out, f"{stem}-{theme}.png")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(compose(source, css, rule, at)[0])
        if os.path.exists(png):
            os.remove(png)
        try:
            subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                        "--disable-background-networking", "--disable-sync", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
                        f"--user-data-dir={os.path.join(out, f'profile-{stem}-{theme}')}", f"--window-size={WIDTH},{height}",
                        f"--screenshot={png}", pathlib.Path(html_path).as_uri()],
                       timeout=25, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            print("時間切れ。このフォルダをプロファイルに使う Edge の処理が残っていないかを確かめる: " + out)
        if os.path.exists(png):
            print(f"図 {len(figures)} 枚: {png}")
        else:
            failed += 1
            print(f"失敗: {png}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
