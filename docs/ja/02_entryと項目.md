# 2. entry と項目（fields・metadata・structured）

1 件の Experiment / Resource item を読み書きする方法です。多くの場合は `entry.fields` だけで足ります。

## まずはこれだけ

```python
entry = elab.items.entry(5)           # 実験ノートなら elab.experiments.entry(12)

entry.fields["purity"]                # 項目（extra_fields）の値を読む
entry.fields.update({"purity": "99.9%", "form": "粉末"})   # まとめて書く
```

lock されている entry を書き換えるときは `with entry.unlocked():` で囲みます（[8. lock とタイムスタンプ](08_lockとタイムスタンプ.md)）。

## 項目（extra_fields）を読み書きする: `entry(id).fields`

`entry(id).fields` で、extra_fields（eLabFTW の「項目」）を `{項目名: 値}` の dict のように扱えます。書き込みは `metadata.update()` を通すので、他の metadata（structured_metadata、group、項目の型・選択肢・単位など）はそのまま残ります。

```python
f = elab.items.entry(item_id).fields   # ここで metadata を 1 回取得する
f["purity"]                            # 値（無い項目は KeyError）
f.get("lot_number", "")                # 無ければ既定値
f.units                                # {項目名: 単位}（単位のある項目だけ）
f.definitions                          # extra_fields そのもの {項目名: {"type", "value", "unit", ...}}
dict(f)                                # {項目名: 値}

f.update({"purity": "99.9%", "form": "粉末"})   # まとめて書き込む（取得 1 回・PATCH 1 回）
f["purity"] = "99.99%"                          # 1 項目だけ書き込む
```

### オプションと注意

- 既定（`strict=True`）では、entry に無い項目を書くと `ValueError` になります。`f.update({...}, strict=False)` なら値だけの項目として足します（型などの定義も入れるときは `metadata.update()` を使います）。
- `entry(id).fields` は取るたびに新しい写しになります。同じ `f` を使い続けると、他で変わった値は見えません（`f.refresh()` で読み直します）。

### 取得済みの entry（dict）から読む

`elab.items.all()` や `entry.raw()` で取得済みの entry（API v2 の JSON）からは、次の関数で読めます。

```python
x = elab.items.entry(item_id).raw()
elabftw_toolkit.extra_fields(x)        # {項目名: 値}（値の無い項目は None）
elabftw_toolkit.extra_field_units(x)   # {項目名: 単位}
elabftw_toolkit.metadata_of(x)         # metadata の dict（JSON 文字列なら読み込む）
```

## entry を API の JSON のまま読む・属性を書く: `raw()` / `patch()`

```python
x = elab.experiments.entry(experiment_id).raw()   # API v2 の JSON（dict）
x["title"], x["locked"], x["uploads"], x["items_links"]

elab.experiments.entry(experiment_id).patch(body="<p>本文</p>")   # 属性をそのまま PATCH
elab.items.entry(item_id).patch(title="新しい表題")
elab.items.entry(item_id).patch(metadata=new_metadata)           # dict は JSON 文字列にして送る（metadata 全体の置き換え）
```

- `raw()` には metadata（JSON 文字列）、uploads、items_links、experiments_links、tags、locked なども入ります。`elab.experiments.raw(id)` / `elab.items.raw(id)` も同じものを返します。
- `patch(metadata=...)` は metadata 全体の置き換えです。一部だけ変えるときは `fields.update()` か `metadata.update()` を使います。
- entry の ID は `entry.id` で取れます（`experiment_id` / `item_id` も使えます）。

## metadata の取得・更新: `entry(id).metadata`

Experiment と Resource / Database item のどちらも、同じ書き方で metadata を扱えます。

```python
metadata = elab.experiments.entry(experiment_id).metadata.get()
print(metadata)

metadata_update = {
    "extra_fields": {
        "description": {
            "value": "実験ノート更新",
        },
    },
}

updated_metadata = elab.experiments.entry(experiment_id).metadata.update(
    metadata_update,
    overwrite=False,
    strict_extra_fields=True,
)
```

Resource / Database item でも同じです。

```python
metadata = elab.items.entry(item_id).metadata.get()

updated_metadata = elab.items.entry(item_id).metadata.update(
    {"extra_fields": {"description": {"value": "リソース更新"}}},
    overwrite=False,
    strict_extra_fields=True,
)
```

### オプション

| 引数 | 意味 |
| --- | --- |
| `overwrite=False`（推奨） | 既存の metadata に重ねて更新する |
| `overwrite=True` | metadata 全体を置き換える（他の項目・定義が消えるので注意） |
| `strict_extra_fields=True` | 既存 metadata に無い `extra_fields` を更新しようとするとエラーにする。template の定義を意図せず壊したくないときに使う |

## structured metadata を扱う

`extra_fields` とは別に、任意の構造化データを metadata の top-level key に保存できます。既定では `metadata["structured_metadata"]` を使います（`metadata_key=` で別の key にできます）。

```python
structured_metadata = {
    "schema_name": "example_experiment_metadata",
    "schema_version": "0.1.0",
    "proposal": {"id": "2026T0001"},
    "measurement": {"beamline": "BL99XU", "technique": "XAFS"},
    "sample": {"id": "sample-001"},
}

# 更新
elab.experiments.entry(experiment_id).metadata.update_structured(structured_metadata, overwrite=False)
elab.items.entry(item_id).metadata.update_structured(structured_metadata, overwrite=False)

# 取得
structured = elab.experiments.entry(experiment_id).metadata.structured()
item_structured = elab.items.entry(item_id).metadata.structured()

# 削除
elab.experiments.entry(experiment_id).metadata.delete_structured()
elab.items.entry(item_id).metadata.delete_structured()
```

- `overwrite=False` のときは既存の structured metadata と deep merge します。
- `overwrite=True` のときは、指定した内容で置き換えます（古い key は残りません）。

## category / status を取得・更新する

```python
exp = elab.experiments.entry(experiment_id)

exp.category()          # {"id": ..., "title": ...}
exp.category_id()
exp.category_title()

exp.status()            # {"id": ..., "title": ...}
exp.status_id()
exp.status_title()

exp.set_category(category_title="計測")
exp.set_status(status_title="進行中")
```

Resource / Database item でも同じです。

```python
item = elab.items.entry(item_id)
item.category_title()
item.set_category(category_title="試料")
item.set_status(status_title="使用中")
```

`set_category()` / `set_status()` には `category_id` / `status_id` を直接指定することもできます。ID と title を同時に指定することはできません。

## 注意

- `overwrite=True` は既存 metadata 全体を置き換えます。通常は `overwrite=False` にしてください。
- 項目名は eLabFTW の画面に出る名前と完全に同じにします（全角・半角、空白に注意）。無い項目名は `KeyError`（読むとき）/ `ValueError`（書くとき）になります。

次は [3. 一覧と検索](03_一覧と検索.md) へ。
