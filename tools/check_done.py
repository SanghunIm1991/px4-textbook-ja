"""章の仕上げの抜けを、コミットの前に確かめる。使い方: py -3.13 -I tools/check_done.py <章の番号>

見るもの（docs/workflow.md の手順5〜7のうち、機械で判定できるものだけ）:
  申し送りの状態、使った量の実績の行、QA表のレビューの記録、使い終わった控え、目次からのリンク、
  略語集の候補に判断の付いていない語、正式名称の説明の重なり。
抜けがあれば1行ずつ出して終了コード 1。書いてあるかだけを見るので、中身の正しさは読んで確かめる。間章と付録は対象外。
--self-test  作り物の記録で、抜けを1つずつ見つけることを確かめる
"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def missing(number, docs, abbr, expand):
    """抜けの一覧を返す。docs は {名前: 中身}、abbr と expand は check_chapter.py の出力。"""
    name, key, out = f"第{number}章", f"ch{number:02d}", []

    def rows(text, pattern):
        return re.findall(pattern, text, flags=re.M)

    if not rows(docs["handoff"], rf"^- {name}(?!\d).*反映後の点検済み.*$"):
        out.append(f"docs/handoff.md の「状態」に、{name}の「反映後の点検済み」が無い（手順5）")
    if not rows(docs["workflow"], rf"^\| {name} \|(?:[^|\n]+\|){{4}}\s*$"):
        out.append(f"docs/workflow.md の「使う量の目安」に、{name}の実績の行が無い")
    if not rows(docs["qa"], rf"^\|(?=.*{name})(?=.*独立レビュー).*(?:高|中|低)\s*\d.*$"):
        out.append(f"docs/qa_log.md に、{name}の独立レビューの件数と扱いの行が無い（手順7）")
    if rows(docs["carryover"], rf"^## {name}へ"):
        out.append(f"docs/carryover.md に、{name}へ移す題材が残っている（使ったら消し、使わなかった理由を QA表に書く）")
    if not re.search(rf'href="chapters/{key}-[^"]+\.html"', docs["index"]):
        out.append(f"index.html の目次から、{name}へのリンクが無い（手順6）")
    words = rows(abbr, rf"^略語集に無い語（候補）: (.+?)（{key}-")
    if words:
        out.append(f"略語集の候補に、判断の付いていない語がある（載せるか、tools/not_abbr.txt に理由を書く）: {'、'.join(words)}")
    twice = [line for line in expand.splitlines() if key + "-" in line and not re.search(r": 1か所", line)]
    out += [f"同じ正式名称を2か所以上で説明している: {line}" for line in twice]
    return out


def run(option):
    done = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "check_chapter.py"), option],
                          capture_output=True, encoding="utf-8", cwd=ROOT)
    if "Traceback" in done.stderr or not done.stdout.strip():
        sys.exit(f"動いていない: check_chapter.py {option}\n{done.stderr}")
    return done.stdout


def self_test():
    docs = {"handoff": "- 第15章（題）: 反映後の点検済み（`--seams` 1か所）", "workflow": "| 第15章 | 1万 | 1万 | 1万 | 約3万・9分 |",
            "qa": "| 日付 | 内容 | 第15章の独立レビュー（高1・中2）の反映 | 採った |", "carryover": "## 関係する章へ: 甲",
            "index": '<a href="chapters/ch15-x.html">'}
    abbr, expand = "略語集に無い語（候補）: AB（ch14-x.html）\n", "CI: 1か所 ch15-x.html#s1 甲\nDDS: 2か所 ch01-x.html、ch04-x.html\n"
    assert missing(15, docs, abbr, expand) == []
    for key, text in [("handoff", "- 第15章: 執筆中"), ("workflow", "| 第14章 | 1 | 1 | 1 | 1 |"), ("qa", "| 日付 | 内容 | 第15章を始める | はい |"),
                      ("carryover", "## 第15章へ: 甲"), ("index", "15. 題（作成中）")]:
        assert len(missing(15, {**docs, key: text}, abbr, expand)) == 1, key
    assert len(missing(15, docs, abbr.replace("ch14", "ch15"), expand)) == 1
    assert len(missing(15, docs, abbr, expand.replace("ch04", "ch15"))) == 1
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit(__doc__)
    docs = {}
    for key, path in {"handoff": "docs/handoff.md", "workflow": "docs/workflow.md", "qa": "docs/qa_log.md", "index": "index.html"}.items():
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            docs[key] = f.read()
    path = os.path.join(ROOT, "docs", "carryover.md")  # 控えを使い切ったら、ファイルごと無くてよい
    docs["carryover"] = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    found = missing(int(sys.argv[1]), docs, run("--abbr"), run("--expand"))
    print("\n".join(found + [f"抜け {len(found)} 件"]))
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
