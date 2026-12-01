# 試料 (Resource) と実験ノートをつなぐ

## やりたいこと

eLabFTW の Resource に登録してある試料を名前で探して、実験ノートとつなぎます (Link)。
つないでおくと、eLabFTW の画面で実験ノートから試料のページへ、試料から実験ノートへ移動できます。

## 完成スクリプト

```python
from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()
elab = elabftw_toolkit.client("your-team-name")

EXP_ID = 101
SAMPLE_NAME = "sampleA"

sample = elab.items.query.first(
    title_contains=SAMPLE_NAME,
    category_title="試料",
)
sample_id = int(sample["id"])
print(f"見つかった試料: {sample['title']} (ID {sample_id})")

elab.experiments.entry(EXP_ID).links.add_item(target_item_id=sample_id)
```

## ポイント

- **Resource は `elab.items`**：実験ノートは `elab.experiments`、試料や装置などの Resource は `elab.items` です。探し方は同じです。
- **`first()` は 1 件だけ返す**：検索結果の先頭 1 件を返します。見つからないときはエラーになるので、名前の間違いにすぐ気付けます。
- **カテゴリで絞る**：`category_title="試料"` を付けると、同じ名前を含む別の種類の Resource を拾わずに済みます。
- **つなぐのは実験ノート側から**：`entry(実験ノートID).links.add_item(試料ID)` の順です。

::: tip 項目にも試料を入れたいとき
テンプレートに試料を選ぶ項目（items 型）があるなら、`set_item_field_and_link()` で項目への記入とリンクを一度にできます。title は完全一致で探します。

```python
elab.experiments.entry(EXP_ID).set_item_field_and_link(
    field_name="sample_id",
    item_title="sampleA",
    item_category_title="試料",
)
```
:::

::: details 候補が複数ありそうなとき
`first()` の代わりに `search()` を使うと、条件に合うものを表で全部確認できます。

```python
candidates = elab.items.query.search(
    title_contains=SAMPLE_NAME,
    category_title="試料",
)
candidates[["id", "title"]]
```
:::

## 使っている関数

| 関数 | 詳しく |
| --- | --- |
| `items.query.first()` / `search()` | [3. 一覧と検索](/manual/03) |
| `links.add_item()` | [6. リンクとタグ](/manual/06) |
| `set_item_field_and_link()` | [6. リンクとタグ](/manual/06) |
