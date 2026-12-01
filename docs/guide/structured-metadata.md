# structured_metadata の読み書き

**structured_metadata**（構造化メタデータ）は、entry の metadata の中に置く、形が自由な入れ子の JSON です。
装置の設定一式や、測定ごとのメタデータファイル（YAML・JSON）を、項目に分けずにそのまま持たせたいときに使います。
このページでは、読み書きのしかた、平らな「キー = 値」の一覧との相互変換、スキーマでの確かめを順に説明します。

metadata の中の置き場所の違い（項目・構造化メタデータ・eLabFTW の設定）は [metadata の全体像](/guide/metadata) を見てください。
SPring-8 BENTEN のメタデータ（`metadata.all.yml`）とそのスキーマは [BENTEN のメタデータとスキーマ](/guide/benten-metadata) にまとめています。

## 読む・書く・消す

```python
entry = elab.experiments.entry(101)

md = entry.metadata.structured()                 # 読む（無ければ None）

entry.metadata.update_structured({               # 書く（既定は今の内容に重ねる）
    "measurement": {"method": {"sub_category": "XAFS"}},
})
entry.metadata.update_structured(md, overwrite=True)   # 置き換える
entry.metadata.delete_structured()               # 消す
```

| 書き方 | 動き |
| --- | --- |
| `overwrite=False`（既定） | 今の内容に重ねる。入れ子の辞書は中まで合わせ、指定したキーだけが変わる |
| `overwrite=True` | 渡した内容で丸ごと置き換える。渡さなかったキーは消える |

- 項目（extra_fields）や eLabFTW の設定は変わりません。
- YAML のファイルから入れるときは `yaml.safe_load()` で dict にしてから渡します。
- 日付は YAML では日時の型に読まれることがあります。JSON に入れるので、文字列にそろえておくと確かです。
- lock された entry に書くときは `with entry.unlocked(): …` の中で書きます（[8. lock とタイムスタンプ](/manual/08)）。

## 平らな「キー = 値」の一覧と相互変換する

入れ子のままだと、表に並べたり、1 つの値を指して話したりしにくいことがあります。
そのときは、入れ子を **@ のキー** の一覧に平らにします。辞書の階層は `@`、配列の要素は `.0`、`.1` でつなぎます。

```python
from elabftw_toolkit import benten_schema as bs

md = {"data_info": {"facility": "SPring-8"},
      "sample": [{"chemical_formula": "Ag2O"}, {"chemical_formula": "BN"}]}

rows = bs.flatten_at(md)
# [("@data_info@facility", "SPring-8"),
#  ("@sample.0@chemical_formula", "Ag2O"),
#  ("@sample.1@chemical_formula", "BN")]

bs.unflatten_at(rows) == md        # True（元の入れ子に戻る）
bs.unflatten_at(dict(rows))        # {キー: 値} の dict からも戻せる
```

- 値の型（数値・文字列）はそのまま残ります。ただし `None` は `""` になるので、戻しても `None` にはなりません。
- @ のキーで 1 か所だけ直して戻す、という使い方ができます。

```python
rows = dict(bs.flatten_at(md))
rows["@sample.0@chemical_formula"] = "Ag2CO3"
entry.metadata.update_structured(bs.unflatten_at(rows), overwrite=True)
```

この書き方は SPring-8 BENTEN の entry 本文の表と同じです（名前に `benten_schema` とあるのはそのため）。BENTEN 以外のデータにもそのまま使えます。

## スキーマのパスと対応させる

スキーマ（どのキーが必須か・型・選択肢）では、配列の要素を番号ではなく `[]` で書きます。
@ のキーからスキーマのパスへは `path_of()` で変換します。

| 書き方 | 例 | 使うところ |
| --- | --- | --- |
| @ のキー | `@sample.0@chemical_formula` | 平らな一覧、entry の本文の表 |
| スキーマのパス | `sample[].chemical_formula` | スキーマの定義、確かめの結果の `path` |
| BENTEN の Key name | `@sample.chemical_formula` | BENTEN のスキーマの Excel |

```python
bs.path_of("@sample.0@chemical_formula")        # "sample[].chemical_formula"
bs.key_to_path("@sample.chemical_formula")      # "sample[].chemical_formula"（Excel の Key name から）

schema = bs.load_schema()
for key, value in bs.flatten_at(md):
    item = schema["items"].get(bs.path_of(key))   # その値のスキーマの定義（無ければ None）
```

