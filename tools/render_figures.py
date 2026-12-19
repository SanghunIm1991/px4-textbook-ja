"""章の図（SVG）を、画面を出さない Edge で PNG にする。使い方: py -3.13 -I tools/render_figures.py <章.html> <出力フォルダ>

明るい表示と暗い表示の2枚を作る。普段のプロファイルは使わず、出力フォルダの中の空のプロファイルで動かす。
外部への通信は、名前の解決とプロキシを止めて防ぐ。出力フォルダは、リポジトリの外（一時フォルダ）にする。1章ずつ実行する。
確かめられるのは幅 880px の表示だけ（スマートフォンの幅は見ない）。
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


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if not os.path.exists(EDGE):
        sys.exit("Edge が無い: " + EDGE)
    page, out = sys.argv[1], os.path.abspath(sys.argv[2])
    if pathlib.Path(out).resolve().is_relative_to(pathlib.Path(ROOT).resolve()):
        sys.exit("出力フォルダは、リポジトリの外（一時フォルダ）にする")
    os.makedirs(out, exist_ok=True)
    with open(page, encoding="utf-8") as f:
        source = f.read()
    figures = re.findall(r"<figure\b[^>]*>.*?</figure>", source, flags=re.S)
    if not figures or len(figures) != source.count("<svg"):
        sys.exit(f"図の数が合わない: figure {len(figures)}、svg {source.count('<svg')}")
    with open(os.path.join(ROOT, "assets", "style.css"), encoding="utf-8") as f:
        css = f.read()
    height = 60
    for fig in figures:
        w, h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', fig).groups())
        height += int(h * (WIDTH - 80) / w) + 190  # 説明文の分の余裕
    stem = pathlib.Path(page).stem
    dark_rule = "(prefers-color-scheme: dark)"
    if dark_rule not in css:
        sys.exit("style.css に暗い表示の指定が見つからない")
    failed = 0
    for theme, rule in (("light", "not all"), ("dark", "all")):
        html_path = os.path.join(out, f"{stem}-{theme}.html")
        png = os.path.join(out, f"{stem}-{theme}.png")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(f'<!doctype html><html lang="ja"><meta charset="utf-8"><style>{css.replace(dark_rule, rule)}</style>'
                    f'<body><main><div class="wrap"><section class="chapter-section">{"".join(figures)}</section></div></main></body></html>')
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
