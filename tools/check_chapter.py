"""章の HTML を点検する（章は変えない。--shared・--compare・--seams は、結果を work/<章>-<種類>.txt に上書きで残す）。使い方: py -3.13 -I tools/check_chapter.py chapters/ch04-communication.html [...]

見るもの: 避ける語、文体の候補、項目の箱の形（前の説明、「拡張する場所」の名前）、濃い枠と薄い枠の意味が書いていない図、トピック名を箱の中に書いた図、トピックが動く物に読める言い方（代替文も）、全体像の節に名前が無い部品の箱、store の塗りと線の濃淡がそろわない図、幅の広い字体で箱からはみ出しうる図の文字、全部の行に字下げが残るコード、番号で呼ぶのに題の無い表、px4-src に無い名前・出典のパス、切れたリンク（相対リンクは、# の先の節があるかも）、実在しない節への参照（「第N章のM節」と「Tips集のM節」）。
「要確認」は誤りとは限らない（MAVLink の規格の名前など、px4-src に無くて正しいものもある）。
指摘が 0 件でも、次は見ていない: 名前の意味・既定値・使い方、下線の無い名前、外部の URL が開けるか、
「3・4節」のように並べた参照（最後の節だけを、そのページ自身の節として照らす）。
見出しが新しい番号の形（3.2.1）のページでは、残った前の形（2-1節、図3-1）と、リンクの無い3つ組の番号も出す。リンクの無い2つ組（3.4）は、小数と見分けられないので見ない。
照合しなかった <code> は件数を表示する（--list を付けると中身も表示する）。
確かめ済みの名前は tools/known_names.txt に章ごとに書く。その章では件数だけを表示する。
「SITL の既定」の指摘は、本文が既定を書いた段落に、SITL の起動スクリプト（SITL_FILES）が値を変えるパラメータがあり、「定義の既定」・SITL・起動スクリプトのどれとも書いていないときに出る候補。
             直さないと決めたものは tools/known_defaults.txt に、段落の中の言葉と理由を付けて書く（その言葉のある段落だけが、以後出ない）。別の段落で既定を書いた文、実機の基板ごとの上書き、機体の形（CA_）は見ない
--shared <章の番号か tips> [語 ...]  ほかの章と Tips集との食い違いを探す材料を出す（判断は人が読んで行う）。その章への予告、
             その章とほかの章の両方に出る名前、指定した語のある行。まだ書いていない章では、予告と語だけを出す。
             全文はファイルに書き、画面には要約だけを出す。読むのは、長い行を折り返して分けた work/<章>-shared-1.txt から順の全部。40行を超えて出る語があれば「未完了」として終了コード 1 で終わるので、狭い語に替えて、全部の語を1回にまとめて出し直す。
             1行は1回だけ出し、名前しか無い行と出典には（短い行・出典）の印を付ける。名前も語も出ない食い違い（言い換えた説明など）は出ない
--compare <前の章> <後の章>  書き直しの前後で、名前・数値・リンク・節の番号・図の違いと、前にあって今はどのページにも無い文を出す（違いが誤りとは限らない。言い回しを変えた文も出る。図の中の文字、コードの抜粋、8文字以下の文と表のセル、ナビと footer は見ない。本文から枠へ移しただけの条件も出ない）
--seams <前の章> <後の章>  変わった段落（> の行）を、前後の段落と並べて出す。つなぎ目（「そのため」「この」が何を受けるか）を読むため。
             離れた節どうしの言い方のずれは出ない。図の中の文字と、リンク先だけの変更も出ない（--compare で見る）
--abbr  略語集を本文と照らす。説明している節にその語があるか、索引と表がそろっているか、本文に無い略語、本文にあって略語集に無い大文字の語（候補）。
        見るのは語があるかだけで、説明があるか・正しいかは人が読む。載せないと決めた語は tools/not_abbr.txt に章ごとに理由を付けて書く
--expand  「略語（正式名称）」の形の説明を略語ごとに並べる。2か所以上で説明していないか、説明より前で意味が要らないかは人が読む
「文体」の指摘は候補で、正しい文も出る。0 件でも自然な日本語とは言えないので、通読の代わりにしない。
--self-test  わざと誤りを入れた章で、誤りを見つけること、正しいものを指摘しないことを確かめる
"""
import contextlib
import difflib
import errno
import functools
import glob
import html
import io
import os
import posixpath
import re
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "px4-src")
KNOWN = os.path.join(ROOT, "tools", "known_names.txt")
KNOWN_DEFAULTS = os.path.join(ROOT, "tools", "known_defaults.txt")
# 読者が使う SITL の機体で読み込まれる起動スクリプト: 指摘に出す呼び名
SITL_FILES = {"init.d-posix/rcS": "SITL", "init.d-posix/px4-rc.simulator": "SITL", "init.d/rc.mc_defaults": "マルチコプター",
              "init.d-posix/airframes/4001_gz_x500": "gz_x500", "init.d-posix/airframes/10040_sihsim_quadx": "sihsim_quadx"}
FIGURE = r"<figcaption[^>]*>\s*(図(?:[A-Z]+\.)?\d+(?:[.-]\d+)?)"  # 図の題の番号（図3-1、図3.1、図LAW.1、図1）
AVOID = ["飛行コントローラ", "ユーザー", "Claude", "貼ってほしい", "教えてほしい", "確かめられなかった", "確認できなかった"]

# docs/writing-rules.md の「日本語と用語」「本文に書くこと・書かないこと」のうち、決まった形で拾えるもの
STYLE = [
    ("直訳調・飾り", r"意味することは|という事実があ|で語られ|の命です|戸籍"),
    ("無理な和訳", r"出版|購読|旗|時刻の印|の喪失|全球|モードの意図"),
    ("取り決め・作業の報告", r"演習は|初出|前方参照|実在を確かめ|描き直し|自分の言葉で"),
]
# 表記の揺れ: (この本の書き方, 揺れた形)。レビューや見直しで見つけた対を足す
SPELLING = [
    ("モーター", r"モータ(?!ー)"), ("ローター", r"ロータ(?!ー)"), ("テイルシッター", r"テールシッター"),
    ("センサ", r"センサー"), ("パラメータ", r"パラメーター"), ("コンピュータ", r"コンピューター"),
    ("コントローラ", r"コントローラー"), ("フェイルセーフ", r"フェールセーフ"), ("ジオフェンス", r"ジェオフェンス"),
    ("しきい値", r"閾値"), ("たとえば", r"例えば"), ("割り当て", r"(?:出力|制御|舵|モーター?)(?:への|の)配分"),
    ("クォータニオン", r"四元数"), ("薄い", r"淡[いく]"),
]
# 濃い枠と薄い枠の意味を書かなくてよいと決めた図（docs/writing-rules.md の「図の枠の濃淡」の例外）: 理由
SHADE_OK = {
    ("ch10", "図10.3"): "薄い枠は1つだけで、箱に「送信機」と書いてある。濃い枠は機体の側の状態",
    ("tips", "図TIPS.1"): "薄い枠は始めと終わりの向き、濃い枠は番号付きの回転だと、箱の文字で分かる",
}
# 全体像の節に名前が無くてよいと決めた部品の箱（overview_notes の例外）: 理由
OVERVIEW_OK = {
    ("ch10", "RTL"): "図10.1 にある navigator の中のクラス。帰還は 10.1 の本文に出ている",
    ("ch10", "Geofence"): "図10.1 にある navigator の中のクラス。ジオフェンスは図10.1 に出ている",
    ("ch11", "mc_autotune_attitude_control"): "制御の段ではなく、調整のときだけ使う道具",
    ("ch11", "vtol_att_control"): "図11.1 はマルチコプターの段。VTOL を 11.7 で扱うことは 11.1 の末尾に書いてある",
    ("ch14", "gyro_fft"): "図14.1 は logger の流れで、gyro_fft は別の話",
}
# 図の文字の幅（文字の大きさの何%か。空白から ~ まで）。Meiryo の実測を5%広げた値: 細い字、太い字。
# iPad・Mac の字体は手元に無く、Windows の Yu Gothic UI より幅が広いと見込んで、広めに測る（2026-12-28、図8-3 のはみ出しを Edge の描画で見落とした）
ASCII_WIDTH = [[int(w) for w in row.split(",")] for row in (
    "36,40,47,84,65,108,76,27,46,46,65,84,37,46,37,47,65,65,65,65,65,65,65,65,65,65,45,45,84,84,84,56,107,71,71,71,79,65,60,76,78,42,47,69,58,87,78,80,63,80,72,67,67,77,72,105,70,66,68,46,65,46,84,65,65,61,64,53,64,61,35,64,65,27,35,58,27,101,65,62,64,64,43,52,40,65,59,87,58,59,53,63,46,63,84",
    "35,40,56,87,71,120,87,31,52,52,71,87,36,49,36,62,71,71,71,71,71,71,71,71,71,71,42,42,87,87,87,61,105,78,77,72,83,69,65,81,85,53,53,78,63,95,85,84,72,84,79,71,69,82,77,110,77,74,71,52,71,52,87,71,71,66,70,57,70,65,41,70,71,32,39,66,32,108,71,68,70,70,49,58,45,71,64,94,67,64,60,68,52,68,87")]
FIT_MARGIN = 2  # 箱の端までの余白が、広めの見積もりでこの値より小さい文字を知らせる
OMISSION = re.compile(r"(?://|#)\s*(?:\.\.\.|…)|\.\.\.|…")  # 抜粋の省略の印。行頭に置くので、字下げを数えるときに除く
WORK = os.path.join(ROOT, "work")
PART, FOLD = 12000, 200  # 分けるファイルの大きさと、折り返す幅（文字数）。Read で1回に読める大きさにする
WIDE = 40  # --shared の語がこの行数を超えて出たら、広すぎて読み切れないとみなす
SOURCE_PHRASE, SOURCE_MAX = "公式の文書は", 2  # 1章でこの数を超えたら、繰り返しとして知らせる


