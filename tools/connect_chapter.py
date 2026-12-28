"""書き終えた章を、公開するページにつなぐ。使い方: py -3.13 -I tools/connect_chapter.py <章の番号> [--write]

直すのは4か所だけ: index.html の目次、前の章の「次へ」、README.md の「公開の状況」、第0章の「いま読めるのは」の文。
1か所でも決まった形で見つからなければ、何も書き込まない。--write が無ければ、直す前と後を表示するだけ。
記録（docs/handoff.md、docs/qa_log.md）は直さない。点検が全部終わってから、手で書く。
--self-test  作り物のページで、4か所が直ること、形が崩れていたら書き込まないことを確かめる
"""
import glob
import os
import re
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPENDIX = "付録の略語集"
README_TEXT = {
    14: f"第1部（第0〜6章、基礎）と、第2部（第7〜14章、コンポーネントの特集）と、{APPENDIX}、Tips集を公開しています。第3部（第15・16章、実践）は作成中です。",
    15: f"第1部（第0〜6章、基礎）と、第2部（第7〜14章、コンポーネントの特集）と、第3部（第15・16章、実践）の第15章と、{APPENDIX}、Tips集を公開しています。第16章は作成中です。",
    16: f"本編の第0〜16章と、実機編の「飛ばす前に確かめる法律」、{APPENDIX}、Tips集を公開しています。",
}
CH00_TEXT = {
    14: f"いま読めるのは、第1部（第0〜6章）と第2部（第7〜14章）、{APPENDIX}と Tips集です。残りの章は作成中です。",
    15: f"いま読めるのは、第1部（第0〜6章）と第2部（第7〜14章）、第15章、{APPENDIX}と Tips集です。第16章は作成中です。",
    16: f"すべての章と、{APPENDIX}、Tips集を読めます。",
}


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def chapter_file(root, number):
    found = glob.glob(os.path.join(root, "chapters", f"ch{number:02d}-*.html"))
    if len(found) != 1:
        raise ValueError(f"第{number}章のファイルが {len(found)} 個")
    return os.path.basename(found[0])


def plan(root, number):
    """[(パス, 前の文, 後の文)] を返す。形が違えば ValueError。"""
    if number not in README_TEXT:
        raise ValueError(f"第{number}章の「公開の状況」の文が決まっていない（README_TEXT と CH00_TEXT に足す）")
    here, before = chapter_file(root, number), chapter_file(root, number - 1)
    index = os.path.join(root, "index.html")
    m = re.search(rf'<li><span class="ch-title">({number}\. [^<]+)<span class="status-draft">作成中</span></span>', read(index))
    if not m:
        raise ValueError(f"index.html に、作成中の第{number}章の行が無い（つなぎ済みか、形が違う）")
    title = m.group(1)
    rules = [
        (index, re.escape(m.group()), f'<li><a class="ch-title" href="chapters/{here}">{title}</a>'),
        (os.path.join(root, "chapters", before), rf'<span class="next">次: 第{number}章 [^<]*（作成中）</span>', f'<a class="next" href="{here}">{title} →</a>'),
        (os.path.join(root, "README.md"), r"第1部（第0〜6章、基礎）と、[^\r\n]*作成中です。", README_TEXT[number]),
        (os.path.join(root, "chapters", chapter_file(root, 0)), r"いま読めるのは、[^\r\n]*?作成中です。", CH00_TEXT[number]),
    ]
    changes = []
    for path, pattern, after in rules:
        found = re.findall(pattern, read(path))
        if len(found) != 1:
            raise ValueError(f"{os.path.relpath(path, root)}: 直す文が {len(found)} か所")
        changes.append((path, found[0], after))
    if f'<a class="prev" href="{before}">' not in read(os.path.join(root, "chapters", here)):
        raise ValueError(f"{here} の「前へ」が {before} を指していない")
    return changes


def write(changes):
    for path, before, after in changes:
        text = read(path)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace(before, after))


def self_test():
    pages = {
        "index.html": '<li><span class="ch-title">14. 甲<span class="status-draft">作成中</span></span></li>',
        "README.md": "## 公開の状況\r\n\r\n第1部（第0〜6章、基礎）と、第2部の第7〜13章を公開しています。残りは作成中です。\r\n",
        "chapters/ch00-a.html": "<p>いま読めるのは、第1部です。残りの章は作成中です。公開の状況は目次で。</p>",
        "chapters/ch13-b.html": '<span class="next">次: 第14章 甲（作成中）</span>',
        "chapters/ch14-c.html": '<a class="prev" href="ch13-b.html">',
    }
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(os.path.join(root, "chapters"))
        for name, text in pages.items():
            with open(os.path.join(root, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
        write(plan(root, 14))
        got = {name: read(os.path.join(root, name)) for name in pages}
        assert got["index.html"] == '<li><a class="ch-title" href="chapters/ch14-c.html">14. 甲</a></li>', got["index.html"]
        assert got["chapters/ch13-b.html"] == '<a class="next" href="ch14-c.html">14. 甲 →</a>', got["chapters/ch13-b.html"]
        assert got["README.md"] == f"## 公開の状況\r\n\r\n{README_TEXT[14]}\r\n", got["README.md"]
        assert got["chapters/ch00-a.html"] == f"<p>{CH00_TEXT[14]}公開の状況は目次で。</p>", got["chapters/ch00-a.html"]
        for number in (13, 14, 15):  # 文が決まっていない、つなぎ済み、ファイルが無い
            try:
                plan(root, number)
            except ValueError:
                continue
            raise AssertionError(f"第{number}章で止まらない")
    pages = {
        "index.html": '<li><span class="ch-title">16. 甲<span class="status-draft">作成中</span></span></li>',
        "README.md": README_TEXT[15],
        "chapters/ch00-a.html": CH00_TEXT[15],
        "chapters/ch15-b.html": '<span class="next">次: 第16章 甲（作成中）</span>',
        "chapters/ch16-c.html": '<a class="prev" href="ch15-b.html">',
    }
    with tempfile.TemporaryDirectory() as root:  # 本編の最後の章
        os.mkdir(os.path.join(root, "chapters"))
        for name, text in pages.items():
            with open(os.path.join(root, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
        write(plan(root, 16))
        assert read(os.path.join(root, "chapters/ch15-b.html")) == '<a class="next" href="ch16-c.html">16. 甲 →</a>'
        assert read(os.path.join(root, "README.md")) == README_TEXT[16]
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    args = [a for a in sys.argv[1:] if a != "--write"]
    if len(args) != 1 or not args[0].isdigit():
        sys.exit(__doc__)
    try:
        changes = plan(ROOT, int(args[0]))
    except ValueError as e:
        sys.exit(f"何も書き込んでいない: {e}")
    for path, before, after in changes:
        print(f"{os.path.relpath(path, ROOT)}\n  前: {before}\n  後: {after}")
    if "--write" in sys.argv:
        write(changes)
        print("書き込んだ（記録は、点検が全部終わってから手で書く）")


if __name__ == "__main__":
    main()
