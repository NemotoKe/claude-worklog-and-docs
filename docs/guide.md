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
    I --> J["ローカルHTMLに現在地と次の一手を表示"]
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

例えば、次のように依頼します。見出しや図の枚数を指定しなくても、提出時の決裁者と差し戻し後の操作を別々の図で確認できます。

> /write-docs 経費の提出手順と確認結果を expense.md にまとめて。社員が経費一覧で「提出」を押し、承認者が未設定なら「承認者を選択してください」と表示される。設定済みなら合計5万円以上は部長、未満は課長の決裁待ち。5万円ちょうどのケースだけ、部長の決裁待ちになることを確認した。
>
> 課長も部長も承認か差し戻しを選べる。差し戻し後は社員が修正して再提出する。再提出時の金額で決裁者を選び直すので、前と同じ決裁者とは限らない。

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
| 未設定 | 金額を問わず | 「承認者を選択してください」と表示 | 未実施 |
| 設定済み | 49,999円 | 課長の決裁待ち | 未実施 |
| 設定済み | 50,000円 | 部長の決裁待ち | 部長の決裁待ち |
| 設定済み | 50,001円 | 部長の決裁待ち | 未実施 |

### 差し戻された経費は修正して再提出できる

```mermaid
stateDiagram-v2
    決裁待ち --> 承認済み: 承認
    決裁待ち --> 差し戻し: 差し戻す
    差し戻し --> 決裁待ち: 修正して再提出
```

再提出時の合計額で決裁者が決まります。例えば、申請額を49,000円から50,000円に修正すると、差し戻した課長から部長に決裁者が変わります。

GitHubなどのMermaid対応プレビューで表示できます。図を転用するには、Markdownのソースから図のコードブロックを囲みごとコピーします。

## /where で未確認の範囲を確認する

`/where` は、作業の現在地と次の一手をまとめた `where.html` をブラウザで開きます。`/where full` でも同じ画面が開きます。各履歴をクリックすると、その時点での判断や未確認事項を確認できます。ページは生成時点の内容です。最新の記録を見るには、もう一度実行してください。

以下は、同じ内容を技術文書に載せる場合の架空例です。

```mermaid
flowchart TD
    A["別タブからの注文で二重登録を再現"] --> B["注文キーに一意制約を追加"]
    B --> C["現在地　検証中"]
    C -->|確認済み| D["順に2回送っても登録は1件"]
    C -->|未確認| E["同時に届いた場合の登録件数"]
    E --> F["次　2つのタブから同時に注文を送る"]
```

同じ作業場所の現在の会話を優先します。記録がない場合は同じ場所の最新の会話を参照し、別の会話の情報であることを表示します。会話をまたいで履歴を合算しません。

### 自動で開かないとき

1. 作業場所に保存済みの記録があることを確認します。記録がなければ、メッセージだけを表示します。
2. Claude Codeの `/hooks` で [UserPromptExpansion](https://code.claude.com/docs/en/hooks#userpromptexpansion) に `^where$` が登録されているか確認します。個人用の `/where` と `/where full` を直接入力すると、フックがHTMLを開きます。フックが使えない場合や自然言語からの呼び出しでは、通常のシェル権限で起動を試みます。
3. 自動起動を無効にしていた場合は、ターミナルで `unset CLAUDE_WORKLOG_NO_OPEN` を実行し、そのターミナルからClaude Codeを起動し直します。

このフックは[サンドボックスの外](https://code.claude.com/docs/en/sandboxing)で実行されます。入力文からコマンドや開くファイル名を受け取る処理はありません。

## 何をどこに記録するか

- 通常の保存先は `~/.claude/worklog/` です。作業場所と会話ごとに別のフォルダを使います。設定に `CLAUDE_CONFIG_DIR` があれば、その配下に保存します。
- `STATUS.md` は現在地、`HISTORY.md` は経過、`state.json` は直近の記録と操作の集計です。現在地と直近の流れには `state.json`、HTML下部の折りたたみ一覧には同じ会話の `HISTORY.md` を使います。HTMLにも作業内容が含まれるので、共有時は内容を確認してください。
- 主な操作の種類と回数、タスクの件名を記録します。通常の返信本文、依頼文、コマンドや実行結果の全文は保存しません。旧版の形式で届いた作業報告は引き続き読み取れます。
- `TaskUpdate` が成功し、`metadata.worklog` に要点があれば、目的、工程、結果、判断理由、未確認事項、次の一手を記録します。件名や要点に機密情報を含めないでください。
- タスク管理機能が使えないときや要点がないときも、フックは返信の書き直しを求めません。取得できた工程と操作を残し、検証結果や完了を推測しません。フック無効時や強制終了時には保存を保証できません。

## ターミナルから作業記録を読む

調べたいプロジェクトのフォルダで実行します。次の例では、このリポジトリをホームディレクトリに置いています。

```bash
python3 ~/claude-worklog-and-docs/claude_setup.py status
python3 ~/claude-worklog-and-docs/claude_setup.py history
python3 ~/claude-worklog-and-docs/claude_setup.py html
python3 ~/claude-worklog-and-docs/claude_setup.py map
```

上から順に、現在地の表示、履歴の表示、HTMLの生成と起動、[SVG](where-example.svg)の生成を行います。

- macOSでは `open`、Linuxのデスクトップ環境では `xdg-open` を使います。WSLでは `wslview` を優先し、未導入かエラー終了した場合は `wslpath` でWindows形式のパスに変換して `explorer.exe` に渡します。起動できない場合は、表示された絶対パスをブラウザで開いてください。
- ファイルの保存だけを行う場合は、Claude Codeや上記のコマンドを起動する前に `export CLAUDE_WORKLOG_NO_OPEN=1` を実行します。解除は `unset CLAUDE_WORKLOG_NO_OPEN` です。
- サンドボックスで作業ログが読み取り専用の場合、通常の保存先に書けないHTMLやSVGを一時フォルダに保存します。表示用ファイルを保存できる場所と、ログの読み取り権限が必要です。新しい記録の追加にはログの書き込み権限も必要です。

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