def spelling_notes(raw):
    """表記の揺れの候補を返す。図の文字と代替文も見る。コードと抜粋、用語集の「元の語」（由来の説明に別の訳を書く）は見ない。"""
    raw = re.sub(r'<head>.*?</head>|<pre.*?</pre>|<span class="origin">.*?</span>', lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    notes = []
    for i, line in enumerate(raw.split("\n"), 1):
        line = re.sub(r"<code>.*?</code>", "", line)
        for word, pattern in SPELLING:
            if count := len(re.findall(pattern, line)):
                notes.append(f"要確認: {i}行 表記「{re.search(pattern, line).group()}」{count}か所（この本では「{word}」）")
    return notes


def style_notes(raw):
    """文体の候補を返す。図・コードの抜粋・目次・footer は見ない。"""
    raw = re.sub(r"<head>.*?</head>|<svg.*?</svg>|<pre.*?</pre>|<nav.*?</nav>|<footer.*?</footer>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    notes, phrase = [], []
    for i, line in enumerate(raw.split("\n"), 1):
        plain = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(?:td|th|dt|dd|li|h\d)>", "。", line)))
        for label, pattern in STYLE:
            notes += [f"文体: {i}行 {label}「{plain[max(0, m.start() - 10):m.end() + 10].strip()}」" for m in re.finditer(pattern, plain)]
        phrase += [str(i)] * plain.count(SOURCE_PHRASE)
        for sentence in re.sub(r"（[^（）]*）", "", plain).split("。"):
            commas = len(re.findall(r"[ぁ-ん]、", sentence))  # 名詞を並べる読点は数えない
            if commas >= 3 and len(sentence.strip()) <= 15 * (commas + 1):
                notes.append(f"文体: {i}行 読点で細切れ「{sentence.strip()[:40]}」")
    if len(phrase) > SOURCE_MAX:
        notes.append(f"文体: 「{SOURCE_PHRASE}」が {len(phrase)} 回（{'、'.join(phrase)}行）")
    return notes


def box_notes(raw):
    """項目の箱の決まり（docs/writing-rules.md の「1つの章の構成」の6）のうち、形で分かるものの候補を返す。説明の中身は見ない。"""
    notes = []
    for m in re.finditer(r'<div class="component">.*?</div>', raw, flags=re.S):
        line = raw.count("\n", 0, m.start()) + 1
        name = html.unescape(re.sub(r"<[^>]+>", "", "".join(re.findall(r"<h\d[^>]*>(.*?)</h\d>", m.group(), flags=re.S)[:1])))
        if re.search(r"</h\d>\s*$", raw[:m.start()]):
            notes.append(f"要確認: {line}行 箱「{name}」が見出しのすぐ下にある（何のための部品かの説明が、箱の前に要る）")
        for field in re.findall(r"<dt>拡張する場所</dt>\s*<dd>(.*?)</dd>", m.group(), flags=re.S):
            if "<code>" not in field:
                notes.append(f"要確認: {line}行 箱「{name}」の「拡張する場所」に、触る関数・クラス・ファイルの名前が無い")
    return notes


def callout_notes(raw):
    """注意・ポイント・参考の枠の題が、種類とそろっていないもの（docs/writing-rules.md の「注意とポイントの枠」「参考の枠」）を返す。中身が種類に合うかは見ない。"""
    form = {"warn": "注意", "point": "ポイント", "ref": "参考: .+"}
    notes = []
    for m in re.finditer(r'<div class="callout ?([^"]*)"[^>]*>\s*(?:<p class="callout-label">(.*?)</p>)?', raw, flags=re.S):
        label = html.unescape(re.sub(r"<[^>]+>", "", m.group(2) or "")).strip()
        if not re.fullmatch(form.get(m.group(1), "(?!)"), label, flags=re.S):
            notes.append(f"要確認: {raw.count(chr(10), 0, m.start()) + 1}行 枠の題「{label}」が、種類（{m.group(1)}）とそろっていない（題は「注意」「ポイント」「参考: 〜」）")
    return notes


def shade_notes(raw, page):
    """濃い枠（box）と薄い枠（box-sub）の両方があるのに、凡例も「濃い」「薄い」の説明も無い図の候補を返す。説明が正しいかは見ない。
    凡例は幅40未満の box と box-sub の四角の組、説明は図の中と、そのすぐ後（次の見出しか図の手前まで）の2段落で探す。"""
    notes = []
    for m in re.finditer(r"<figure.*?</figure>", raw, flags=re.S):
        boxes = [(set(c[1].split()), w) for r in re.findall(r"<rect[^>]*>", m.group())
                 if (c := re.search(r'class="([^"]*)"', r)) and (w := re.search(r'(?<![-\w])width="([\d.]+)"', r))]
        if not all(any(c in names for names, _ in boxes) for c in ("box", "box-sub")):
            continue
        near = "".join(re.findall(r"<p[ >].*?</p>", re.split(r"<h[23][ >]|<figure", raw[m.end():], maxsplit=1)[0], flags=re.S)[:2])
        small = set().union(*(names for names, w in boxes if float(w[1]) < 40))
        told = re.search(r"濃い|薄い", m.group() + near) or {"box", "box-sub"} <= small
        name = (re.findall(FIGURE, m.group()) or ["番号の無い図"])[0]
        line = raw.count("\n", 0, m.start()) + 1
        if told and (page, name) in SHADE_OK:
            notes.append(f"SHADE_OK の {name} は要らない（濃淡の説明がある）")
        elif not told and (page, name) not in SHADE_OK:
            notes.append(f"要確認: {line}行 {name} に、濃い枠と薄い枠の意味が書いていない（箱の文字か位置の説明で分かる図は、理由を付けて SHADE_OK に足す）")
    return notes


@functools.lru_cache
def topic_names():
    """px4-src/msg の定義から、uORB のトピック名を集める。ファイル名を小文字と下線に直した名前と、「# TOPICS」の行に並んだ名前。"""
    names = set()
    for path in glob.glob(os.path.join(SRC, "msg", "**", "*.msg"), recursive=True):
        stem = os.path.splitext(os.path.basename(path))[0]
        names.add(re.sub(r"(?<!^)(?=[A-Z][a-z])|(?<=[a-z0-9])(?=[A-Z])", "_", stem).lower())
        for line in re.findall(r"^#\s*TOPICS\s+(.*)$", read(path), flags=re.M):
            names |= set(line.split())
    return frozenset(names)


def figure_notes(raw, topics):
    """トピック名を箱の中に書いた図と、上下の線だけの形（store）で塗りと線の濃淡がそろわない図の候補を返す（docs/writing-rules.md の「図の形が表すもの」）。
    見ないもの: トピック名を書かずにデータを箱にした図、ほかの箱を囲む枠に直接書いたトピック名（枠の中の矢印に添えた文字と見分けられない）、g で動かした図形。"""
    notes = []
    for m in re.finditer(r"<figure.*?</figure>", raw, flags=re.S):
        name = (re.findall(FIGURE, m[0]) or ["番号の無い図"])[0]
        shapes = [dict(re.findall(r'([\w-]+)="([^"]*)"', t)) for t in re.findall(r"<(?:rect|path)\b[^>]*>", m[0])]
        spot = lambda a: tuple(float(a.get(k, 0)) for k in ("x", "y", "width", "height"))
        inside = lambda r, x, y: r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]
        boxes = [spot(a) for a in shapes if {"box", "box-sub"} & set(a.get("class", "").split())]
        leaves = [r for r in boxes if not any(o != r and inside(r, o[0], o[1]) and inside(r, o[0] + o[2], o[1] + o[3]) for o in boxes)]
        found = []
        for tag, body in re.findall(r"<text\b([^>]*)>(.*?)</text>", m[0], flags=re.S):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
            if any(inside(r, float(a.get("x", 0)), float(a.get("y", 0))) for r in leaves):
                found += [w for w in re.findall(r"[a-z0-9_]+", re.sub(r"<[^>]+>", "", body)) if w in topics and w not in found]
        if found:
            notes.append(f"要確認: {name} の箱の中にトピック名がある（{'、'.join(found)}）。トピックは矢印に添えるか、上下の線だけの形（store）にする")
        for a in shapes:
            for fill, edge in (("store", "store-edge"), ("store-sub", "store-edge-sub")):
                if fill in a.get("class", "").split() and not any(
                        edge in b.get("class", "").split() and b.get("d", "").startswith(f"M{a.get('x')},{a.get('y')} ") for b in shapes):
                    notes.append(f"要確認: {name} の {fill}（x={a.get('x')}, y={a.get('y')}）に、対になる {edge} の線が無い")
    return notes


def topic_notes(raw):
    """トピックが、置き場でなく動く物に読める言い方の候補を返す（docs/writing-rules.md の「uORB の言い方」）。図の代替文と文字も見る。
    見ないもの: 「トピック」の語が無い文（「commander に送ります」）、「トピックを次の段へ送る」のように間にほかの語が入る文（「トピックとして」「トピックで」のあとは12字まで見る）。DDS や MAVLink で実際に送る話でも出る。"""
    raw = re.sub(r"<head>.*?</head>|<pre.*?</pre>|<nav.*?</nav>|<footer.*?</footer>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    raw = re.sub(r'<[^>]*aria-label="([^"]*)"[^>]*>', r"\1。", raw)
    moving = r"トピックを(?:受け渡|運[ばびぶん]|流[しすれ]|送[らりるっ]|届け|配[らりるっ]|渡[しすさせ])|トピックが(?:届|流れ|運ばれ|送られ|配られ|渡[るさっ]|通[るりっ])|トピック(?:として|で)[^、。]{0,12}?(?:届|送[らりるっ]|配[らりるっ]|運[ばびぶん]|流[しすれ])|(?:値を運ぶ|値が通る|運ばれる|流れる|届く)トピック"
    notes = []
    for i, line in enumerate(raw.split("\n"), 1):
        plain = html.unescape(re.sub(r"<[^>]+>", "", line))
        notes += [f"要確認: {i}行 トピックが動く物に読める「{plain[max(0, m.start() - 12):m.end() + 8].strip()}」" for m in re.finditer(moving, plain)]
    return notes


def overview_notes(raw, page):
    """部品の箱（component）の名前が、題に「全体像」のある最初の節（図の文字と代替文を含む）に無いものの候補を返す。
    見るのは名前があるかだけで、扱う順番のずれや、説明の不足は見ない。同じ綴りの別の意味も区別しない（第10章の部品 Mission は、表のモード名 Mission で「ある」とみなされる）。"""
    title = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).split("（")[0].strip()
    names = [title(n) for n in re.findall(r'<div class="component">\s*<h\d[^>]*>(.*?)</h\d>', raw, flags=re.S)]
    if not names:
        return []
    area = next((s for s in re.split(r"(?=<h2\b)", raw) if "全体像" in re.split(r"</h2>", s)[0] and s.startswith("<h2")), None)
    if area is None:
        return ["要確認: 部品の箱があるのに、全体像の節が無い"]
    area = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r'<[^>]*aria-label="([^"]*)"[^>]*>', r" \1 ", re.sub(r"<pre.*?</pre>", "", area, flags=re.S))))
    notes = []
    for name in dict.fromkeys(names):
        told = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", area, flags=re.A)
        if told and (page, name) in OVERVIEW_OK:
            notes.append(f"OVERVIEW_OK の {name} は要らない（全体像の節に名前がある）")
        elif not told and (page, name) not in OVERVIEW_OK:
            notes.append(f"要確認: 部品「{name}」が全体像の節に出てこない（図か文に足すか、理由を付けて OVERVIEW_OK に足す）")
    return notes + [f"OVERVIEW_OK の {n} は要らない（その部品の箱が無い）" for p, n in OVERVIEW_OK if p == page and n not in names]


