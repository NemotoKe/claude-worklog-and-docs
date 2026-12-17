# claude-worklog-and-docs

Claude Codeで作業の経緯を記録し、途中からでも「どこまで確認したか」を追えるようにします。技術文書はMermaid図を中心に、Markdownで書きます。

| 使い方 | できること |
| --- | --- |
| 普段どおりに依頼する | 返信は結果から始め、工程と操作を自動記録する |
| `/where` | 現在地、次の一手、判断理由、作業履歴をローカルHTMLで確認する |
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

Claude Codeで `/where` または `/where full` と入力すると、保存済みの記録から `where.html` を生成し、自動で開きます。ターミナルには現在地と次の一手を短く表示します。起動できない場合は、表示されたパスから開けます。

直接入力したときは、個人設定の `UserPromptExpansion` フックがBashサンドボックスの外で動きます。起動対象はその場で生成したHTMLに限定し、サンドボックスの許可設定は変更しません。

- 最初に現在の工程、確認できたこと、未確認事項、次の一手を表示します。
- これまでの工程と判断理由をたどれます。会話内の履歴は新しい順に並び、各行をクリックすると詳細が開きます。
- 作業ログが読み取り専用の場合、HTMLは一時フォルダに保存します。外部サービスやローカルサーバーは使いません。

[自動起動の設定とSVGの出力方法](docs/guide.md#ターミナルから作業記録を読む)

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
- 通常の返信には作業記録用の定型行を付けません。フックから報告のために追加の返信を求めることもありません。
- 主な操作の種類と回数、工程名を記録します。タスク更新に要点が含まれる場合は、結果、判断、未確認事項、次の一手も保存します。工程名や要点に機密情報を含めないでください。
- 解除は `python3 claude_setup.py uninstall` で行います。履歴、設定のバックアップ、導入後に手で変更したファイルは残ります。

[使い方と記録の仕組み](docs/guide.md)に、ターミナルから履歴や図を確認する方法もあります。

## カスタマイズ

| 変更したい内容 | 編集先 |
| --- | --- |
| 返信の長さ、構成、タスク更新時の記録 | [返信ルール](rules/claude-work-replies.md) |
| 何をいつ記録するか、表示する内容 | [記録用フック](hooks/claude_work.py) |
| 現在地をどう伝えるか | [返信の指示](skills/where/SKILL.md) と [HTMLのレイアウト](skills/where/page.html) |
| 文書の構成と図の選び方 | [write-docs](skills/write-docs/SKILL.md) と [文書別の指示](skills/write-docs/references/) |

導入時にファイルをコピーします。リポジトリを更新する場合は、変更前に `uninstall` を実行し、更新後に `install` と `check` を実行します。内容が異なる同名ファイルは上書きしません。

## テスト

一時フォルダでClaude Codeのイベントを再現し、導入・記録・解除を確認します。

```bash
python3 tests/smoke.py
```
