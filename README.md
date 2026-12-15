# claude-worklog-and-docs

Claude Codeで作業の経緯を記録し、途中からでも「どこまで確認したか」を追えるようにします。技術文書はMermaid図を中心に、Markdownで書きます。

| 使い方 | できること |
| --- | --- |
| 普段どおりに依頼する | 作業の要点、判断、未確認事項を記録し、返信では結果を先に伝える |
| `/where` | これまでの経緯、現在地、次の一手を1枚のSVGで確認する |
| `/write-docs` | 設計書、手順書、調査報告などを、図入りのMarkdownで作成・改訂する |

## インストール

macOS・WSL・Linuxで、Python 3.9以上を使います。追加のPythonパッケージは不要です。

```bash
git clone https://github.com/NemotoKe/claude-worklog-and-docs.git
cd claude-worklog-and-docs
python3 claude_setup.py install
python3 claude_setup.py check
```

Claude Codeで新しい会話を開き、`/skills` と `/hooks` で登録を確認します。個人設定に追加するため、同じ設定を使う全プロジェクトに適用されます。

## 作業を再開する

Claude Codeで `/where` を実行します。ターミナルでは、表示された `where.svg` のパスから図を開けます。以下は、注文を連続で送るテストが終わり、同時送信の検証が残っている例です。

![注文の二重登録を防ぐ作業の履歴と現在地](docs/where-example.svg)

## 文書を書く

```text
/write-docs 経費申請の手順を expense.md にまとめて。
承認者が未設定ならエラーを表示する。
設定済みなら合計5万円以上は部長、5万円未満は課長に回す。
```

```mermaid
flowchart TD
    A["経費を提出"] --> B{"承認者の設定"}
    B -->|未設定| C["エラーを表示"]
    B -->|設定済み| D{"合計金額"}
    D -->|5万円未満| E["課長の決裁待ち"]
    D -->|5万円以上| F["部長の決裁待ち"]
```

[5万円ちょうどのケースを含む確認表を見る](docs/guide.md#経費の金額で決裁者が変わる)

## 保存と解除

- 記録は `~/.claude/worklog/` に作業場所と会話ごとに保存します。`CLAUDE_CONFIG_DIR` を指定している場合はその配下を使います。
- 主な操作の種類と回数、工程名、返信の要点を記録します。工程名や要点に機密情報を含めないでください。
- 変更作業などで報告が不足すると、一度だけ補足を求めます。補足できないときは結果を未確認として記録します。
- 解除は `python3 claude_setup.py uninstall` で行います。履歴、設定のバックアップ、導入後に手で変更したファイルは残ります。

[使い方と記録の仕組み](docs/guide.md)に、ターミナルから履歴や図を確認する方法もあります。

## カスタマイズ

| 変更したい内容 | 編集先 |
| --- | --- |
| 返信の長さ、構成、作業報告の書式 | [返信ルール](rules/claude-work-replies.md) |
| 何をいつ記録するか、SVGの描き方 | [記録用フック](hooks/claude_work.py) |
| 現在地をどう伝えるか | [where](skills/where/SKILL.md) |
| 文書の構成と図の選び方 | [write-docs](skills/write-docs/SKILL.md) と [文書別の指示](skills/write-docs/references/) |

導入時にファイルをコピーします。リポジトリを更新する場合は、変更前に `uninstall` を実行し、更新後に `install` と `check` を実行します。内容が異なる同名ファイルは上書きしません。

### テストと単体版の作成

```bash
python3 tests/smoke.py
python3 scripts/build.py
python3 tests/smoke.py dist/claude_setup.py
```

テストは一時フォルダでClaude Codeのイベントを再現します。生成した `dist/claude_setup.py` は1ファイルで持ち運べます。