def indent_notes(raw):
    """全部の行（省略の印を除く）に共通の字下げが残るコードを返す。一部の行だけが深いもの（関数の後半と閉じ括弧など）は見ない。"""
    notes = []
    for m in re.finditer(r"<pre[^>]*>(?:<code[^>]*>)?(.*?)</pre>", raw, flags=re.S):
        lines = [l for l in re.sub(r"<[^>]+>", "", m[1]).splitlines() if l.strip() and not OMISSION.match(l)]
        if lines and os.path.commonprefix([re.match(r"[ \t]*", l)[0] for l in lines]):
            notes.append(f"{raw.count(chr(10), 0, m.start()) + 1}行 コードの全部の行に字下げが残っている（共通の分を取る）")
    return notes


def text_width(text, names):
    """図の文字の幅を、広めに見積もる。names は text のクラス。全角は文字の大きさ、等幅の半角は 0.63 倍。"""
    size = 15 if "t-b" in names else 14 if "t" in names else 12
    table = ASCII_WIDTH["t-b" in names]
    return size * sum(1 if not " " <= c <= "~" else 0.63 if "t-m" in names else table[ord(c) - 32] / 100 for c in text)


def fit_notes(raw):
    """箱（無ければ図の端）からはみ出しうる図の文字の候補を返す。箱は、文字の位置を含むいちばん小さい四角とみなす。
    見ないもの: 回した文字と、回した組の中の文字、文字どうしの重なり、線との重なり、縦のはみ出し。"""
    notes = []
    for m in re.finditer(r"<figure.*?</figure>", raw, flags=re.S):
        name = (re.findall(FIGURE, m[0]) or ["番号の無い図"])[0]
        svg = re.sub(r"<defs>.*?</defs>", "", m[0], flags=re.S)
        view = re.search(r'viewBox="([^"]+)"', svg)
        if not view:
            continue
        rects, texts, stack = [tuple(map(float, view[1].split()))], [], [(0.0, 0.0, False)]
        for tag in re.finditer(r"<(/?)(g|rect|text)\b([^>]*?)(/?)>([^<]*(?:<tspan.*?</text>)?)", svg, flags=re.S):
            if tag[1]:
                if tag[2] == "g":
                    stack.pop()
                continue
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', tag[3]))
            move, turn = re.search(r"translate\(([^)]*)\)", a.get("transform", "")), "rotate" in a.get("transform", "")
            by = [float(v) for v in re.split(r"[ ,]+", move[1].strip())] if move else [0.0]
            dx, dy, turned = stack[-1][0] + by[0], stack[-1][1] + (by[1] if len(by) > 1 else 0), stack[-1][2] or turn
            if tag[2] == "g" and not tag[4]:
                stack.append((dx, dy, turned))
            elif tag[2] != "g" and not turned:
                x, y = float(a.get("x", 0)) + dx, float(a.get("y", 0)) + dy
                if tag[2] == "rect":
                    rects.append((x, y, float(a.get("width", 0)), float(a.get("height", 0))))
                else:
                    texts.append((x, y, a, html.unescape(re.sub(r"<[^>]+>", "", tag[5])).strip()))
        for x, y, a, text in texts:
            width = text_width(text, a.get("class", "").split())
            left = x - {"middle": width / 2, "end": width}.get(a.get("text-anchor"), 0)
            around = [r for r in rects if r[0] <= x <= r[0] + r[2] and r[1] <= y - 4 <= r[1] + r[3]]
            box = min(around or rects[:1], key=lambda r: r[2] * r[3])
            margin = min(left - box[0], box[0] + box[2] - left - width)
            if margin < FIT_MARGIN:
                notes.append(f"要確認: {name} の「{text}」が、幅の広い字体で箱か図の端からはみ出しうる（余白の見積もり {margin:.1f}）")
    return notes


@functools.lru_cache
def sitl_defaults():
    """SITL の起動スクリプトが変える既定値を、{パラメータ: {呼び名: 値}} で返す。機体の形（CA_）は機体ごとに違うのが当たり前なので除く。"""
    result = {}
    for path, label in SITL_FILES.items():
        for name, value in re.findall(r"^\s*param set-default (?:-s )?(\w+) (\S+)", read(os.path.join(SRC, "ROMFS", "px4fmu_common", path)), flags=re.M):
            if not name.startswith("CA_"):
                result.setdefault(name, {})[label] = value
    return result


def known_defaults(lines):
    """直さないと決めた段落を、{章の番号: {(パラメータ, 段落の中の言葉), ...}} で返す。"""
    known = {}
    for i, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = re.fullmatch(r"ch(\d+) (\w+) 「([^」]{8,})」 (\S.*)", line)
        if not m:
            sys.exit(f"known_defaults.txt の {i}行が「章 名前 「段落の中の言葉（8文字以上）」 理由」の形でない: {line}")
        known.setdefault(int(m[1]), set()).add((m[2], m[3]))
    return known


