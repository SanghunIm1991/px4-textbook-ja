# 引き継ぎ（2026-12-20 時点）

進め方は `docs/workflow.md`。

## 状態
- 第0〜6章（第1部）: 執筆・独立レビュー・反映が済み、目次からリンク済み。
- 第7〜15章: 未着手（目次は「作成中」）。
- 公開済み（2026-12-20）: 第1部を https://sanghunim1991.github.io/px4-textbook-ja/ で公開している。リポジトリは `SanghunIm1991/px4-textbook-ja`（Public、記録と履歴も含む）、Pages は `master` の直下から。以後の push は都度確認（経緯は `docs/qa_log.md`）。

## 次にすること
- 第7章「特集: センサ系」（`chapters/ch07-sensors.html`）を `docs/workflow.md` の手順で書く。第7章と第8章の2章で1つの区切り。第0〜6章の「第7章」への予告は、検索して集める。

## 残っている課題
- 公開した第0〜6章の、スマートフォンの幅とページ全体の表示は、まだ見てもらっていない（次の区切りで結果を尋ねる）。図は、幅 880px の明るい表示と暗い表示を、第0〜6章のすべてで目視し、崩れは無かった。
- 第2章に static-checks.sh の「位置で指す表現」の既知の警告が2件（136行・202行付近）。
- `tools/check_chapter.py` の「要確認」のうち、確かめて問題の無いもの: 第1章の `EKF2_EN_BOOT`（廃止された名前の説明）、第2章の `mavlink_if0`・`mavlink_if1`（実行中に作られる名前）、第3章の `tilt_warning`（説明用の例）と `vehicle_status_v4`（版の接尾辞）、第4章の `MAV_SIGN_CFG`（廃止された名前の説明）と `MAV_CMD_START_RX_PAIR`（MAVLink の名前）、第6章の `MYM_GAIN`・`MYM_MODE`・`my_module`（架空の例）、`DOES_NOT_EXIST`・`READ_ONLY`・`TYPE_MISMATCH`・`TYPE_UNSUPPORTED`（MAVLink の名前）、`COM_FLTT_LOW_ACT`（廃止された名前の説明）、`PWM_AUX_FUNC`（番号を省いた名前）。
- 第6章の本文は 2.39万字で、上限（2.4万字）までの余りが少ない。書き足すときは、ほかを削る。
- `tools/` のスクリプトを次に直すときに、`--self-test`（壊れた入力で止まること、わざと入れた誤りを見つけること）を付ける。
- 後日: グローバルの CLAUDE.md の整理（ふり返りの5件目。このプロジェクトとは別のセッションで行う）。
