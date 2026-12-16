# Claude Codeで図を書き、作業の続きに戻る

`/write-docs` でMermaid図入りのMarkdownを作り、`/where` で作業の現在地を確認します。

```mermaid
flowchart TD
    A["Claude Code で依頼する"] --> B{"何をしたい？"}
    B -->|文書を作る| C["/write-docs"]
    C --> D["Mermaid 図入りの Markdown"]
    B -->|作業を進める| E["調査・実装・検証"]
    E --> F["フックが作業記録を更新"]
    F --> G["現在地と履歴"]
    B -->|状況を確認する| H["/where"]
    H --> I["保存済みの記録を読み取る"]
    G --> I
    I --> J["現在地の図と次の一手"]
```

## 個人用の設定に追加する

Mac・WSL・Linux で、Python 3.9 以上を使います。中断時の記録には Claude Code v2.1.335 以上が必要です。

1. [READMEの手順](../README.md#インストール)で取得したリポジトリのルートで実行します。

   ```bash
   python3 claude_setup.py install
   ```

2. Claude Code で新しい会話を開きます。`/skills` と `/hooks` で登録状況を確認できます。

既存の `settings.json` は更新前に退避します。個人設定のため、同じ端末のローカルプロジェクト全体に適用されます。`CLAUDE.md` は変更しません。

## /write-docs で操作の分岐を図にする

例えば、次のように依頼します。

> /write-docs 経費の提出手順を expense.md にまとめて。社員が「提出」を押し、承認者が未設定なら「承認者を選択してください」と表示される。設定済みなら合計5万円以上は部長、未満は課長の決裁待ち。5万円ちょうどのケースだけ、部長の決裁待ちになることを確認した。

### 経費の金額で決裁者が変わる

```mermaid
flowchart TD
    A["社員が経費一覧で「提出」を押す"] --> B{"承認者が設定されている？"}
    B -->|未設定| C["「承認者を選択してください」と表示される"]
    B -->|設定済み| D{"経費の合計は？"}
    D -->|5万円未満| E["課長の決裁待ち"]
    D -->|5万円以上| F["部長の決裁待ち"]
```

| 承認者 | 合計額 | 期待結果 | 実測結果 |
| --- | ---: | --- | --- |
| 未設定 | 金額を問わず | 選択を促す文言が表示される | 未実施 |
| 設定済み | 49,999円 | 課長の決裁待ち | 未実施 |
| 設定済み | 50,000円 | 部長の決裁待ち | 部長の決裁待ち |
| 設定済み | 50,001円 | 部長の決裁待ち | 未実施 |

GitHubなどのMermaid対応プレビューで表示できます。図を転用するには、Markdownのソースから図のコードブロックを囲みごとコピーします。

## /where で未確認の範囲を確認する

`/where` は保存済みの作業記録から、ブラウザで開ける `where.svg` を生成します。[SVGの表示例](where-example.svg)を開くと、架空の注文処理の履歴を確認できます。以下は同じ内容を文書で使う場合のMermaid図です。

```mermaid
flowchart TD
    A["別タブからの注文で二重登録を再現"] --> B["注文キーに一意制約を追加"]
    B --> C["現在地　検証中"]
    C -->|確認済み| D["順に2回送っても登録は1件"]
    C -->|未確認| E["同時に届いた場合の登録件数"]
    E --> F["次　2つのタブから同時に注文を送る"]
```

同じ作業場所の現在の会話を優先します。記録がない場合は同じ場所の最新の会話を参照し、別の会話の情報であることを表示します。会話をまたいで履歴を合算しません。

## 何をどこに記録するか

- 通常の保存先は `~/.claude/worklog/` です。作業場所と会話ごとに別のフォルダを使います。設定に `CLAUDE_CONFIG_DIR` があれば、その配下に保存します。
- `STATUS.md` は現在地、`HISTORY.md` は経過、`state.json` は直近の記録と操作の集計です。図と次回の会話で使う情報は `state.json` から読みます。Markdownの手編集は図に反映されません。
- 主なツール実行後に操作の種類と回数を更新し、作業報告の要点や工程名を記録します。入力文、コマンドや実行結果の全文は収集しません。要点や工程名には機密情報を含めないでください。
- 作業を伴う返信で要点が不足したときは、一度だけ補足を促します。補えないときは操作と未確認の旨を保存します。短い質問や形式指定のある出力では補足を省く場合があります。フック無効時や強制終了時には保存を保証できません。

## ターミナルから作業記録を読む

調べたいプロジェクトのフォルダで実行します。次の例では、このリポジトリをホームディレクトリに置いています。

```bash
python3 ~/claude-worklog-and-docs/claude_setup.py status
python3 ~/claude-worklog-and-docs/claude_setup.py history
python3 ~/claude-worklog-and-docs/claude_setup.py map
```

上から順に、直近の会話の現在地、履歴、図の保存先を表示します。

サンドボックスで作業ログが読み取り専用でも、保存済みの現在地と履歴を参照できます。`/where` と `map` は通常の保存先に書き込めない場合、一時フォルダに `where-<プロジェクトID>-<セッションID>.svg` を生成します。図の生成には一時フォルダへの書き込み権限が必要です。新しい作業の記録には引き続きログへの書き込み権限が必要です。

図を開くときは、次の例のパス全体を表示された絶対パスに置き換えます。

- macOS では `open "/表示されたパス/where.svg"` を実行します。
- WSL では `explorer.exe "$(wslpath -w '/表示されたパス/where.svg')"` を実行します。
- Linux のデスクトップ環境では `xdg-open "/表示されたパス/where.svg"` を実行します。

## 設定を点検・解除する

| 目的 | リポジトリのルートで実行するコマンド |
| --- | --- |
| ファイルとフックの登録状況を調べる | `python3 claude_setup.py check` |
| 追加した設定を解除する | `python3 claude_setup.py uninstall` |

解除しても作業記録とバックアップは残ります。導入後に自分で編集したファイルも残ります。文書の指示は `~/.claude/skills/write-docs/`、返信の設定は `~/.claude/rules/claude-work-replies.md` にあります。

## 参考にした資料

- [freeeの製品マニュアルに基づく文章ルール](https://developers.freee.co.jp/entry/freee-qa-advent-calendar2026-day9)
- [ayghri / i-have-adhd の出力ルール](https://github.com/ayghri/i-have-adhd/blob/main/skills/i-have-adhd/SKILL.md)
- [Claude Codeのスキル](https://code.claude.com/docs/en/skills) ／ [フック](https://code.claude.com/docs/en/hooks)
- [GitHubでのMermaid図の書き方](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams)