def default_notes(raw, changed, confirmed):
    """既定を書いた段落のうち、SITL では値が違うことを書いていないものと、要らなくなった登録、2つ以上の段落に当たる登録を返す。"""
    raw = re.sub(r"<head>.*?</head>|<svg.*?</svg>|<pre.*?</pre>|<footer.*?</footer>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    # 表では「既定」が見出しにだけあるので、題と見出しの文字を、どの行にもあるものとして読む
    heads = {}
    for m in re.finditer(r"<table\b.*?</table>", raw, flags=re.S):
        first = raw[:m.start()].count("\n") + 1
        head = re.sub(r"<[^>]+>", "", re.split(r"<tbody|</thead>", m.group())[0])
        heads |= {i: head for i in range(first, first + m.group().count("\n") + 1)}
    notes, hits = [], dict.fromkeys(confirmed, 0)
    for i, line in enumerate(raw.split("\n"), 1):
        own = html.unescape(re.sub(r"<[^>]+>", "", line))
        text = own + heads.get(i, "")
        if "既定" not in text or re.search(r"定義の既定|SITL|SIH|gz_x500|sihsim|起動スクリプト", text):
            continue
        for name in dict.fromkeys(re.findall(r"<code>(\w+)", line)):
            if name in changed:
                found = [key for key in confirmed if key[0] == name and key[1] in own]
                for key in found:
                    hits[key] += 1
                if not found:
                    notes.append(f"要確認: SITL の既定 {i}行 {name}（" + "、".join(f"{k} は {v}" for k, v in changed[name].items()) + "）")
    return notes + [f"known_defaults.txt の {n}「{words}」は" + ("要らない（当てはまる段落が無い）" if not count else f"{count} つの段落に当たる（1つに絞れる言葉にする）")
                    for (n, words), count in sorted(hits.items()) if count != 1]


def compare(old, new):
    """書き直しの前後の違いを表示し、{種類: (消えたもの, 増えたもの)} を返す。"""
    def parts(raw):
        raw = re.sub(r"<head>.*?</head>|<footer.*?</footer>", "", raw.replace("\r\n", "\n"), flags=re.S)
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<svg.*?</svg>", "", raw, flags=re.S)))
        labels, seen = set(), {}
        for svg in re.findall(r"<svg.*?</svg>", raw, flags=re.S):
            for label in re.findall(r"<text\b[^>]*>(.*?)</text>", svg, flags=re.S):
                label = html.unescape(re.sub(r"<[^>]+>", "", label)).strip()
                seen[label] = seen.get(label, 0) + 1
                labels.add(label if seen[label] == 1 else f"{label}（{seen[label]}つめ）")  # 同じ文字が減ったことも分かるように、数える
        return {"図の文字": labels, "名前": {html.unescape(re.sub(r"<[^>]+>", "", c)) for c in re.findall(r"<code>(.*?)</code>", raw, flags=re.S)},
                "数値": set(re.findall(r"\d+(?:[.,]\d+)*", text)),
                "リンク": set(re.findall(r'href="([^"]+)"', raw)),
                "節の番号": set(re.findall(r'id="(s[\d-]+)"', raw)),
                "図": set(re.findall(r"<svg.*?</svg>", raw, flags=re.S))}
    before, after = parts(old), parts(new)
    result = {}
    for kind in before:
        gone, added = sorted(before[kind] - after[kind]), sorted(after[kind] - before[kind])
        result[kind] = (gone, added)
        if kind == "図":
            print(f"図: 前 {len(before[kind])}、後 {len(after[kind])}、変わっていない {len(before[kind] & after[kind])}")
        else:
            print(f"{kind}: 消えた {len(gone)} {gone}、増えた {len(added)} {added}")
    return result


def lost(old, new, name, pages):
    """前の章にあって、今の章にもほかのページにも無い文を表示し、[文] を返す。見出しとリンクの節の番号、空白の違いは無視する（小数や版の数字の違いは出す）。pages は {ファイル名: HTML}。"""
    key = lambda s: re.sub(r"\x01.*?\x02|\s", "", s)  # \x01 から \x02 は節の番号
    def sentences(raw):
        raw = re.sub(r"<(svg|pre|nav|footer|head|script|style)\b.*?</\1>", "", raw, flags=re.S)
        raw = re.sub(r'(<span class="sec-no">|<a [^>]*href="[^"]*#[^"]*"[^>]*>)((?:(?:TIPS|CPP)\.)?\d+(?:\.\d+)*)', "\\1\x01\\2\x02", raw)
        raw = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(?:p|li|td|th|h\d|figcaption|caption|dt|dd|div)>", "\n", raw)))
        return {key(s): re.sub(r"[\x01\x02]", "", s).strip() for line in raw.split("\n") for s in re.split(r"(?<=。)", line) if len(key(s)) > 8}
    now = set().union(sentences(new), *(sentences(raw) for page, raw in pages.items() if page != name))
    result = [s for k, s in sentences(old).items() if k not in now]
    print(f"消えた文 {len(result)}（移した先か、外した理由を1つずつ付ける）")
    print("".join(f"  {s}\n" for s in result), end="")
    return result


def references(old, new, name, pages):
    """消えた見出しがあれば、その章を指すほかのページの文を、足したリンクには行き先の見出しと、行き先に無い英字の語を表示する。
    残っている見出しへのリンクしか無い文は省く。小見出しが消えた章の節（h2）へのリンクは出す（残った節から段落だけを移したときは、出ないので自分で探す）。
    ([ほかのページの文], [(リンク, 見出し, 無い語)]) を返す。中身が合うかは見ないので、読んで決める。pages は {ファイル名: HTML}。"""
    plain = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()
    drop = lambda s: re.sub(r"<svg.*?</svg>|<nav.*?</nav>|<footer.*?</footer>|<head>.*?</head>", "", s, flags=re.S)
    heads = lambda s: {re.sub(r"^(?:[\d-]+\. +|(?:[A-Z]+|\d+)(?:\.\d+)+ +)", "", plain(h)) for h in re.findall(r"<h[23][^>]*>(.*?)</h[23]>", s, flags=re.S)}
    sentences = lambda s: [x for line in drop(s).split("\n") for x in re.split(r"(?<=。)", line) if x.strip()]
    gone, inbound, targets = sorted(heads(old) - heads(new)), [], []
    if gone:
        number = re.match(r"ch(\d\d)", name)
        word = f"第{int(number[1])}章" if number else "Tips集" if name.startswith("tips") else None
        titles = lambda s: {i: heads(h) for h, i in re.findall(r'(<h[23][^>]* id="([^"]+)"[^>]*>.*?</h[23]>)', s, flags=re.S)}
        was, now = titles(old), titles(new)
        stay, parent = {i for i in was if was[i] == now.get(i)}, None
        for level, i in re.findall(r'<h([23])[^>]* id="([^"]+)"', old):
            parent = i if level == "2" else parent
            if i not in stay:
                stay.discard(parent)
        for page, raw in pages.items():
            if page != name:
                inbound += [f"{page}: {plain(s)}" for s in sentences(raw)
                            if set(re.findall(re.escape(name) + r'(?:#([\w-]+))?"', s)) - stay or (word and word in plain(s))]
        print(f"消えた見出し {gone}。この章を指すほかのページの文 {len(inbound)}（移した内容を指していないかを読む）")
        print("".join(f"  {s}\n" for s in inbound), end="")
    before = set(re.findall(r'href="([^"]+)"', old))
    for s in sentences(new):
        for link in re.findall(r'href="((?:[\w-]+\.html)?#s[\d-]+)"', s):
            page, _, anchor = link.partition("#")
            raw = new if page in ("", name) else pages.get(page, "")
            head = re.search(rf'<h([23])[^>]* id="{anchor}"[^>]*>(.*?)</h\1>(.*)', raw, flags=re.S)
            if link in before or not head or plain(s) in heads(new):
                continue
            section = head[2] + re.split(rf"<h[2-{head[1]}][ >]", head[3])[0]
            absent = sorted(x for x in set(re.findall(r"(?<![A-Za-z0-9_])[A-Z][A-Z0-9_]{2,}(?![A-Za-z0-9_])", plain(s))) if x not in plain(section))
            targets.append((link, plain(head[2]), absent))
            print(f"足した参照 {link}「{plain(head[2])}」、行き先に無い語 {absent}: {plain(s)}")
    return inbound, targets


def seams(old, new):
    """変わった段落を前後の段落と並べて表示し、[(前の段落, [変わった段落], 次の段落)] を返す。消しただけの所は、変わった段落が空。"""
    def blocks(raw):
        raw = re.sub(r"<head>.*?</head>|<footer.*?</footer>|<svg.*?</svg>", lambda m: "\n" * m.group().count("\n"), raw.replace("\r\n", "\n"), flags=re.S)
        rows = [(i, html.unescape(re.sub(r"<[^>]+>", " ", line)).strip()) for i, line in enumerate(raw.split("\n"), 1)]
        return [(i, re.sub(r"\s+", " ", text)) for i, text in rows if text]
    before, after = blocks(old), blocks(new)
    result = []
    for tag, _, _, start, end in difflib.SequenceMatcher(None, [t for _, t in before], [t for _, t in after], autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        print(f"-- {len(result) + 1}" + ("（消しただけ）" if start == end else ""))
        for k in range(max(0, start - 1), min(len(after), end + 1)):
            print(f"{'>' if start <= k < end else ' '} {after[k][0]}: {after[k][1]}")
        result.append((after[start - 1][1] if start else "", [t for _, t in after[start:end]], after[end][1] if end < len(after) else ""))
    print(f"変わった所 {len(result)} か所")
    return result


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
    # 名前ごとの式で探すと遅い（数百の名前で1分を超えた）ので、_ を含む語を全部取り出してから照らす
    out = subprocess.run(
        ["git", "-C", SRC, "grep", "-I", "-h", "-o", "-E", "[A-Za-z0-9_]*_[A-Za-z0-9_]*",
         "--", ".", ":!docs/ko", ":!docs/uk", ":!docs/zh", ":!docs/en/releases",
         ":!Tools/migrate_param_file.py", ":!Tools/test_migrate_param_file.py"], capture_output=True)
    if out.returncode:
        sys.exit("git grep が失敗した: " + out.stderr.decode("utf-8", "replace"))
    words = set(out.stdout.decode("utf-8", "replace").split("\n"))
    missing = []
    for name in sorted(names):
        pattern = name.replace("_n_", "_0_").replace("*", "[A-Z0-9_]+")
        if pattern not in words and not ("*" in name and any(re.fullmatch(pattern, w) for w in words)):
            missing.append(name)
    return missing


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


def names_in(raw):
    """<code> と図の中の名前と、照合しなかった <code> の中身を返す。"""
    names, skipped = set(), set()
    labels = [t for svg in re.findall(r"<svg.*?</svg>", raw, flags=re.S) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, flags=re.S)]
    for kind, code in [("code", c) for c in re.findall(r"<code>(.*?)</code>", raw, flags=re.S)] + [("svg", t) for t in labels]:
        code = html.unescape(re.sub(r"<[^>]+>", "", code))
        found = set(re.findall(r"(?<![\w*])[A-Z][A-Z0-9]*(?:_(?:[A-Z0-9]+\*?|\*|n(?=_)))+(?![\w*])", code))
        found |= set(re.findall(r"(?<!\w)[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?!\w)", code, flags=re.A))
        names |= found
        if not found and kind == "code":
            skipped.add(code.strip())
    return names, skipped


def missing_tables(raw, body, num):
    """本文が指すのに、題の無い表の番号を返す。見るのは、そのページの章の番号か目印（表PARTS.1 など）の付いた表だけ。"""
    number = r"表((?:LAW|PARTS|TIPS|ABBR|CPP|\d+)[.-]\d+)"
    mark = re.search(r"<h2[^>]*>\s*(?:<span class=\"sec-no\">)?(LAW|PARTS|TIPS|ABBR|CPP)\.", raw)
    own = mark[1] if mark else num
    titled = set(re.findall(rf"<caption[^>]*>\s*{number}", raw))
    called = set(re.findall(number, html.unescape(re.sub(r"<[^>]+>", "", body))))
    return [f"表の題が無い: 表{t}" for t in sorted(called - titled) if own is not None and t.startswith((f"{own}-", f"{own}."))]


def old_numbers(raw):
    """新しい番号の形のページに残った、前の形の番号と、リンクの無い3つ組の番号を返す。"""
    if not re.search(r"<h[23][^>]*>\s*(?:<span class=\"sec-no\">)?(?:LAW|PARTS|TIPS|ABBR|CPP|\d+)\.\d+(?:</span>)? ", raw):
        return []
    raw = re.sub(r"<head>.*?</head>|<footer.*?</footer>|<pre.*?</pre>|<h[23].*?</h[23]>", "", raw, flags=re.S)
    plain = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s))
    old = re.findall(r"(?:第\d+章の)?\d+(?:-\d+)?節|[図表]\d+-\d+", plain(raw) + " ".join(re.findall(r'aria-label="([^"]*)"', raw)))
    # 図と表の番号（図LAW.1。図3.2.1 のような形は誤りなので残す）と、「Humble では 2.4.2」（Micro XRCE-DDS Agent の版）は、場所の番号でないので除く
    text = re.sub(r"[図表](?:LAW|PARTS|TIPS|ABBR|CPP|\d+)\.\d+(?!\.?\d)", " ", plain(re.sub(r"<a\b.*?</a>|<code>.*?</code>", " ", raw, flags=re.S)))
    bare = re.findall(r"(?<![A-Za-z0-9_.])(?<!Humble では )(?:(?:LAW|PARTS|TIPS|ABBR|CPP)(?:\.\d+)+|\d{1,2}\.\d{1,2}\.\d{1,2})(?![A-Za-z0-9_.])", text)
    return [f"古い番号の形: {n}" for n in sorted(set(old))] + [f"リンクの無い番号: {n}" for n in sorted(set(bare))]


