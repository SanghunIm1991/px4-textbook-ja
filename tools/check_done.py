"""章の仕上げの抜けを、コミットの前に確かめる。使い方: py -3.13 -I tools/check_done.py <章の番号>

見るもの（docs/workflow.md の手順5〜7のうち、機械で判定できるものだけ）:
  申し送りの状態、使った量の実績の行、QA表（docs/qa_archive/ に移した行を含む）のレビューの記録、使い終わった控え、目次からのリンク、
  略語集の候補に判断の付いていない語、正式名称の説明の重なり（そのままでよいものは、理由を付けて tools/expand_ok.txt に書く）。
目次から公開済みの章（最後にコミットした index.html にリンクがある）を直すときは、書いたときの記録である、申し送りの状態と実績の行は見ない。
抜けがあれば1行ずつ出して終了コード 1。書いてあるかだけを見るので、中身の正しさは読んで確かめる。間章と付録は対象外。
--self-test  作り物の記録で、抜けを1つずつ見つけることを確かめる
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def qa_text(root):
    """今の QA表と、切り離した古い行をつないで返す。"""
    paths = sorted(glob.glob(os.path.join(root, "docs", "qa_archive", "*.md"))) + [os.path.join(root, "docs", "qa_log.md")]
    return "\n".join(open(path, encoding="utf-8").read() for path in paths)


def linked(number, index):
    return bool(re.search(rf'href="chapters/ch{number:02d}-[^"]+\.html"', index))


def allowed(lines):
    """expand_ok.txt を {語: 章の集まり} にする。書式が違えば ValueError（黙って許さない）。"""
    found = {}
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        m = re.fullmatch(r"(\S+)((?: ch\d\d)+)  # \S.*", line.strip())
        if not m or m[1] in found:
            raise ValueError(f"expand_ok.txt の書式が違うか、語が重なっている: {line.strip()}")
        found[m[1]] = set(m[2].split())
    return found


def missing(number, docs, abbr, expand, published=False, ok=None):
    """抜けの一覧を返す。docs は {名前: 中身}、abbr と expand は check_chapter.py の出力。"""
    name, key, out = f"第{number}章", f"ch{number:02d}", []

    def rows(text, pattern):
        return re.findall(pattern, text, flags=re.M)

    if not published and not rows(docs["handoff"], rf"^- {name}(?!\d).*反映後の点検済み.*$"):
        out.append(f"docs/handoff.md の「状態」に、{name}の「反映後の点検済み」が無い（手順5）")
    if not published and not rows(docs["workflow"], rf"^\| {name} \|(?:[^|\n]+\|){{4}}\s*$"):
        out.append(f"docs/workflow.md の「使う量の目安」に、{name}の実績の行が無い")
    if not rows(docs["qa"], rf"^\|(?=.*{name})(?=.*独立レビュー).*(?:高|中|低)\s*\d.*$"):
        out.append(f"docs/qa_log.md に、{name}の独立レビューの件数と扱いの行が無い（手順7）")
    if rows(docs["carryover"], rf"^## {name}へ"):
        out.append(f"docs/carryover.md に、{name}へ移す題材が残っている（使ったら消し、使わなかった理由を QA表に書く）")
    if not linked(number, docs["index"]):
        out.append(f"index.html の目次から、{name}へのリンクが無い（手順6）")
    words = rows(abbr, rf"^略語集に無い語（候補）: (.+?)（{key}-")
    if words:
        out.append(f"略語集の候補に、判断の付いていない語がある（載せるか、tools/not_abbr.txt に理由を書く）: {'、'.join(words)}")
    twice = [line for line in expand.splitlines() if key + "-" in line and not re.search(r": 1か所", line)]
    ok, words = ok or {}, set()
    for line in twice:
        word = line.split(": ")[0]
        words.add(word)
        if not set(re.findall(r"\bch\d\d(?=-)", line)) <= ok.get(word, set()):
            out.append(f"同じ正式名称を2か所以上で説明している（直すか、tools/expand_ok.txt に理由を書く）: {line}")
    out += [f"tools/expand_ok.txt の語が重なっていない（消す）: {w}" for w in sorted(ok) if key in ok[w] and w not in words]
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
    old = {**docs, "handoff": "", "workflow": ""}
    assert len(missing(15, old, abbr, expand)) == 2 and missing(15, old, abbr, expand, published=True) == []
    assert len(missing(15, {**old, "qa": ""}, abbr, expand, published=True)) == 1
    assert linked(15, docs["index"]) and not linked(1, docs["index"])
    assert len(missing(15, docs, abbr.replace("ch14", "ch15"), expand)) == 1
    assert len(missing(15, docs, abbr, expand.replace("ch04", "ch15"))) == 1
    twice = expand.replace("ch04", "ch15")
    assert missing(15, docs, abbr, twice, ok={"DDS": {"ch01", "ch15"}}) == []
    assert len(missing(15, docs, abbr, twice, ok={"DDS": {"ch15"}})) == 1  # 書いていない章でも説明している
    assert len(missing(15, docs, abbr, expand, ok={"DDS": {"ch15"}})) == 1  # 重なりが無くなった
    assert missing(15, docs, abbr, expand, ok={"DDS": {"ch04"}}) == []  # ほかの章の行は見ない
    assert allowed(["# x", "", "DDS ch01 ch04  # 理由"]) == {"DDS": {"ch01", "ch04"}}
    for broken in (["DDS ch01"], ["DDS ch01  # "], ["DDS  # 理由"], ["DDS ch01  # a", "DDS ch02  # b"]):
        try:
            allowed(broken)
        except ValueError:
            continue
        raise AssertionError(f"書式の誤りで止まらない: {broken}")
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, "docs", "qa_archive"))
        for path, text in (("qa_log.md", "| 新 |\n"), ("qa_archive/a.md", docs["qa"] + "\n")):
            with open(os.path.join(root, "docs", path), "w", encoding="utf-8") as f:
                f.write(text)
        assert missing(15, {**docs, "qa": qa_text(root)}, abbr, expand) == [] and "| 新 |" in qa_text(root)  # 切り離した行も見る
    print("自己点検: 成功")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit(__doc__)
    docs = {}
    for key, path in {"handoff": "docs/handoff.md", "workflow": "docs/workflow.md", "index": "index.html"}.items():
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            docs[key] = f.read()
    docs["qa"] = qa_text(ROOT)
    path = os.path.join(ROOT, "docs", "carryover.md")  # 控えを使い切ったら、ファイルごと無くてよい
    docs["carryover"] = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    head = subprocess.run(["git", "show", "HEAD:index.html"], capture_output=True, encoding="utf-8", cwd=ROOT)
    published = head.returncode == 0 and linked(int(sys.argv[1]), head.stdout)
    if published:
        print("公開済みの章: 申し送りの状態と、使った量の実績の行は見ていない")
    with open(os.path.join(ROOT, "tools", "expand_ok.txt"), encoding="utf-8") as f:
        ok = allowed(f)
    found = missing(int(sys.argv[1]), docs, run("--abbr"), run("--expand"), published, ok)
    print("\n".join(found + [f"抜け {len(found)} 件"]))
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