## スキーマで確かめる

`validate()` は、structured_metadata がスキーマに合っているかを確かめ、問題を一覧で返します。

```python
schema = bs.load_schema()                        # 同梱の BENTEN スキーマ（自分のスキーマのパスも渡せる）
for p in bs.validate(md, schema):
    print(p["kind"], p["path"], p["value"], p["detail"])
```

| 問題の種類 | 意味 |
| --- | --- |
| `unknown` | スキーマに無いキー |
| `local` | スキーマに無いが、トップの `local:` の下（施設ごとの独自項目として許す） |
| `required` | 必須の欠け。配列の中の必須は、配列がある要素ごとに確かめる |
| `type` | 型の違い（数値・整数・日付・文字列。入れ子の辞書が入っているのも型の違い） |
| `enum` | 選択肢に無い値 |
| `array` | 配列のはずが配列でない、またはその逆 |

### 自分のスキーマを使う

スキーマは JSON か Excel で用意します。JSON の最小の形は次のとおりです（`items` のキーがスキーマのパス）。

```json
{
  "source": "my_schema_v1",
  "items": {
    "measurement.method.sub_category": {"key": "@measurement@method@sub_category", "option": "required",
                                         "type": "keyword", "enum": ["XAFS", "HAXPES"]},
    "measurement.date.start_time":     {"key": "@measurement@date@start_time", "option": "optional",
                                         "type": "date", "enum": []},
    "sample":                          {"key": "@sample", "option": "optional", "type": "array", "enum": []},
    "sample[].chemical_formula":       {"key": "@sample.chemical_formula", "option": "required",
                                         "type": "keyword", "enum": []}
  }
}
```

| 項目 | 値 |
| --- | --- |
| `option` | `required`（必須）・`optional`・`automatic` |
| `type` | `keyword`・`text`（文字列）、`double`（数値）、`integer`・`long`（整数）、`date`（`2026-12-02` や `2026-12-02 10:30:00`）、`array` |
| `enum` | 選べる値の一覧（空なら問わない） |

Excel で書くときは BENTEN のスキーマと同じ形にします（シートと列は [BENTEN のメタデータとスキーマ](/guide/benten-metadata#スキーマの-excel-と-json) を参照）。

```python
schema = bs.load_schema("my_schema_v1.json")     # .xlsx も読める（openpyxl が要る）
bs.to_json_schema(schema)                        # VS Code などで使う JSON Schema（コマンドは export-jsonschema）
```

YAML を VS Code で書きながら確かめる方法は [BENTEN のメタデータとスキーマ](/guide/benten-metadata#vs-code-で確かめる書いている途中に) にあります（自分のスキーマでも同じ）。

### ファイルをまとめて確かめる

`metadata.all.yml` のような YAML をフォルダごと確かめるときはコマンドで（PyYAML が要る: `pip install 'elabftw-toolkit[benten]'`）。

```bash
python -m elabftw_toolkit.benten_schema check <フォルダか .yml> [--schema my_schema_v1.json] [--json 結果.json] [--xlsx 結果.xlsx]
```

問題の種類・項目ごとに、何件のファイルに出たかと値の例をまとめて出します。`--xlsx` を付けると結果を Excel にまとめます（見本は [BENTEN のメタデータとスキーマ](/guide/benten-metadata#見本のファイル)）。

## AI（MCP）から使う

MCP サーバー（[16. MCP サーバー](/manual/16)）には、同じことをする道具があります。

| 道具 | すること |
| --- | --- |
| `get_structured_metadata` | 入れ子の JSON と @ のキーの一覧の両方で返す |
| `validate_structured_metadata` | entry の、または書く前の dict をスキーマで確かめる |
| `set_structured_metadata` | 書く（既定は重ねる、`overwrite=true` で置き換え） |

「この YAML を入れる前にスキーマで確かめて、問題なければ測定 101 に入れて」のように頼めます。

## 次に読むページ

- [BENTEN のメタデータとスキーマ](/guide/benten-metadata)：実例・キーの書き方・BENTEN スキーマの中身
- [metadata の全体像](/guide/metadata)：項目と構造化メタデータの使い分け
- [15. 確かめと計画](/manual/15)：項目（extra_fields）をスキーマで確かめる