def section_ids(number):
    files = glob.glob(os.path.join(ROOT, "chapters", "tips.html" if number == "tips" else f"ch{number:02d}-*.html"))
    if len(files) > 1:
        sys.exit(f"第{number}章のファイルが複数ある: {files}")
    return set(re.findall(r'id="(s[\d-]+)"', read(files[0]))) if files else None


def check(path, src_files, own_files, known, absent, show_list=False):
    """点検の結果を表示し、指摘の一覧を返す。absent は px4-src に無い名前の集まり（全章の分をまとめて調べたもの）。"""
    raw = read(path)
    found = re.search(r"ch(\d+)-", os.path.basename(path))
    num = int(found.group(1)) if found else None  # 付録（abbreviations.html など）は章の番号を持たない
    text = re.sub(r"<head>.*?</head>|<svg.*?</svg>|<footer.*?</footer>", "", raw, flags=re.S)
    body = re.sub(r'<section[^>]*aria-labelledby="(?:glossary|sources)".*?</section>|<nav.*?</nav>', "", text, flags=re.S)
    size = len(visible(body))
    notes = []
    no_footer = re.sub(r"<footer.*?</footer>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
    for i, line in enumerate(no_footer.split("\n"), 1):
        notes += [f"{i}行: 避ける語「{w}」" for w in AVOID if w in line]

    notes += style_notes(raw) + spelling_notes(raw) + box_notes(raw) + callout_notes(raw) + shade_notes(raw, page_key(path)) + figure_notes(raw, topic_names()) + topic_notes(raw) + overview_notes(raw, page_key(path)) + indent_notes(raw) + fit_notes(raw)
    notes += default_notes(raw, sitl_defaults(), known_defaults(read(KNOWN_DEFAULTS).splitlines()).get(num, set()))
    names, skipped = names_in(raw)
    missing, confirmed = sorted(names & absent), known.get(num, set())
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

    notes += missing_tables(raw, body, num)
    notes += old_numbers(raw)

    ids = set(re.findall(r'id="([^"]+)"', raw))
    for href in sorted(set(re.findall(r'href="([^"]+)"', raw))):
        if href.startswith("#"):
            if href[1:] not in ids:
                notes.append(f"章の中のリンク切れ: {href}")
        elif not re.match(r"https?:", href) and posixpath.normpath("chapters/" + href.split("#")[0]) not in own_files:
            notes.append(f"相対リンクの先が無い: {href}")
        elif not re.match(r"https?:", href) and "#" in href:
            file, _, anchor = href.partition("#")
            if f'id="{anchor}"' not in read(os.path.join(ROOT, "chapters", file)):
                notes.append(f"相対リンクの先に節が無い: {href}")

    cache = {num: {i for i in ids if re.fullmatch(r"s[\d-]+", i)}}
    plain = html.unescape(re.sub(r"<[^>]+>", "", text))
    for m in re.finditer(r"(?:第(\d+)章(?:（[^）]*）)?の)?(?:第)?(\d+)(?:-(\d+))?節", plain):
        ch = "tips" if plain[:m.start()].endswith("Tips集の") else int(m.group(1)) if m.group(1) else num
        if ch not in cache:  # 付録は番号が無い（None）ので、章のファイルを探さない
            cache[ch] = section_ids(ch)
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


def shared(target, words):
    """ほかの章と Tips集との食い違いを探す材料を表示し、([(ページ, 行番号, 抜き出し)], 広すぎる語の一覧) を返す。target は章の番号（文字列）か tips。"""
    key, title = ("tips", "Tips集") if target == "tips" else (f"ch{int(target):02d}", f"第{int(target)}章")
    files = sorted(glob.glob(os.path.join(ROOT, "chapters", "ch*.html"))) + [os.path.join(ROOT, "chapters", n) for n in ("flight-law.html", "parts-assembly.html", "tips.html", "cpp-notes.html") if os.path.exists(os.path.join(ROOT, "chapters", n))]
    pages = {page_key(f): read(f) for f in files}
    found = []
    own_names = names_in(pages.pop(key))[0] if key in pages else set()
    if not own_names:
        print(f"{title}はまだ無い。予告と、指定した語だけを出す")

    rules = [title] + [re.escape(w) for w in words] + [rf"(?<!\w){re.escape(n)}(?!\w)" for n in sorted(own_names)]
    hits, texts, places, lines = dict.fromkeys(words, 0), 0, 0, []
    for n, raw in pages.items():
        body = re.sub(r"<head>.*?</head>|<footer.*?</footer>|<nav.*?</nav>", lambda m: "\n" * m.group().count("\n"), raw, flags=re.S)
        sources = body.count("\n", 0, at) + 1 if (at := body.find('<h2 id="sources"')) >= 0 else None
        rows, short = [], 0
        for i, line in enumerate(body.split("\n"), 1):
            plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " " if "<t" in line else "", line))).strip()
            spans = sorted((max(0, m.start() - 60), m.end() + 60) for rule in rules for m in re.finditer(rule, plain))
            if not spans:
                continue
            for word in words:
                hits[word] += word in plain
            joined = [spans[0]]  # 1行に何度出ても、重なる範囲をつないで1回だけ出す
            for start, end in spans[1:]:
                if start <= joined[-1][1]:
                    joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
                else:
                    joined.append((start, end))
            text = " … ".join(plain[s:e] for s, e in joined)
            found.append((n, i, text))
            rest = re.sub(r"[A-Za-z_][\w./:*]*|[\s、。（）()→←<>\[\]{};,&=|~-]", "", plain)
            if (sources and i >= sources) or not re.search(r"\d", rest) and len(rest) <= 10:
                short += 1
                rows.append(f"  {n}:{i} （短い行・出典）{text}")
            else:
                rows.append(f"  {n}:{i} {text}")
        if rows:
            lines += [f"# {n}（{len(rows)}行）"] + rows
        texts, places = texts + len(rows) - short, places + short
    wide = [w for w, count in hits.items() if count > WIDE]
    print("未完了: 語が広すぎる。狭い語に替えて出し直す: " + "、".join(f"{w}（{hits[w]}行）" for w in wide) if wide else "語の広さ: 問題なし")
    print(f"読む行 {texts}、短い行・出典 {places}")
    print("\n".join(lines))
    return found, wide


def split_parts(text):
    """長い行を折り返し（続きの行の先頭は「    ↳」）、PART 字を超えないように分けた文字列の一覧を返す。文字は落とさない。"""
    parts = [""]
    for line in text.splitlines():
        for i in range(0, max(len(line), 1), FOLD):
            piece = ("    ↳" if i else "") + line[i:i + FOLD] + "\n"
            if parts[-1] and len(parts[-1]) + len(piece) > PART:
                parts.append("")
            parts[-1] += piece
    return parts


def write_parts(stem, text):
    """分けた結果を <stem>-1.txt から順に書き、個数を返す。前の回の余りは消さずに、使わないと上書きする。"""
    parts = split_parts(text)
    old = [int(m[1]) for f in glob.glob(glob.escape(stem) + "-*.txt") if (m := re.search(r"-(\d+)\.txt$", f))]
    for i in range(1, max([len(parts)] + old) + 1):
        with open(f"{stem}-{i}.txt", "w", encoding="utf-8", newline="\n") as f:
            f.write(parts[i - 1] if i <= len(parts) else "（前の回の余り。使わない）\n")
    return len(parts)


def saved(kind, page, func, brief=False):
    """func の表示を work/<章>-<種類>.txt にも残し、func の返り値を返す。brief なら、画面には見出しより前の要約だけを出す。"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = func()
    text = out.getvalue()
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, f"{page}-{kind}.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(re.split(r"^# ", text, maxsplit=1, flags=re.M)[0] if brief else text, end="")
    if brief:
        count = write_parts(path.removesuffix(".txt"), text)
        print(f"読むファイル: work/{page}-{kind}-1.txt から -{count}.txt までの {count} 個（要約だけで済ませず、Read で全部を読む。検索には work/{os.path.basename(path)} を使う）")
    else:
        print(f"控え: work/{os.path.basename(path)}")
    return result


def page_key(path):
    """ファイル名から、ch13 や tips のような短い名前を返す。"""
    return re.match(r"ch\d\d|[^.]+", os.path.basename(path))[0]


# 略語集の候補から、どの章でも外す語（製品・会社・OS の名前、型番、単位だけ。章の主題になりうる語は入れない）。ほかの語は tools/not_abbr.txt に章ごとに書く
NOT_ABBR_FILE = os.path.join(ROOT, "tools", "not_abbr.txt")
NOT_ABBR = re.compile(r"LAW|PARTS|TIPS|ABBR|CPP|FMUv\d\w*|V6X|STM32\w*|INA\d+|ICM\d\w*|RT\d+|DShot\d+|BDShot\d*|PX4|[KM]B|MHz|"
                      r"VOXL|NXP|CUAV|ARK|TBS|GNU|UNIX|HoTT|(?:QGround|Express|Immersion|Modal)\w+|macOS|jMAVSim")


def not_abbr(lines):
    """{章: {語}} を返す。1行は「chNN 語 語 ...  # 理由」。"""
    found = {}
    for line in lines:
        words = line.split("#")[0].split()
        if words:
            if not re.fullmatch(r"ch\d\d|tips|flight-law|parts-assembly|cpp-notes", words[0]) or not line.partition("#")[2].strip():
                sys.exit(f"not_abbr.txt の書式が違う: {line.strip()}")
            found.setdefault(words[0], set()).update(words[1:])
    return found


