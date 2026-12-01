# metadata の全体像

eLabFTW の entry（実験ノート・Resource）には、本文や添付ファイルのほかに **metadata** という JSON があります。
このページでは、metadata の中に何があり、toolkit でどう扱い、どれに何を入れればよいかを説明します。
関数の細かい使い方は [2. entry と項目](/manual/02) にあります。

## 1 つの entry に入っているもの

![1 つの entry の metadata と、その外にあるもの](/diagrams/metadata.svg)

metadata の中には、役割の違う 3 つの置き場所があります。

| 置き場所 | 入れるもの | eLabFTW の画面 | toolkit での扱い |
| --- | --- | --- | --- |
| `extra_fields`（項目） | テンプレートで決めた項目の値と、型・単位・選択肢などの定義 | 入力欄として出る | `entry.fields` |
| `elabftw` | 項目のグループなど、eLabFTW が使う設定 | 項目のまとまりとして使われる | 書き換えずにそのまま残す |
| `structured_metadata`（構造化メタデータ） | 自由な形の入れ子のデータ | 項目欄には出ない | `entry.metadata.update_structured()` |

本文の表・添付ファイル・タグ・リンク・Steps は metadata の外にあり、それぞれ `entry.tables`・`entry.files`・`entry.tags`・`entry.links`・`entry.steps` で扱います。

## どれに入れるか

| 入れたいもの | 置き場所 |
| --- | --- |
| 試料名・純度・温度など、人が画面で見たり検索したりする値 | 項目 |
| 選択肢から選ぶ値、単位つきの数値 | 項目（型・単位・選択肢はテンプレートで決める） |
| 装置の設定値一式など、入れ子になった詳しいデータ | 構造化メタデータ |
| 人が読む測定条件の一覧 | 本文の表 |
| スペクトルや解析結果のファイル | 添付ファイル |
| 他のシステムやデータベースに渡すデータ | 項目と添付ファイルから MaiML を作る（[MaiML 連携のしくみ](/guide/maiml)） |

迷ったら、**人が見る値は項目、機械が読む詳しいデータは構造化メタデータ** と考えてください。

## 項目（extra_fields）を扱う

```python
entry = elab.items.entry(item_id)

entry.fields["purity"]                                  # 1 つ読む
entry.fields.update({"purity": "99.9", "form": "粉末"})  # まとめて書く
list(entry.fields)                                      # 項目名の一覧
entry.fields.units                                      # {項目名: 単位}
```

- 書いた項目の値だけが変わります。項目の型・単位・選択肢・グループ、構造化メタデータはそのまま残ります。
- テンプレートに無い項目名を書くと `ValueError` になります。項目は eLabFTW のテンプレートで先に作っておきます。
- 項目に Resource や実験ノートを入れる（リンク先にする）ときは `set_item_field_and_link()` などを使います（[6. リンクとタグ](/manual/06)）。

## 構造化メタデータを扱う

```python
entry = elab.experiments.entry(exp_id)

entry.metadata.update_structured({
    "schema_name": "example_experiment_metadata",
    "schema_version": "0.1.0",
    "measurement": {"beamline": "BL99XU", "technique": "XAFS"},
    "sample": {"id": "sample-001"},
})

entry.metadata.structured()          # 読む
entry.metadata.delete_structured()   # 消す
```

- 既定では metadata の `structured_metadata` という key に入ります。`metadata_key=` で別の key にもできます。ただし `extra_fields` や `elabftw` など、eLabFTW が使う key は指定できません。
- 既定（`overwrite=False`）では、今の内容に重ねて書きます（入れ子の中まで合わせる）。`overwrite=True` にすると、指定した内容で置き換えます。
- 中身の形は自由です。あとから読む人やプログラムのために、`schema_name` や `schema_version` のような「どういう形のデータか」を表す情報を入れておくと便利です。
- 平らな「キー = 値」の一覧との相互変換や、スキーマでの確かめは [structured_metadata の読み書き](/guide/structured-metadata) で説明しています。SPring-8 BENTEN の `metadata.all.yml` の例は [BENTEN のメタデータとスキーマ](/guide/benten-metadata) にあります。

## metadata 全体を扱う

項目や構造化メタデータの関数で足りないときは、metadata の JSON をそのまま読み書きできます。

```python
metadata = entry.metadata.get()
entry.metadata.update({...}, overwrite=False)
```

`overwrite=True` にすると metadata 全体を置き換え、項目の定義なども消えるので注意してください。

## 書き込む前に確かめる

項目の値がスキーマ（必須・型・選択肢・範囲などの決まり）に合っているかを、書き込む前に確かめることもできます。決まりは施設ごとに JSON や Excel で用意します。詳しくは [15. 確かめと計画](/manual/15) を、Excel での書き方は [Excel で書く](/manual/15#excel-で書く) を見てください。

## 次に読むページ

- [structured_metadata の読み書き](/guide/structured-metadata)：入れ子のメタデータの読み書き・@ のキーとの相互変換・スキーマでの確かめ
- [BENTEN のメタデータとスキーマ](/guide/benten-metadata)：SPring-8 BENTEN の `metadata.all.yml` とスキーマの実例
- [MaiML 連携のしくみ](/guide/maiml)：項目と添付ファイルから MaiML を作って外へ渡す
- [2. entry と項目](/manual/02)：`fields`・`metadata` の関数の使い方
- [15. 確かめと計画](/manual/15)：スキーマでの確かめと、書き込まずに試す方法
