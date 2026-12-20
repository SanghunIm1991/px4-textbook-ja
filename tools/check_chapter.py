"""章の HTML を点検する（読み取りだけ）。使い方: py -3.13 -I tools/check_chapter.py chapters/ch04-communication.html [...]

見るもの: 文字数、避ける語、px4-src に無い名前・出典のパス、切れたリンク、実在しない節への参照。
「要確認」は誤りとは限らない（MAVLink の規格の名前など、px4-src に無くて正しいものもある）。
指摘が 0 件でも、次は見ていない: 名前の意味・既定値・使い方、下線の無い名前、外部の URL が開けるか。
照合しなかった <code> は件数を表示する（--list を付けると中身も表示する）。
確かめ済みの名前は tools/known_names.txt に章ごとに書く。その章では件数だけを表示する。
--draft      執筆の時点の上限（レビューの反映で増える分を残した字数）で見る
--self-test  わざと誤りを入れた章で、誤りを見つけること、正しいものを指摘しないことを確かめる
"""
import glob
import html
import os
import posixpath
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "px4-src")
KNOWN = os.path.join(ROOT, "tools", "known_names.txt")
BODY_MAX = 24000
DRAFT_MAX = 22000
AVOID = ["飛行コントローラ", "ユーザー", "Claude", "貼ってほしい", "教えてほしい", "確かめられなかった", "確認できなかった"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def visible(text):
    """タグと空白を除いた文字列を返す。"""
    return re.sub(r"\s", "", html.unescape(re.sub(r"<[^>]+>", "", text)))


def git_files(folder, *options):
    out = subprocess.run(["git", "-C", folder, "ls-files", "-z", *options], capture_output=True, check=True)
    return set(out.stdout.decode("utf-8").split("\0")) - {""}


def with_folders(files):
    """ファイルの一覧に、途中のフォルダを足す。"""
    return files | {f[:i] for f in files for i, c in enumerate(f) if c == "/"}


def missing_names(names):
    """px4-src に語として現れない名前を返す。名前の * は任意の語、MAV_n_ の n は番号とみなす。

    廃止された名前を「在る」と数えないように、リリースノートと移行用のスクリプトは除く。
    """
    if not names:
        return []
    pattern = {n: n.replace("_n_", "_0_").replace("*", "[A-Z0-9_]+") for n in sorted(names)}
    out = subprocess.run(
        ["git", "-C", SRC, "grep", "-I", "-h", "-o", "-w", "-E", "-f", "-",
         "--", ".", ":!docs/ko", ":!docs/uk", ":!docs/zh", ":!docs/en/releases",
         ":!Tools/migrate_param_file.py", ":!Tools/test_migrate_param_file.py"],
        input="\n".join(pattern.values()).encode(), capture_output=True)
    if out.returncode not in (0, 1):
        sys.exit("git grep が失敗した: " + out.stderr.decode("utf-8", "replace"))
    found = set(out.stdout.decode("utf-8", "replace").split("\n"))
    return [n for n, p in pattern.items() if p not in found and not any(re.fullmatch(p, f) for f in found)]


def known_names(lines):
    """確かめ済みの名前を、{章の番号: {名前, ...}} で返す。"""
    known = {}
    for i, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = re.fullmatch(r"ch(\d+) (\S+) (\S.*)", line)
        if not m:
            sys.exit(f"known_names.txt の {i}行が「章 名前 理由」の形でない: {line}")
        known.setdefault(int(m.group(1)), set()).add(m.group(2))
    return known


def section_ids(number):
    files = glob.glob(os.path.join(ROOT, "chapters", f"ch{number:02d}-*.html"))
    if len(files) > 1:
        sys.exit(f"第{number}章のファイルが複数ある: {files}")
    return set(re.findall(r'id="(s[\d-]+)"', read(files[0]))) if files else None


def check(path, src_files, own_files, known, show_list=False, body_max=BODY_MAX):
    """点検の結果を表示し、指摘の一覧を返す。"""
    raw = read(path)
    num = int(re.search(r"ch(\d+)-", os.path.basename(path)).group(1))
    text = re.sub(r"<head>.*?</head>|<svg.*?</svg>|<footer.*?</footer>", "", raw, flags=re.S)
    body = re.sub(r'<section[^>]*aria-labelledby="(?:glossary|sources)".*?</section>|<nav.*?</nav>', "", text, flags=re.S)
    size = len(visible(body))
    notes = []
    if size > body_max:
        notes.append(f"本文が上限 {body_max} 字を超えている")

    no_footer = re.sub(r"<footer.*?</footer>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    for i, line in enumerate(no_footer.split("\n"), 1):
        notes += [f"{i}行: 避ける語「{w}」" for w in AVOID if w in line]

    names, skipped = set(), set()
    labels = [t for svg in re.findall(r"<svg.*?</svg>", raw, flags=re.S) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, flags=re.S)]
    for kind, code in [("code", c) for c in re.findall(r"<code>(.*?)</code>", raw, flags=re.S)] + [("svg", t) for t in labels]:
        code = html.unescape(re.sub(r"<[^>]+>", "", code))
        found = set(re.findall(r"(?<![\w*])[A-Z][A-Z0-9]*(?:_(?:[A-Z0-9]+\*?|\*|n(?=_)))+(?![\w*])", code))
        found |= set(re.findall(r"(?<!\w)[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?!\w)", code, flags=re.A))
        names |= found
        if not found and kind == "code":
            skipped.add(code.strip())
    missing, confirmed = missing_names(names), known.get(num, set())
    notes += [f"要確認: px4-src に無い名前 {n}" for n in missing if n not in confirmed]
    notes += [f"known_names.txt の ch{num:02d} {n} は要らない（章に無いか、px4-src に在る）" for n in sorted(confirmed - set(missing))]

    for p in sorted(set(re.findall(r"PX4-Autopilot/(?:blob|tree)/v1\.18\.0/([^\"#]+)", raw))):
        if p.rstrip("/") not in src_files:
            notes.append(f"出典のパスが無い: {p}")
    for p in sorted(set(re.findall(r"docs\.px4\.io/v1\.18/en/([^\"#]*)", raw))):
        if m := re.fullmatch(r"msg_docs/(\w+?)(?:\.html)?", p):  # msg の一覧のページは、ビルドで .msg から作られる
            if not glob.glob(os.path.join(SRC, "msg", "**", m.group(1) + ".msg"), recursive=True):
                notes.append(f"出典のメッセージが無い: {p}")
            continue
        if not p:  # 文書の最初のページ
            continue
        base = "docs/en/" + p.rstrip("/").removesuffix(".html")
        if base + ".md" not in src_files and base + "/index.md" not in src_files:
            notes.append(f"出典の文書が無い: {p}")

    ids = set(re.findall(r'id="([^"]+)"', raw))
    for href in sorted(set(re.findall(r'href="([^"]+)"', raw))):
        if href.startswith("#"):
            if href[1:] not in ids:
                notes.append(f"章の中のリンク切れ: {href}")
        elif not re.match(r"https?:", href) and posixpath.normpath("chapters/" + href.split("#")[0]) not in own_files:
            notes.append(f"相対リンクの先が無い: {href}")

    cache = {num: {i for i in ids if re.fullmatch(r"s[\d-]+", i)}}
    plain = html.unescape(re.sub(r"<[^>]+>", "", text))
    for m in re.finditer(r"(?:第(\d+)章(?:（[^）]*）)?の)?(?:第)?(\d+)(?:-(\d+))?節", plain):
        ch = int(m.group(1)) if m.group(1) else num
        cache.setdefault(ch, section_ids(ch))
        target = f"s{m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else "")
        if cache[ch] is None:
            notes.append(f"まだ無い章の節への参照: {m.group()}")
        elif target not in cache[ch]:
            notes.append(f"要確認: 節が無い {m.group()}（「{plain[max(0, m.start() - 12):m.end()].strip()}」）")

    print(f"== {os.path.basename(path)}: 本文 {size} 字（用語集・出典を除く）、照合した名前 {len(names)}、照合しなかった code {len(skipped)}、確かめ済みの名前 {len(confirmed & set(missing))}")
    if show_list:
        print("  照合しなかった: " + " | ".join(sorted(skipped)))
    notes = list(dict.fromkeys(notes))
    for n in notes:
        print("  " + n)
    print(f"  指摘 {len(notes)} 件")
    return notes


def body_limit(options):
    return DRAFT_MAX if "--draft" in options else BODY_MAX


def self_test(src_files, own_files):
    page = """<html><head></head><body><h2 id="s1">1. 例</h2>
<p>ユーザー <code>ZZZ_NO_SUCH</code> <code>ZZZ_KNOWN</code> <code>SYS_AUTOSTART</code> <code>zzz_no_topic</code> <code>sensor_gyro</code>
<code>ZZZ_NO*_STAR</code> <code>CAL_GYRO*_PRIO</code> <code>EKF2_EN_BOOT</code> <svg><text>ZZZ_IN_SVG</text></svg> 1節 9-9節 第98章の1節</p>
<a href="#none"></a><a href="#s1"></a><a href="no-such.html"></a><a href="../index.html"></a>
<a href="https://github.com/PX4/PX4-Autopilot/blob/v1.18.0/no/such.c"></a><a href="https://github.com/PX4/PX4-Autopilot/blob/v1.18.0/LICENSE"></a>
<a href="https://docs.px4.io/v1.18/en/no/such"></a><a href="https://docs.px4.io/v1.18/en/msg_docs/NoSuchMsg"></a>
</body></html>"""
    expect = ["本文が上限 10 字", "避ける語「ユーザー」", "無い名前 ZZZ_NO_SUCH", "ZZZ_STALE は要らない", "無い名前 zzz_no_topic", "無い名前 ZZZ_NO*_STAR",
              "無い名前 EKF2_EN_BOOT", "無い名前 ZZZ_IN_SVG", "出典のパスが無い: no/such.c",
              "出典の文書が無い: no/such", "出典のメッセージが無い: msg_docs/NoSuchMsg", "章の中のリンク切れ: #none",
              "相対リンクの先が無い: no-such.html", "節が無い 9-9節", "まだ無い章の節への参照: 第98章の1節"]
    known = known_names(["# 注釈", "", "ch99 ZZZ_KNOWN 例", "ch99 ZZZ_STALE 例", "ch98 ZZZ_NO_SUCH ほかの章の登録は効かない"])
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "ch99-test.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        notes = check(path, src_files, own_files, known, body_max=10)
    missed = [e for e in expect if not any(e in n for n in notes)]
    extra = [n for n in notes if not any(e in n for e in expect)]
    if (body_limit({"--draft"}), body_limit(set())) != (22000, 24000):
        missed.append("--draft で上限が変わる")
    try:
        known_names(["ch99 ZZZ_NO_REASON"])
        missed.append("理由の無い行で止まる")
    except SystemExit:
        pass
    if missed or extra:
        sys.exit(f"自己点検: 失敗。見つけられなかった: {missed}、誤って指摘した: {extra}")
    print(f"自己点検: 成功（{len(expect)} 種類の誤りを見つけ、ほかは指摘しない。壊れた一覧で止まる）")


if __name__ == "__main__":
    options = {a for a in sys.argv[1:] if a.startswith("--")}
    targets = [a for a in sys.argv[1:] if a not in options]
    if options - {"--list", "--draft", "--self-test"} or bool(targets) == ("--self-test" in options):
        sys.exit(__doc__)
    if not os.path.isdir(SRC):
        sys.exit("px4-src が無い。docs/workflow.md の「手元のソース」を見る")
    # 大文字と小文字の違いも見つけるため、実在は Git の一覧と文字どおりに照らす
    sources = with_folders(git_files(SRC))
    own = with_folders(git_files(ROOT, "-co", "--exclude-standard"))
    if "--self-test" in options:
        self_test(sources, own)
    else:
        known = known_names(read(KNOWN).splitlines())
        for target in targets:
            check(target, sources, own, known, "--list" in options, body_limit(options))