def body_sections(raw, code=True):
    """{節の id: 文字} を返す。目次・用語集・出典・コードの抜粋・footer は除き、図の中の文字は入れる。code が偽なら <code> の名前も除く。"""
    raw = re.sub(r"^.*?<main|<nav.*?</nav>|<pre.*?</pre>|<footer.*?</footer>" + ("" if code else "|<code>.*?</code>"), "", raw, flags=re.S)
    raw = re.sub(r'<section[^>]*aria-labelledby="(?:glossary|sources)".*?</section>', "", raw, flags=re.S)
    parts = re.split(r'<h[23][^>]* id="([^"]+)"', raw)
    plain = lambda s: html.unescape(re.sub(r"<[^>]+>", " ", s))
    return {"": plain(parts[0])} | {parts[i]: plain(parts[i + 1]) for i in range(1, len(parts), 2)}


def has_word(word, text):
    return any(re.search(rf"(?<![A-Za-z0-9_]){re.escape(w)}(?![A-Za-z0-9_])", text) for w in word.split(" / "))


def abbr_notes(page, chapters, skip):
    """略語集の問題を返す。chapters は {ファイル名: HTML}、skip は {章: 載せない語}。"""
    rows = re.findall(r'<tr id="([^"]+)"><th scope="row">([^<]+)</th>.*?href="([^"#]+)#([^"]+)">', page)
    index = re.findall(r'<a href="#(abbr-[^"]+)">([^<]+)</a>', page)
    sections = {name: body_sections(raw) for name, raw in chapters.items()}
    notes = [f"索引と表がそろわない: {a}" for a in sorted({r[:2] for r in rows} ^ set(index))]
    notes += [f"表に2回ある: {a}" for a in sorted({r[1] for r in rows if [x[1] for x in rows].count(r[1]) > 1})]
    whole = " ".join(t for s in sections.values() for t in s.values())
    for _, word, name, section in rows:
        if not has_word(word, whole):
            notes.append(f"本文に無い略語: {word}")
        elif not has_word(word, sections.get(name, {}).get(section, "")):
            notes.append(f"説明している節に語が無い: {word}（{name}#{section}）")
    listed = {p for r in rows for p in re.findall(r"[A-Za-z0-9]+", r[1])}
    names = {re.match(r"ch\d\d|[^.]+", name)[0] for name in chapters}
    notes += [f"not_abbr.txt に、章のファイルが無い登録がある: {c}" for c in sorted(skip.keys() - names)]
    for name, raw in chapters.items():
        prose, chapter = " ".join(body_sections(raw, code=False).values()), re.match(r"ch\d\d|[^.]+", name)[0]
        words = set(re.findall(r"(?<![A-Za-z0-9_.*])[A-Za-z0-9]*[A-Z][A-Z0-9]+[A-Za-z0-9]*(?![A-Za-z0-9_*])", prose)) - listed
        words = {w for w in words if not NOT_ABBR.fullmatch(w)}
        notes += [f"略語集に無い語（候補）: {w}（{name}）" for w in sorted(words - skip.get(chapter, set()))]
        notes += [f"not_abbr.txt の語が候補に無い（消す）: {chapter} {w}" for w in sorted(skip.get(chapter, set()) - words)]
    return notes


def expansions(chapters):
    """{略語: [ファイル名#節 正式名称, ...]} を返す。"""
    found = {}
    for name, raw in chapters.items():
        for section, text in body_sections(raw).items():
            for m in re.finditer(r"([A-Za-z0-9][A-Za-z0-9-]*[A-Z0-9])（([A-Z][A-Za-z]+(?:[ /,-]+[A-Za-z]+)+)", text):
                found.setdefault(m.group(1), []).append(f"{name}#{section} {m.group(2)}")
    return found


