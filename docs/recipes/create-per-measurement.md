# 測定ごとに実験ノートを作る

## やりたいこと

試料ごとに、同じ形式の実験ノートをテンプレートから自動で作ります。
カテゴリ・ステータス・試料名などの metadata も、作るときにまとめて入れます。

## 完成スクリプト

```python
from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()
elab = elabftw_toolkit.client("your-team-name")

PROPOSAL_ID = "2026T0001"
SAMPLES = ["sampleA-300K", "sampleA-10K", "sampleB-300K"]

category_id = elab.experiments.categories.id("計測")
status_id   = elab.experiments.statuses.id("予定")

created = {}
for sample in SAMPLES:
    title = elabftw_toolkit.make_experiment_title(
        proposal_id=PROPOSAL_ID,
        sample_context=sample,
    )
    exp_id = elab.experiments.init(
        title=title,
        template_name="計測試験",
        category_id=category_id,
        status_id=status_id,
    )
    elab.experiments.entry(exp_id).fields.update({"description": sample})
    created[sample] = exp_id
    print(f"{title} -> ID {exp_id}")
```

実行すると、次のように作成された実験ノートの ID が表示されます。

```
2026T0001-sampleA-300K -> ID 101
2026T0001-sampleA-10K -> ID 102
2026T0001-sampleB-300K -> ID 103
```

## ポイント

- **名前から ID に変換する**：`categories.id("計測")` のように、eLabFTW の画面に出ている名前をそのまま使えます。数値の ID を調べる必要はありません。
- **ループの外で ID を取る**：カテゴリとステータスの ID は毎回同じなので、ループの前に 1 回だけ取ります。
- **タイトルの形をそろえる**：`make_experiment_title()` は `課題番号-試料情報` の形のタイトルを作ります。あとで検索しやすくなります。
- **項目は名前と値だけ書く**：`fields.update({"項目名": 値})` は、指定した項目だけを書き換えます。テンプレートで用意した他の項目や、項目の型・選択肢はそのまま残ります。
- **項目名の打ち間違いに気付ける**：テンプレートに無い項目名を書くと `ValueError` になります。`list(elab.experiments.entry(exp_id).fields)` で項目名の一覧を確認できます。
- **ID を取っておく**：`created` に試料名と ID を残しておくと、このあとファイルを添付するときに使えます。

::: warning 名前は環境に合わせて変える
`"計測"`、`"予定"`、`"計測試験"`、`"description"` は例です。eLabFTW に設定されているカテゴリ名・ステータス名・テンプレート名・項目名に置き換えてください。
:::

## 使っている関数

| 関数 | 詳しく |
| --- | --- |
| `categories.id()` / `statuses.id()` | [4. 作成とテンプレート](/manual/04) |
| `experiments.init()` | [4. 作成とテンプレート](/manual/04) |
| `fields.update()` | [2. entry と項目](/manual/02) |
