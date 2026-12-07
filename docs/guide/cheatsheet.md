# 関数の呼び方（チートシート）

toolkit には関数がたくさんありますが、呼び方の形は決まっています。
**「どこを → どれを → 何をする」** の順に `.` でつなぐだけなので、関数名を全部覚える必要はありません。

![関数の呼び方の全体像](/diagrams/structure.svg)

## 3 段の形

```python
elab.experiments.entry(exp_id).files.upload("result.dat")
#    ~~~~~~~~~~~ ~~~~~~~~~~~~~ ~~~~~~~~~~~~
#    どこを       どれを         何をする
```

| 段 | 書くもの | 例 |
| --- | --- | --- |
| どこを | `experiments`（実験ノート）か `items`（Resource） | `elab.experiments` |
| どれを | 全体に対してならそのまま、1 件に対してなら `.entry(ID)` | `.entry(exp_id)` |
| 何をする | 機能の名前と操作 | `.files.upload(...)` |

`experiments` と `items` は同じ形で使えます。`elab.experiments` を `elab.items` に変えれば、ほとんどの操作がそのまま Resource にも使えます。

::: tip 1 件を何度も操作するときは変数に入れる
```python
exp = elab.experiments.entry(exp_id)

exp.fields.update({"description": "XAFS 計測"})
exp.files.upload("result.dat")
exp.lock()
```
:::

## やりたいこと別の早見表

### 作る・探す（全体に対して）

| やりたいこと | コード |
| --- | --- |
| 実験ノートを作る | `elab.experiments.init(title="...")` |
| テンプレートから作る | `elab.experiments.init(title="...", template_name="...")` |
| 検索して表 (DataFrame) で受け取る | `elab.experiments.query.search(title_contains="...")` |
| 検索して最初の 1 件だけ | `elab.experiments.query.first(title_contains="...")` |
| 検索して ID だけ | `elab.experiments.query.ids(tags=["..."])` |
| title 完全一致で 1 件 | `elab.experiments.find("...", category_title="...")` |
| 中身ごと全件 (JSON) | `elab.experiments.all(full=True)` |
| 最新の実験ノートの ID | `elab.experiments.latest_id()` |
| カテゴリ名から ID | `elab.experiments.categories.id("計測")` |
| ステータス名から ID | `elab.experiments.statuses.id("予定")` |
| テンプレート名から ID | `elab.experiments.templates.id("計測試験")` |

### 1 件を操作する（`.entry(ID)` のあと）

| やりたいこと | コード | 詳しく |
| --- | --- | --- |
| 項目の値を読む | `.fields["項目名"]` | [2. entry と項目](/manual/02) |
| 項目の値を書く | `.fields.update({"項目名": 値})` | [2. entry と項目](/manual/02) |
| 項目に試料を入れて Link も作る | `.set_item_field_and_link(field_name=..., item_title=...)` | [6. リンクとタグ](/manual/06) |
| ファイルを添付 | `.files.upload("path")` | [5. 添付ファイルと画像](/manual/05) |
| 添付ファイルを全部 zip で保存 | `.files.download_all_zip("out.zip")` | [5. 添付ファイルと画像](/manual/05) |
| 本文に画像を追加 | `.images.append(...)` | [5. 添付ファイルと画像](/manual/05) |
| 本文の表を更新 | `.tables.update_horizontal([...], table_index=0)` | [9. HTML の表と Steps](/manual/09) |
| タグを追加 | `.tags.add(...)` | [6. リンクとタグ](/manual/06) |
| Resource とつなぐ | `.links.add_item(target_item_id=...)` | [6. リンクとタグ](/manual/06) |
| 閲覧権限を変える | `.permissions.set_read_base(...)` | [7. 権限](/manual/07) |
| 編集できないようにする | `.lock()` | [8. lock とタイムスタンプ](/manual/08) |
| lock 中の entry を書き換える | `with ....unlocked() as e:` | [8. lock とタイムスタンプ](/manual/08) |
| PDF などで保存 | `.download(experiment_title="...", file_path="output")` | [5. 添付ファイルと画像](/manual/05) |
| AI とのやりとり（Markdown）を本文の末尾に追記 | `.append_log(md, title="...")` | [18. AI とのやりとりを残す](/manual/18) |
| 追記した AI ログを読み返す | `.list_logs()` | [18. AI とのやりとりを残す](/manual/18) |

### コマンドから（Python を書かずに）

| やりたいこと | コマンド | 詳しく |
| --- | --- | --- |
| AI との会話を実験ノートに取り込む | `elabftw-log codex latest --experiment 101`（`markdown`・`claude-code`・`gemini`・`claude-ai`・`json` も） | [18. AI とのやりとりを残す](/manual/18) |
| AI から eLabFTW を読み書きする | `elabftw-mcp`（AI のアプリに登録する） | [16. MCP サーバー](/manual/16) |

## 迷ったときは

- まず [レシピ集](/recipes/create-per-measurement) に近いものがないか探してください。完成したスクリプトをコピーして使えます。
- 関数の一覧は [14. API 一覧](/manual/14) にあります。
- Jupyter Notebook なら、`elab.experiments.entry(exp_id).` まで入力して **Tab** キーを押すと、使える機能の候補が出ます。