def self_test(src_files, own_files):
    page = """<html><head></head><body><h2 id="s1">1. 例</h2>
<p>ユーザー <code>ZZZ_NO_SUCH</code> <code>ZZZ_KNOWN</code> <code>SYS_AUTOSTART</code> <code>zzz_no_topic</code> <code>sensor_gyro</code>
<code>ZZZ_NO*_STAR</code> <code>CAL_GYRO*_PRIO</code> <code>EKF2_EN_BOOT</code> <svg><text>ZZZ_IN_SVG</text></svg> 1節 9-9節 第98章の1節 Tips集の1節 Tips集の97節</p>
<p>これが意味することは明快。値を出版する。異常の旗と信号の喪失と全球位置とモードの意図。表99-1と表99-2と第9章の表9-7を見る。演習は置かない。公式の文書は甲。公式の文書は乙。公式の文書は丙。</p>
<p>速さが、仕様どおりか、振動とずれが、大きくないか。機体、電池、法規制、手順は扱わない。</p><pre>戸籍</pre><p>モータとモーター、出力の配分と力の配分、<code>センサー</code>とセンサ</p><svg aria-label="テールシッター"><text>チルトロータ</text></svg>四元数<span class="origin">元の語: quaternion〈四元数〉</span><table><caption>表99-1 例</caption></table>
<a href="#none"></a><a href="#s1"></a><a href="no-such.html"></a><a href="tips.html#s1"></a><a href="tips.html#s97"></a><a href="../index.html"></a>
<a href="https://github.com/PX4/PX4-Autopilot/blob/v1.18.0/no/such.c"></a><a href="https://github.com/PX4/PX4-Autopilot/blob/v1.18.0/LICENSE"></a>
<a href="https://docs.px4.io/v1.18/en/no/such"></a><a href="https://docs.px4.io/v1.18/en/msg_docs/NoSuchMsg"></a>
</body></html>"""
    expect = ["避ける語「ユーザー」", "無い名前 ZZZ_NO_SUCH", "ZZZ_STALE は要らない", "無い名前 zzz_no_topic", "無い名前 ZZZ_NO*_STAR",
              "無い名前 EKF2_EN_BOOT", "無い名前 ZZZ_IN_SVG", "出典のパスが無い: no/such.c",
              "出典の文書が無い: no/such", "出典のメッセージが無い: msg_docs/NoSuchMsg", "章の中のリンク切れ: #none",
              "直訳調・飾り「これが意味することは", "無理な和訳「", "異常の旗と", "号の喪失と", "全球位置と", "モードの意図", "表の題が無い: 表99-2", "取り決め・作業の報告「", "「公式の文書は」が 3 回", "読点で細切れ「速さが", "表記「モータ」1か所", "表記「出力の配分」1か所", "表記「テールシッター」1か所", "表記「ロータ」1か所", "表記「四元数」1か所",
              "相対リンクの先が無い: no-such.html", "節が無い 9-9節", "節が無い 97節", "相対リンクの先に節が無い: tips.html#s97", "まだ無い章の節への参照: 第98章の1節"]
    known = known_names(["# 注釈", "", "ch99 ZZZ_KNOWN 例", "ch99 ZZZ_STALE 例", "ch98 ZZZ_NO_SUCH ほかの章の登録は効かない"])
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "ch99-test.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
        notes = check(path, src_files, own_files, known, set(missing_names(names_in(page)[0])))
        path = os.path.join(folder, "tips-test.html")  # 番号の無いページ（付録）でも止まらず、同じ見方をする
        with open(path, "w", encoding="utf-8") as f:
            f.write('<html><head></head><body><h2 id="s1">1. 例</h2><p>1節 9-9節</p></body></html>')
        appendix = check(path, src_files, own_files, known, set())
    missed = [e for e in expect if not any(e in n for n in notes)]
    renumbered = '<h2 id="s1">3.1 甲</h2><p>v1.18.0 と <a href="#s2-1">3.2.1</a> と 3.2.2 と 3.4 と第4章の5-4節と図3-1と図3.1</p>'
    marked = renumbered.replace("3.1 甲", '<span class="sec-no">3.1</span> 甲')
    if old_numbers(marked) != old_numbers(renumbered) or old_numbers(renumbered) != ["古い番号の形: 図3-1", "古い番号の形: 第4章の5-4節", "リンクの無い番号: 3.2.2"] or old_numbers(renumbered.replace("3.1 甲", "1. 甲")):
        missed.append(f"古い番号の形 {old_numbers(renumbered)}")
    if old_numbers('<h2 id="s1">LAW.1 甲</h2><p>図LAW.1と表LAW.2、Humble では 2.4.2 です。詳しくはLAW.1.1で、<a href="#s1">LAW.1</a>、1節</p>') != ["古い番号の形: 1節", "リンクの無い番号: LAW.1.1"]:
        missed.append("目印の付いた番号")
    if old_numbers('<h2 id="s1">3.1 甲</h2><p>図3.1、表3.12と、図3.2.1、表LAW.3.1</p>') != ["リンクの無い番号: 3.2.1", "リンクの無い番号: LAW.3.1"]:
        missed.append("図と表の、ありえない番号")
    table = '<h2 id="s1"><span class="sec-no">PARTS.1</span> 甲</h2><table><caption>表PARTS.1 乙</caption></table><p>表PARTS.1と表PARTS.9と表3.9</p>'
    if missing_tables(table, table, None) != ["表の題が無い: 表PARTS.9"] or missing_tables("<p>表3.9と表4.9</p>", "<p>表3.9と表4.9</p>", 3) != ["表の題が無い: 表3.9"]:
        missed.append("目印の付いたページの表の題")
    if [re.findall(FIGURE, f"<figcaption>{n} 題") for n in ("図3-1", "図3.1", "図LAW.1", "図1")] != [["図3-1"], ["図3.1"], ["図LAW.1"], ["図1"]]:
        missed.append("図の題の番号")
    frame = '<div class="callout {}">\n<p class="callout-label">{}</p><p>文</p></div>'
    good = [("warn", "注意"), ("point", "ポイント"), ("ref", "参考: <code>A</code> の例")]
    bad = [("warn", "出てから気づく"), ("point", "版の合わせ方"), ("warn", "注意: 出力がつながったまま変えない"), ("warn", "ポイント"), ("ref", "参考"), ("other", "注意")]
    if any(callout_notes(frame.format(*g)) for g in good) or not all(callout_notes(frame.format(*b)) for b in bad) or not callout_notes('<div class="callout warn"><p>文</p></div>'):
        missed.append("枠の題")
    if len(appendix) != 1 or "節が無い 9-9節" not in appendix[0]:
        missed.append(f"付録の点検 {appendix}")
    extra = [n for n in notes if not any(e in n for e in expect)]
    diff = compare('<p id="s1"><code>A_B</code> 10 と 20</p><svg><text x="1">来ない</text><text>来ない</text></svg>', '<p id="s1"><code>A_C</code> 10 と 30</p><svg><text x="1">来ない</text></svg>')
    if diff != {"図の文字": (["来ない（2つめ）"], []), "名前": (["A_B"], ["A_C"]), "数値": (["20"], ["30"]), "リンク": ([], []), "節の番号": ([], []), "図": (['<svg><text x="1">来ない</text><text>来ない</text></svg>'], ['<svg><text x="1">来ない</text></svg>'])}:
        missed.append("前後の比較")
    got = seams("<p>甲</p>\n<p>乙</p>\n<p>丙</p>\n<p>丁</p>\n<p>戊</p>", "<p>甲</p>\n<p>新</p>\n<p>乙</p>\n<p>丙</p>\n<p>戊</p>")
    if got != [("甲", ["新"], "乙"), ("丙", [], "戊")] or seams("<p>甲</p>", "<p>甲</p>\r\n"):
        missed.append(f"つなぎ目 {got}")
    screen = io.StringIO()
    with contextlib.redirect_stdout(screen):
        plain, narrow, gimbal, broad = shared("tips", []), shared("tips", ["クォータニオン"]), shared("0", ["ジンバルロック"]), shared("tips", ["PX4"])
    if {n for n, _, _ in plain[0]} & {"tips"} or not any(n == "ch00" for n, _, _ in narrow[0]) or not any(n == "tips" for n, _, _ in gimbal[0]):
        missed.append("ほかの章との照合（tips）")
    with contextlib.redirect_stdout(io.StringIO()):
        law = shared("15", ["目視外"])
    if not any(n == "flight-law" for n, _, _ in law[0]):
        missed.append("ほかの章との照合（間章）")
    if narrow[1] or broad[1] != ["PX4"] or "未完了: 語が広すぎる。狭い語に替えて出し直す: PX4（" not in screen.getvalue():
        missed.append(f"広すぎる語 {narrow[1]} {broad[1]}")
    global WORK
    with contextlib.redirect_stdout(io.StringIO()):
        moved = references('<h2 id="s1">1. 甲</h2><h2 id="s2">2. 乙</h2>', '<h2 id="s1">1. 乙</h2>\n<p>XYZ と ABC（<a href="tips.html#s3">3節</a>）。</p>', "ch98-x.html",
                           {"ch98-x.html": "第98章", "ch97-y.html": "<p>丙。詳しくは第98章で扱います。第9章。</p>", "tips.html": '<h2 id="s3">3. 丁</h2><p>ABC</p><h2 id="s4">4. 戊</h2><p>XYZ</p>'})
        linked = references('<h2 id="s1">1. 甲</h2><h2 id="s2">2. 乙</h2>', '<h2 id="s1">1. 甲</h2><div id="s2">乙</div>', "ch98-x.html",
                            {"ch97-y.html": '<p>残る<a href="ch98-x.html#s1">1</a>。枠へ<a href="ch98-x.html#s2">2</a>。</p>'})[0]
        nested = references('<h2 id="s1">1. 甲</h2><h3 id="s1-1">1.1 乙</h3><h2 id="s2">2. 丙</h2><h3 id="s2-1">2.1 丁</h3>', '<h2 id="s1">1. 甲</h2><div id="s1-1">乙</div><h2 id="s2">2. 丙</h2><h3 id="s2-1">2.1 丁</h3>', "ch98-x.html",
                            {"ch97-y.html": '<p>親へ<a href="ch98-x.html#s1">1</a>。別の親へ<a href="ch98-x.html#s2">2</a>。</p>'})[0]
        gone = lost("<p>公式の文書の表示例とは列が違います。</p><p>ほかのページへ移した文です。</p><p><a href=\"#s2-2\">3.2.1</a> で扱う同じ文です。</p><p>既定の値は 1.1 です。</p>", "<p><a href=\"#s2-2\">3.2.2</a> で扱う同じ文です。</p><p>既定の値は 1.5 です。</p>", "ch98-x.html",
                    {"ch98-x.html": "<p>公式の文書の表示例とは列が違います。</p>", "tips.html": "<p>ほかのページへ移した文です。</p>"})
        still = references('<h2 id="s1">1. 甲</h2>', '<h2 id="s2">2. 甲</h2>', "ch98-x.html", {"ch97-y.html": "<p>第98章</p>"})
    if moved != (["ch97-y.html: 詳しくは第98章で扱います。"], [("tips.html#s3", "3. 丁", ["XYZ"])]) or still != ([], []):
        missed.append(f"移した節を指す文と、足した参照 {moved} {still}")
    if linked != ["ch97-y.html: 枠へ2。"] or nested != ["ch97-y.html: 親へ1。"]:
        missed.append(f"残っている節へのリンクの省き方 {linked} {nested}")
    if gone != ["公式の文書の表示例とは列が違います。", "既定の値は 1.1 です。"]:
        missed.append(f"消えた文 {gone}")
    keep = WORK
    with tempfile.TemporaryDirectory() as WORK, contextlib.redirect_stdout(io.StringIO()) as screen:
        value = saved("shared", "ch99", lambda: print("要約\n# ch00（1行）\n  本文") or 7, brief=True)
        kept = read(os.path.join(WORK, "ch99-shared.txt"))
        long = "あ" * (PART + 500) + "\n\n終わり\n"
        stem = os.path.join(WORK, "ch98-shared")
        made = write_parts(stem, long)
        pieces = [read(f"{stem}-{i}.txt") for i in range(1, made + 1)]
        again = write_parts(stem, "短い\n")
        rest = read(f"{stem}-2.txt")
    WORK = keep
    if value != 7 or kept != "要約\n# ch00（1行）\n  本文\n" or "本文" in screen.getvalue() or "要約" not in screen.getvalue():
        missed.append("結果の控え")
    if made < 2 or "".join(pieces).replace("\n    ↳", "") != long or max(map(len, pieces)) > PART or again != 1 or "使わない" not in rest:
        missed.append(f"分けたファイル {made} {again}")
    if [page_key(p) for p in ("chapters/ch13-comms-logging.html", "chapters/tips.html")] != ["ch13", "tips"]:
        missed.append("控えの名前")
    row = '<tr id="abbr-{0}"><th scope="row">{1}</th><td><a href="a.html#{2}">x</a></td></tr>'
    got = abbr_notes('<a href="#abbr-aa">AA</a>' + row.format("aa", "AA", "s1") + row.format("bb", "BB", "s1") + row.format("cc", "CC", "s1"),
                     {"a.html": '<main><h2 id="s1">x</h2>AA PX4<h2 id="s2">y</h2>BB（Bad Bit）DDD GGG aa AA_X <code>FFF</code><pre>EEE</pre>'}, {"a": {"GGG", "HHH"}, "ch98": {"III"}})
    want = ["索引と表がそろわない: ('abbr-bb', 'BB')", "索引と表がそろわない: ('abbr-cc', 'CC')", "説明している節に語が無い: BB（a.html#s1）", "本文に無い略語: CC", "not_abbr.txt に、章のファイルが無い登録がある: ch98", "略語集に無い語（候補）: DDD（a.html）", "not_abbr.txt の語が候補に無い（消す）: a HHH"]
    if got != want or expansions({"a": '<main><h2 id="s1">x</h2>BB（Bad Bit）'}) != {"BB": ["a#s1 Bad Bit"]}:
        missed.append(f"略語集の照合 {got}")
    if has_word("ESC", "UAVCAN_ESC_IFACE esc") or not has_word("TX / RX", "RX を"):
        missed.append("略語の語の境目")
    if not_abbr(["# x", "ch04 AB CD  # y"]) != {"ch04": {"AB", "CD"}}:
        missed.append("not_abbr の読み取り")
    for broken in ("ch08 ABC", "ch08 ABC #", "8章 ABC  # x"):
        try:
            not_abbr([broken])
            missed.append(f"not_abbr の壊れた行: {broken}")
        except SystemExit:
            pass
    try:
        known_names(["ch99 ZZZ_NO_REASON"])
        missed.append("理由の無い行で止まる")
    except SystemExit:
        pass
    box = '<div class="component">\n<h3>{0}</h3><dl><dt>拡張する場所</dt><dd>{1}</dd></dl></div>\n'
    got = box_notes("<p>説明</p>\n" + box.format("甲", "<code>A</code>（2節）") + "<h3>1-1. 題</h3>\n" + box.format("乙", "<code>B</code>") + "<p>説明</p>\n" + box.format("丙", "2節"))
    if len(got) != 2 or "5行 箱「乙」が見出し" not in got[0] or "箱「丙」の「拡張する場所」" not in got[1]:
        missed.append(f"項目の箱 {got}")
    figure = '<figure><svg><rect class="box" stroke-width="2" width="150"/>{4}<rect class="{1}" width="{2}"/></svg><figcaption>{0} 題</figcaption></figure>\n<p>{3}</p>\n<p>乙</p>\n<p>薄い</p>\n'
    fig = lambda *a: figure.format(*a, '<rect class="box" width="14"/>' if a[2] == 14 else "")
    got = shade_notes(fig("図10.3", "box-sub", 150, "甲") + fig("図9-2", "box-sub", 150, "甲") + fig("図9-3", "box-sub", 14, "甲")
                      + fig("図9-4", "box-sub", 150, "濃い枠は甲") + fig("図9-5", "box", 150, "甲"), "ch10")
    apart = shade_notes(fig("図9-6", "box-sub", 30, "</p><h3>次</h3><p>濃い枠"), "ch10")
    stale = shade_notes(fig("図10.3", "box-sub", 150, "濃い枠は甲"), "ch10")
    if len(got) != 1 or "5行 図9-2" not in got[0] or len(apart) != 1 or len(stale) != 1 or "要らない" not in stale[0]:
        missed.append(f"図の濃淡 {got} {stale}")
    drawn = lambda n, body: f"<figure><svg>{body}</svg><figcaption>{n} 題</figcaption></figure>\n"
    rect = '<rect class="{}" x="{}" y="{}" width="{}" height="{}"/>'.format
    word = '<text class="t-m" x="{}" y="{}">{}</text>'.format
    got = figure_notes(
        drawn("図9.1", rect("box", 0, 0, 100, 50) + word(50, 25, "sensor_gyro"))  # 箱の中のトピック
        + drawn("図9.2", rect("box", 0, 0, 100, 50) + word(150, 25, "sensor_gyro") + word(50, 25, "sensors"))  # 矢印のわき
        + drawn("図9.3", rect("box", 0, 0, 300, 200) + rect("box", 10, 10, 50, 50) + word(150, 100, "sensor_gyro"))  # 外側の枠の中の矢印のわき
        + drawn("図9.4", rect("store", 0, 0, 100, 50) + '<path class="store-edge" d="M0,0 H100 M0,50 H100"/>' + word(50, 25, "sensor_gyro"))
        + drawn("図9.5", rect("store", 0, 0, 100, 50) + '<path class="store-edge-sub" d="M0,0 H100 M0,50 H100"/>'), {"sensor_gyro"})
    if len(got) != 2 or "図9.1 の箱の中" not in got[0] or "図9.5 の store" not in got[1]:
        missed.append(f"図の形 {got}")
    if not {"vehicle_local_position", "sensor_accel", "parameter_update", "vehicle_imu"} <= topic_names():
        missed.append("トピック名の一覧")
    got = default_notes("<p>既定は <code>A_B</code> が 0</p>\n<p>定義の既定は <code>A_B</code> が 0</p>\n<p>SITL の既定は <code>A_B</code></p>\n<p><code>A_B</code> を使う</p>\n"
                        "<table><thead><tr><th>既定</th></tr></thead><tbody>\n<tr><td><code>A_B</code></td></tr></tbody></table>\n<p>既定の <code>C_D</code> と <code>E_F</code></p>",
                        {"A_B": {"gz_x500": "2"}, "C_D": {"SITL": "1"}}, {("C_D", "既定の C_D"), ("G_H", "無い言葉")})
    if len(got) != 3 or "1行 A_B（gz_x500 は 2）" not in got[0] or "6行 A_B" not in got[1] or "G_H「無い言葉」は要らない" not in got[2]:
        missed.append(f"SITL の既定 {got}")
    two = "<p>甲の既定は <code>A_B</code> が 0</p>\n<p>乙の既定は <code>A_B</code> が 0</p>"
    got = [default_notes(two, {"A_B": {"SITL": "1"}}, {("A_B", words)}) for words in ("甲の既定", "の既定は A_B")]
    if [len(g) for g in got] != [1, 1] or "2行 A_B" not in got[0][0] or "2 つの段落に当たる" not in got[1][0]:
        missed.append(f"SITL の既定の登録は段落ごと {got}")
    for bad in ("ch99 A_B 理由だけ", "ch99 A_B 「短い」 理由", "ch99 A_B 「段落の中の言葉」"):
        try:
            known_defaults([bad])
            missed.append(f"known_defaults.txt の壊れた行 {bad}")
        except SystemExit:
            pass
    if sitl_defaults().get("NAV_DLL_ACT") != {"gz_x500": "2"} or not {"SITL", "マルチコプター", "sihsim_quadx"} <= {k for v in sitl_defaults().values() for k in v}:
        missed.append("SITL の起動スクリプトの読み取り")
    if [len(spelling_notes(t)) for t in ("<p>淡い枠</p>", "<p>薄い枠</p>")] != [1, 0]:
        missed.append("表記「淡い」")
    pre = "<pre><code>{0}</code></pre>"
    got = [len(indent_notes(pre.format(c))) for c in ("\tA;\n\tB;", "\tA;\r\n\r\n\t\tB;", "\t\tA;\n// ...\n\t\tB;", "  - a\n  # ...\n\n  - b", "\t<b>A</b>;",
                                                     "void f()\n{\n\tA;\n}", "\tA;\n}", "A;", "")]
    if got != [1, 1, 1, 1, 1, 0, 0, 0, 0]:
        missed.append(f"コードの字下げ {got}")
    draw = '<figure><svg viewBox="0 0 800 99">{0}</svg><figcaption>図9-9 題</figcaption></figure>'
    word = '<rect class="box" x="{0}" y="10" width="175" height="48"/><text class="t-s" x="{1}" y="49" text-anchor="{2}">{3}</text>'
    long, short = "200 ms（EKF2_DELAY_MAX）", "200 ms（同じ時点）"
    got = [len(fit_notes(draw.format(c))) for c in (
        word.format(410, 497, "middle", long), word.format(410, 415, "start", long), word.format(410, 580, "end", long), '<g transform="translate(9 0)">' + word.format(410, 497, "middle", long) + "</g>",
        '<text class="t-b" x="700" y="49">図の右の端で切れる長い文</text>', word.format(410, 497, "middle", "<tspan>" + long + "</tspan>"),
        word.format(410, 497, "middle", short), '<text class="t-s" x="20" y="49">' + long + "</text>", '<g transform="rotate(9)">' + word.format(410, 497, "middle", long) + "</g>")]
    if got != [1, 1, 1, 1, 1, 1, 0, 0, 0]:
        missed.append(f"図の文字の幅 {got}")
    got = [len(topic_notes(t)) for t in ("<p>トピックを受け渡す</p>", '<svg aria-label="値を運ぶトピック"></svg>', "<p><code>a</code> <a>トピック</a>が届くたび</p>",
                                         "<p>トピックを通して値を受け渡す。トピックの値が届く。トピックを読み取る。受け渡しに使うトピック</p>", "<pre>トピックを送る</pre>",
                                         "<p>トピックとして制御器に届きます</p>", "<p>別のトピックで送る</p>", "<p>トピックを渡し、トピックが通る</p>", "<p>トピックの識別子を渡す。トピックで渡される。トピックとして、値を送る</p>")]
    if got != [1, 1, 1, 0, 0, 1, 1, 2, 0]:
        missed.append(f"トピックの言い方 {got}")
    part = '<h2>9.1 全体像</h2><p>{0}</p><pre>zzz_part</pre><h2>9.2 甲</h2><p>zzz_part</p><div class="component">\n<h3 id="c">{1}</h3></div>'
    got = [len(overview_notes(part.format(*a), "ch99")) for a in (("乙", "zzz_part"), ("zzz_part2", "zzz_part（甲の中）"), ("<code>zzz_part</code>は", "zzz_part（甲の中）"),
                                                                  ('<svg aria-label="左にzzz_part"></svg>', "zzz_part"))]
    if got != [1, 1, 0, 0] or len(overview_notes(part.format("甲", "乙").replace("全体像", "丙"), "ch99")) != 1 or overview_notes("<h2>甲</h2>", "ch99"):
        missed.append(f"全体像に無い部品 {got}")
    if [len(overview_notes(part.format(t, "gyro_fft"), "ch14")) for t in ("甲", "gyro_fft")] != [0, 1] or len(overview_notes(part.format("乙", "乙"), "ch14")) != 1:
        missed.append("全体像に無い部品の例外")
    if missed or extra:
        sys.exit(f"自己点検: 失敗。見つけられなかった: {missed}、誤って指摘した: {extra}")
    print(f"自己点検: 成功（{len(expect)} 種類の誤りを見つけ、ほかは指摘しない。壊れた一覧で止まる）")


