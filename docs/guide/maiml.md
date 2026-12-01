# MaiML 連携のしくみ

eLabFTW に記録した試料や測定の情報を、MaiML（JIS K 0200）のファイルとして書き出すしくみを説明します。
関数の細かい使い方は [10. MaiML への書き出し](/manual/10) にあります。このページでは、全体の流れと「何がどこに入るか」をつかむことを目標にします。
eLabFTW 側でデータをどこに持つか（項目・構造化メタデータ・添付ファイル）は、先に [metadata の全体像](/guide/metadata) を読むとわかりやすくなります。

## MaiML とは

MaiML は、計測・分析のデータを装置やメーカーに依存しない形で記録するための XML 形式で、JIS K 0200 として規格になっています。
1 つのファイルは、次の 4 つの部分でできています。

| 部分 | 書くこと |
| --- | --- |
| document | 誰が・どの施設や装置で作った文書か |
| protocol | どういう手順で測るか（手順の流れと、試料・結果のひな形） |
| data | 実際に何を測り、何が得られたか（試料・条件・結果） |
| eventLog | 手順を実際に行った記録 |

## 考え方：eLabFTW が正本、MaiML は受け渡し用

- **正本は eLabFTW**：試料の情報や測定の記録は、ふだんどおり eLabFTW の項目（extra_fields）と添付ファイルに残します。
- **MaiML は必要なときに作る**：装置・施設・データベースのあいだで受け渡すときに、eLabFTW の内容から MaiML を作ります。eLabFTW の内容を直したら、作り直せば済みます。
- **対応は使う側が決める**：どの項目を MaiML のどの key にするか（対応表）は、施設や分野ごとに違います。toolkit は施設に依存しない部品だけを用意し、対応表はスクリプトに書きます。

## 何がどこに入るか

![eLabFTW から MaiML への対応](/diagrams/maiml.svg)

| eLabFTW 側 | MaiML の場所 | 使う部品 |
| --- | --- | --- |
| 施設・装置・作成者（スクリプトで指定） | document | `b.document()` |
| 測定の手順（試料 → 測定 → スペクトル） | protocol | `b.flow()`・`b.method()` |
| 試料の項目（化学式・重量など） | data の material の property | `FieldMap`・`props_from_fields()`・`b.material()` |
| 添付ファイル（スペクトルなど） | data の result の insertion（URI と SHA-256） | `insertions_from_uploads()`・`b.result()` |
| 測定をしたこと | eventLog の event | `b.event()` |
| entry の ID | 各要素の uuid | `stable_uuid()` |

`b` は `maiml.MaimlBuilder` で作る組み立て役です。上から順に呼んでいくと、MaiML の 4 つの部分ができあがります。

## 作るときの流れ

### 1. 対応表を決める

eLabFTW の項目名と、MaiML の key・型・単位・説明の対応を `FieldMap` で書きます。

```python
from elabftw_toolkit import maiml
from elabftw_toolkit.maiml import FieldMap as F

FMAP = [
    F("chemical_formula", "ex:chemical_formula", description="化学式"),
    F("calculated_mass", "ex:calculated_mass", "float", "mg", "計算重量"),
]
```

| 引数 | 意味 |
| --- | --- |
| 1 番目 | eLabFTW の項目名 |
| 2 番目 | MaiML の key（`ex:` のような接頭辞つき） |
| 3 番目 | 型（`string` / `float` / `int` / `uri` / `datetime`。省略すると `string`） |
| 4 番目 | 単位（省略すると、`props_from_fields()` に渡した eLabFTW の項目の単位を使う） |
| 5 番目 | 説明 |

単位が入るのは、型が `float` / `int` の項目だけです。値が空の項目は MaiML に入れません。

### 2. eLabFTW から読む

```python
SITE = "https://eln.example.org"

sample = elab.items.entry(34).raw()            # 試料（Resource）
measurement = elab.experiments.entry(12).raw()  # 測定（実験ノート）

fields = maiml.extra_fields(sample)            # {項目名: 値}
units = maiml.extra_field_units(sample)        # {項目名: 単位}
```

### 3. MaiML を組み立てる

```python
b = maiml.MaimlBuilder(namespaces={"ex": "https://example.org/ns#"})

# document: 誰が・どの装置で
b.document("exp_12", "測定 12",
           uuid=maiml.stable_uuid(SITE, "experiments", 12, "maiml"),
           owner=("ORG", "Example Org"), vendor=("FAC", "Example Facility"),
           instrument=("BL1", "Beamline 1"))

# protocol: 試料 →（測定）→ スペクトル という手順
b.flow("xas", places=[("sample", "試料"), ("spec", "スペクトル")],
       transitions=[("meas", "測定")],
       arcs=[("place-sample", "tr-meas"), ("tr-meas", "place-spec")])
b.method("XAS", "X 線吸収分光",
         materials=[("sample", "試料")], results=[("spec", "スペクトル")])

# data: 試料の項目と、測定で得たファイル
b.material("mat-sample", "sample", sample["title"],
           props=maiml.props_from_fields(fields, FMAP, units),
           uuid=maiml.stable_uuid(SITE, "items", 34))
b.result("res-spec", "spec", "spectrum",
         insertions=maiml.insertions_from_uploads(measurement, "ex:data/", base=SITE))

# eventLog: 測定をした記録
b.event("meas", with_results=True)
```

### 4. 書き出して確かめ、eLabFTW に残す

```python
result = maiml.dump_and_validate(b.build(), "exp12.maiml", namespaces=b.namespaces)
assert result.ok, result

elab.experiments.entry(12).files.upload("exp12.maiml")
```

`insertions_from_uploads()` が MaiML に入れるのは、eLabFTW が SHA-256 を記録している添付ファイルだけです。

`dump_and_validate()` は、ファイルを書き出したあと、MaiML のスキーマに合っているかを確かめます。書き出したファイルを元の実験ノートに添付しておけば、どの記録から作った MaiML かがあとでわかります。

## よくある疑問

::: details uuid はどう決まる？
`stable_uuid(SITE, "items", 34)` は、eLabFTW の URL と entry の種類・ID から、毎回同じ uuid を作ります。同じ試料は、どのファイルに何度書き出しても同じ uuid になるので、別々の MaiML ファイルどうしを機械的につなげられます。
:::

::: details 日本語の名前や空白はそのまま使える？
MaiML の name には使えない文字があります。toolkit は名前を `qname()` で使える形に直し、元の名前は description に残します。
:::

::: details PaNET などの外部の語彙を使いたい
key の接頭辞と URI の値で埋め込みます。たとえば `b.uri("ex:technique", "http://purl.org/pan-science/PaNET/PaNET01196")` を `b.method(..., properties=[...])` に渡します。
:::

::: details 別の MaiML ファイルとつなぎたい
`b.parent(uuid, path)` で親の文書（uuid と SHA-256）を指し、`b.document(..., parents=[...])` に渡します。
:::

## インストール

MaiML の書き出しには追加のパッケージ（`pymaiml`）が必要です。

```bash
python -m pip install -e ".[maiml]"
```

## 次に読むページ

- [10. MaiML への書き出し](/manual/10)：部品ごとの使い方と注意点
- [11. よくある作業の手順集](/manual/11)：まとめて書き出すときの手順
