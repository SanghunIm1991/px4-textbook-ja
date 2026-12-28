"""SessionStart フック（matcher compact）: 会話の要約から再開したときに、手順書の読み直しを促す1文を出す。

登録は .claude/settings.json。出力が文脈に入る。何も読み書きしない。
要約に残った手順の記憶だけで進め、書いてある手順をいくつも抜かしたことへの対策（2026-12-26、今の第16章）。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
print("[手順] 章・付録・公開の作業を続けるなら、次に行う手順の節を docs/workflow.md で読み直してから始める。"
      "要約に残った手順の記憶では、抜けが出る。")