def main():
    options = {a for a in sys.argv[1:] if a.startswith("--")}
    targets = [a for a in sys.argv[1:] if a not in options]
    if options == {"--shared"} and targets and (targets[0].isdigit() or targets[0] == "tips"):
        page = "tips" if targets[0] == "tips" else f"ch{int(targets[0]):02d}"
        _, wide = saved("shared", page, lambda: shared(targets[0], targets[1:]), brief=True)
        sys.exit(1 if wide else 0)
    if options == {"--compare"} and len(targets) == 2:
        old, new, name = read(targets[0]), read(targets[1]), os.path.basename(targets[1])
        pages = {os.path.basename(f): read(f) for f in sorted(glob.glob(os.path.join(ROOT, "chapters", "*.html")))}
        saved("compare", page_key(targets[1]), lambda: (compare(old, new), lost(old, new, name, pages), references(old, new, name, pages)))
        sys.exit()
    if options == {"--seams"} and len(targets) == 2:
        saved("seams", page_key(targets[1]), lambda: seams(read(targets[0]), read(targets[1])))
        sys.exit()
    if options in ({"--abbr"}, {"--expand"}) and not targets:
        pages = {os.path.basename(f): read(f) for f in sorted(glob.glob(os.path.join(ROOT, "chapters", "*.html"))) if "abbreviations" not in f}
        if options == {"--expand"}:
            for word, places in sorted(expansions(pages).items()):
                print(f"{word}: {len(places)}か所 " + "、".join(places))
        else:
            result = abbr_notes(read(os.path.join(ROOT, "chapters", "abbreviations.html")), pages, not_abbr(read(NOT_ABBR_FILE).splitlines()))
            print("\n".join(result + [f"指摘 {len(result)} 件"]))
        sys.exit()
    if options - {"--list", "--self-test"} or bool(targets) == ("--self-test" in options):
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
        absent = set(missing_names(set().union(*(names_in(read(t))[0] for t in targets))))  # 検索は遅いので、全章で1回
        for target in targets:
            check(target, sources, own, known, absent, "--list" in options)


if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except OSError as e:  # `| head` のように、読む側が先に閉じた（Windows では EINVAL になる）。ファイルの誤りは e.filename で見分ける
        if e.filename is not None or e.errno not in (errno.EPIPE, errno.EINVAL):
            raise
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        print("出力の途中で読む側が閉じたので止めた（全部は出ていない）", file=sys.stderr)
        sys.exit(1)
