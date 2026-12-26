"""執筆とレビューの依頼文を、ひな形と章の設計から作る。使い方: py -3.13 -I tools/build_request.py <write|review> <章の番号>

読むもの: docs/prompts/ のひな形、CLAUDE.md の章立ての表（ファイル名と題）、work/design_chNN.md。
設計の最後に「## 依頼文に入れる値」の見出しを置き、次の4行を書く（この見出しより前が、依頼文に入る設計になる）。
  - 前提: 第4章、第5章        - クラス: 触れるクラスの名前か、設計の中の見出しの名前
  - 略語: 新しく説明する略語と、説明する節（無ければ「なし」と、説明済みの語）
  - 外部: 読んでよいと承認を得た URL（無ければ「なし」）
review では、レビュー役に渡す「自信が低い点・解釈」の一覧を work/points_chNN.md から読む。
書くもの: write は work/request_chNN.md。review は2つで、先に渡す work/review_first_chNN.md（通読だけ）と、
通読の返答のあとに同じレビュー役へ渡す work/review_request_chNN.md。値が足りない・【 】が残るときは、書かずに止まる。
--self-test  作り物の設計で、両方の依頼文ができることと、値の抜けで止まることを確かめる
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADING = "## 依頼文に入れる値"
PARTS = [(6, "第1部 基礎"), (13, "第2部 コンポーネントの特集"), (15, "第3部 実践")]
PREVIOUS = {15: ("flight-law.html", "間章. 飛ばす前に確かめる法律")}  # 前が番号の無い間章のとき、そのファイルと題（connect_chapter.py の PREVIOUS とそろえる）


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def values(design):
    """設計を (依頼文に入る設計, 値の辞書) に分ける。"""
    if design.count(HEADING) != 1:
        raise ValueError(f"設計に「{HEADING}」の見出しが {design.count(HEADING)} か所")
    body, tail = design.split(HEADING)
    found = dict(re.findall(r"^- (前提|クラス|略語|外部): *(\S.*)$", tail, flags=re.M))
    if lack := [k for k in ("前提", "クラス", "略語", "外部") if k not in found]:
        raise ValueError(f"設計の「{HEADING}」に無い値: {lack}")
    return body.strip(), found


def build(kind, number, design, points):
    chapters = {int(n): (f, t.strip()) for f, n, t in re.findall(r"^\| (ch\d+-\S+\.html) \| (\d+)\. (.+?) \|$", read("CLAUDE.md"), flags=re.M)}
    if number not in chapters or number == 0:
        raise ValueError(f"CLAUDE.md の章立ての表から、第{number}章を作れない")
    file, title = chapters[number]
    body, own = values(design)
    after = chapters.get(number + 1)
    back = PREVIOUS.get(number) or (chapters[number - 1][0], f"{number - 1}. {chapters[number - 1][1]}")
    none = own["外部"].startswith("なし")
    fill = {
        "N": str(number), "NN": f"{number:02d}", "ファイル": file, "題": title,
        "部": next(name for last, name in PARTS if number <= last),
        "直前の章": chapters[number - 1][0], "前のファイル": back[0], "前へ": f"← {back[1]}",
        "次へ": f'<span class="next">次: 第{number + 1}章 {after[1]}（作成中）</span>' if after else '<span class="next">次: なし</span>',
        "設計": body, "前提": own["前提"], "クラス": own["クラス"], "略語": own["略語"],
    }
    if kind == "write":
        fill["外部"] = ("外部のページは読まない。px4-src に無いことは書かず、要ると思ったら報告に挙げる。" if none else
                      f"px4-src に無いことは、{own['外部']} だけを読んで確かめてよい。読んだページと取得したファイルは、すべて報告に書く。")
    else:
        fill["外部"] = ("外部のページは読まない。px4-src で確かめられないことは「確かめられない」と返答に書く。" if none else
                      f"px4-src に無いことは、{own['外部']} だけで確かめてよい。読んだページは返答に書く。")
        fill["一覧"] = "\n" + points.strip("\n")
        if not points.strip():
            raise ValueError("レビュー役に渡す一覧が空")
    template = read("docs", "prompts", f"{kind}-chapter.md").split("\n---\n", 1)[1].lstrip()
    unknown = sorted(set(re.findall(r"【([^】]*)】", template)) - set(fill))
    if unknown:
        raise ValueError(f"ひな形に、値の決まっていない【 】がある: {unknown}")
    return re.sub(r"【([^】]*)】", lambda m: fill[m.group(1)], template)  # 1回で置き換えるので、設計の中の【 】には触れない


def stages(text):
    """レビューの依頼文を、ひな形の区切りの線で (通読, 点検) に分ける。通読の側に、決まりとソースの場所を見せない。"""
    parts = text.split("\n---\n")
    if len(parts) != 2:
        raise ValueError(f"レビューのひな形の、2つの依頼を分ける線が {len(parts) - 1} 本（1本にする）")
    first, second = (part.strip() + "\n" for part in parts)
    if shown := [w for w in ("px4-src", "writing-rules", "CLAUDE.md", "points_ch", "claims_ch") if w in first]:
        raise ValueError(f"通読の依頼に、決まりやソースの場所が見えている: {shown}")
    return first, second


def self_test():
    tail = f"\n{HEADING}\n- 前提: 第4章\n- クラス: Logger\n- 略語: なし\n- 外部: なし\n"
    text = build("write", 13, "章の目的: 甲【乙】" + tail, "")
    assert "章の目的: 甲【乙】" in text and "第13章「特集: 通信とログ」" in text and "ch12-outputs.html" in text and "第14章 テストと検証（作成中）" in text
    assert '<a class="prev" href="ch12-outputs.html">← 12. ' in text
    last = build("write", 15, "甲" + tail, "")
    assert "次: なし" in last and '<a class="prev" href="flight-law.html">← 間章. ' in last and "chapters\\ch14-testing.html" in last
    assert "https://example.com/ だけで" in build("review", 13, "甲" + tail.replace("外部: なし", "外部: https://example.com/"), "a. 点")
    first, second = stages(build("review", 13, "甲" + tail, "a. 点"))
    assert "ch13-" in first and "a. 点" not in first and "a. 点" in second and "px4-src" in second
    for broken in ("甲", "甲\n---\n乙\n---\n丙", "px4-src を読む\n---\n乙"):
        try:
            stages(broken)
        except ValueError:
            continue
        raise AssertionError(f"分け方の誤りで止まらない: {broken}")
    for kind, number, design, points in [("write", 13, "甲", ""), ("write", 13, "甲" + tail.replace("- 略語: なし\n", ""), ""),
                                         ("write", 99, "甲" + tail, ""), ("review", 13, "甲" + tail, "")]:
        try:
            build(kind, number, design, points)
        except ValueError:
            continue
        raise AssertionError(f"止まらない: {kind} {number}")
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) != 3 or sys.argv[1] not in ("write", "review") or not sys.argv[2].isdigit():
        sys.exit(__doc__)
    kind, number = sys.argv[1], int(sys.argv[2])
    try:
        text = build(kind, number, read("work", f"design_ch{number:02d}.md"), read("work", f"points_ch{number:02d}.md") if kind == "review" else "")
        files = {"request": text} if kind == "write" else dict(zip(("review_first", "review_request"), stages(text)))
    except (ValueError, FileNotFoundError) as e:
        sys.exit(f"書いていない: {e}")
    for name, part in files.items():
        out = os.path.join("work", f"{name}_ch{number:02d}.md")
        with open(os.path.join(ROOT, out), "w", encoding="utf-8", newline="\n") as f:
            f.write(part)
        print(f"{out}（{len(part)} 字）")


if __name__ == "__main__":
    main()
