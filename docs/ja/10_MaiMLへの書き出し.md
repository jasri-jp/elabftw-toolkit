# 10. MaiML（JIS K 0200）への書き出し

eLabFTW の entry から MaiML（XML）ファイルを作ります。

eLabFTW の metadata は JSON（extra_fields）が正本です。MaiML は、そこから作って装置・施設・データベースのあいだで渡す・つなぐための形式として扱います（XML 用の metadata 欄は作りません）。`elabftw_toolkit.maiml` は施設に依存しない部品だけを持ち、どの項目をどの MaiML の key にするか（対応表）は使う側が決めます。

## インストール

```bash
pip install "elabftw-toolkit[maiml]"   # pymaiml（MaiML-Schema-1_0 の検証つき）
```

開発中のリポジトリなら `python -m pip install -e ".[maiml]"` です。

## 最小の例

```python
from elabftw_toolkit import maiml
from elabftw_toolkit.maiml import FieldMap as F

SITE = "https://eln.example.org"
FMAP = [F("chemical_formula", "ex:chemical_formula", description="化学式"),
        F("calculated_mass", "ex:calculated_mass", "float", "mg", "計算重量")]

entry = elab.experiments.entry(12).raw()      # eLabFTW の entry（dict。API v2 の JSON）
fields = maiml.extra_fields(entry)

b = maiml.MaimlBuilder(namespaces={"ex": "https://example.org/ns#"})
b.document("exp_12", "測定 12", uuid=maiml.stable_uuid(SITE, "experiments", 12, "maiml"),
           owner=("ORG", "Example Org"), vendor=("FAC", "Example Facility"), instrument=("BL1", "Beamline 1"))
b.flow("xas", places=[("sample", "試料"), ("spec", "スペクトル")], transitions=[("meas", "測定")],
       arcs=[("place-sample", "tr-meas"), ("tr-meas", "place-spec")])
b.method("XAS", "X 線吸収分光", materials=[("sample", "試料")], results=[("spec", "スペクトル")],
         properties=[b.uri("ex:technique", "http://purl.org/pan-science/PaNET/PaNET01196")])
b.material("mat-sample", "sample", entry["title"], props=maiml.props_from_fields(fields, FMAP),
           uuid=maiml.stable_uuid(SITE, "items", 34))
b.result("res-spec", "spec", "spectrum", insertions=maiml.insertions_from_uploads(entry, "ex:data/", base=SITE))
b.event("meas", with_results=True)
result = maiml.dump_and_validate(b.build(), "exp12.maiml", namespaces=b.namespaces)
assert result.ok, result
```

## ポイント

- `stable_uuid()` は ELN の entry から決まる uuid（UUIDv5）です。同じ試料はどのファイルでも同じ uuid になり、ファイル・装置をまたいで機械的につながります。
- owner・vendor・instrument・creator の uuid は、役割と id から決まります（`stable_uuid(ENTITY_UUID_BASE, "vendor", "SPring-8")` など）。同じ施設・装置は、どのファイルでも同じ uuid です。
- 別の MaiML 文書を親として指すときは `b.parent(uuid, path, key)`（uuid＋SHA-256）を `document(parents=[...])` に渡します。
- 外部語彙（PaNET・MatVoc など）は、key の接頭辞と URI の値で埋め込みます（`b.uri(...)`）。語彙を既存のものを土台に足す進め方と、AI に対応表を作らせるときの注意は [17 章](17_AIと一緒に作る.md) にまとめています。
- MaiML の name は xs:QName なので、日本語の名前や空白・括弧は `qname()` で置き換え、元の名前は description に残します。
- 書き出した .maiml は `elab.experiments.entry(id).files.upload(path)` で entry に添付して残せます。
- `maiml.extra_fields` / `extra_field_units` は `elabftw_toolkit.extra_fields` / `extra_field_units` と同じものです。

## 読む

書き出した MaiML（ほかの施設・装置の MaiML も）の中身を、dict にまとめて読めます（pymaiml は要りません）。

```python
from elabftw_toolkit import maiml

r = maiml.read("xafs_exp1563.maiml")          # パス・bytes・XML の文字列
r["document"]["parents"]                      # [{"key": "benten:master_sample", "uuid": "461c…"}]
[m["name"] for m in r["materials"]]           # ["MnSb_Q1562", "MnSb_一覧未記載_Lot3640375"]
r["results"][0]["insertions"]                 # [{"uri": "benten:…/….txt", "format": "txt", "hash": "…"}, …]
```

返すのは `document`（uuid・名前・日付・作成者・所有者・装置・親文書）、`methods`、`materials`・`conditions`・`results`
（property は `{key, value, units, description}`、材料のもとは `made_from`、結果の参照ファイルは `insertions`）、`events`（eventLog）。
MCP サーバーの `read_maiml` は、entry に添付された MaiML をこれで読みます。

## 確かめる（ファイルと、ファイルの間のつながり）

MaiML は、原料 → 測定試料 → 測定のように、別のファイルを親として指してつながります。
1 つのファイルの中は XSD で確かめられますが、ファイルをまたぐつながりは XSD では確かめられません。`check` は両方を見ます。

```bash
python -m elabftw_toolkit.maiml check <フォルダか .maiml> [--json 結果.json] [--info] [--no-schema]
```

| 確かめること | 見るもの | 種類 |
| --- | --- | --- |
| XSD に合っているか、ファイルの中の参照（`ref`）の先があるか | pymaiml（入っていれば） | error・warning・info（`--info` で出す） |
| 親（`<parent>`）の uuid の文書があるか | 指定したフォルダ（1 つのファイルなら、そのファイルのあるフォルダ） | `parent-missing`（warning。ほかの場所にあるかもしれない） |
| 親のファイルが、子を作ったあとに変わっていないか | 親の `<hash>`（SHA-256） | `parent-hash`（error） |
| 親と同じ uuid の material が、同じ名前・同じ値か | material の name と property | `material-differs`（warning） |

結果は `ファイル:行:桁: error: メッセージ [種類]` の形で出ます（下の VS Code のタスクでそのまま読めます）。error があると終了コードは 1 です。
Python からは `maiml.check(["フォルダ"])` で、`[{file, line, level, code, message}]` が返ります。

### BENTEN の例：原料 → 測定試料 → 測定

SPring-8 BENTEN の XAFS 標準試料では、原料ごとのハブ（`master765.maiml`）と、測定ごとの MaiML（`xafs_exp1000.maiml`）を作っています。

```
master765.maiml（原料のハブ）            xafs_exp1000.maiml（測定）
  document uuid 1909870d…        ◀──     <parent key="benten:master_sample"> uuid 1909870d…・hash（SHA-256）
  material mat-raw  uuid e4e61c23… ═══    material mat-raw    uuid e4e61c23…（購入元・型番・化学式・MatVoc）
                                          material mat-pellet（測定試料）──instanceRef──▶ mat-raw
                                          condition・result（スペクトル・メタデータのファイル）
```

- 測定の `<parent>` は、ハブの文書の uuid と、ハブのファイルの SHA-256 を持つ
- 測定の中の原料（`mat-raw`）は、ハブの原料と同じ uuid・同じ中身
- 測定試料（`mat-pellet`、ペレットや箔）は、`instanceRef` で原料を指す

公開用に書き出した 3,045 ファイル（XAFS の測定 2,245・HAXPES の測定 37・原料のハブ 763）を確かめると、XAFS の測定の親はすべて見つかり、error・warning は 0 件でした。
試しに壊すと、次のように出ます。

| 壊し方 | 出るもの |
| --- | --- |
| 測定試料の `instanceRef` の先を `mat-rav` に | `REF-01`（error。参照先の id が無い） |
| 測定の中の原料の型番を書き換える | `material-differs`（型番 `benten:model_number` が違う） |
| `<parent>` の uuid を書き換える | `parent-missing` |
| ハブの購入元を、測定を作ったあとに直す | `parent-hash`（error）と `material-differs`（購入元） |

ハブを直したら、そのハブを指す測定の MaiML も書き出し直す、という決まりをこれで確かめられます。

## 置き場をまたいでつなぐ（集める・確かめる・図で見る）

MaiML のファイルは、1 か所にまとまっているとは限りません。ELN の entry の添付、共有ドライブのフォルダ、公開用の置き場、ほかの施設や装置の PC などに散らばります。
それでもつながりは失われません。ファイルは**場所ではなく uuid で**互いを指しているからです。

- 文書の uuid（`<document><uuid>`）は、その文書を表す、どこでも同じ名前です（`stable_uuid()` で ELN の entry から決めれば、何度作り直しても同じ）。
- 子は `<parent>` に親の uuid と SHA-256 を書きます。親がどのフォルダにあっても uuid で見つけられ、SHA-256 で「子を作ったあとに変わっていないか」が分かります。
- 同じ原料は、どのファイルでも同じ material の uuid です。

なので、散らばったファイルを「読める所に集めて、uuid で引く」だけで、つながりを確かめたり図にしたりできます。

### 1. 集める

置き場ごとにフォルダを用意します（コピーでも、共有ドライブのフォルダをそのまま指してもかまいません）。

| 置き場 | 集め方の例 |
| --- | --- |
| ELN の添付 | `entry.files.download(...)`（[5 章](05_添付ファイルと画像.md)）で、フォルダに落とす |
| 共有ドライブ・ほかの PC | そのフォルダをそのまま指す |
| 公開用の置き場 | 書き出したフォルダ（BENTEN では `maiml/`） |

同じ文書（同じ uuid）が何か所にあってもかまいません。1 つの文書として数え、ほかの場所のものは「写し」として、中身が同じか（バイト単位で比べて）を出します。

### 2. 確かめる

確かめたいフォルダを並べ、親を探すだけのフォルダは `--context` に渡します。

```bash
# ELN から落とした測定を確かめる。親（原料のハブ）は共有ドライブと公開用の置き場から探す
python -m elabftw_toolkit.maiml check ELN_測定 --context 共有ドライブ_原料 公開
```

`--context` を付けないと、親を探すのは確かめるフォルダの中だけなので、ほかの置き場にある親は `parent-missing`（warning）になります。

### 3. 図で見る（`graph`）

`graph` は、渡したフォルダごとに枠で囲み、親 → 子の矢印で結んだ図を [Mermaid](https://mermaid.js.org/) で書き出します。

```bash
python -m elabftw_toolkit.maiml graph 共有ドライブ_原料 ELN_測定 公開 --materials -o graph.md
python -m elabftw_toolkit.maiml graph <フォルダ…> --focus ELN_測定/xafs-bl14b2-as-k-111-znas2.maiml   # その文書とつながるものだけ
python -m elabftw_toolkit.maiml graph <フォルダ…> --json graph.json                                   # つながりを JSON に
```

BENTEN の ZnAs₂ の原料のハブと、それを親に持つ 3 つの測定を、3 つの置き場に分けて置いた例です（ハブは共有ドライブと公開の両方にある）。

```mermaid
flowchart LR
  subgraph p0["ELN_測定"]
    d1["BL14B2_XAFS_ZnAs2_As_K-edge_Si111_20231120<br/>xafs-bl14b2-as-k-111-znas2.maiml"]
    d2["BL14B2_XAFS_ZnAs2_As_K-edge_Si311_20231121<br/>xafs-bl14b2-as-k-311-znas2.maiml"]
  end
  subgraph p1["公開"]
    d3["BL14B2_XAFS_ZnAs2_Zn_K-edge_Si311_20141206<br/>xafs-bl14b2-zn-k-311-znas2.maiml"]
  end
  subgraph p2["共有ドライブ_原料"]
    d0["ZnAs2_Q1791<br/>hub-ecdbd503-1bbf-5912-8d47-18c0c8c86488.maiml<br/>ほかに 1 か所（同じ中身）"]
  end
  d0 -->|"benten:master_sample"| d1
  d0 -->|"benten:master_sample"| d2
  d0 -->|"benten:master_sample"| d3
  m0(["ZnAs2_Q1791"]):::material
  m0 -.- d0
  m0 -.- d1
  m0 -.- d2
  m0 -.- d3
  m1(["ZnAs2_一覧未記載_Lot3864861"]):::material
  m1 -.- d1
  m1 -.- d2
  classDef missing stroke-dasharray: 5 5,stroke:#c00,color:#c00
  classDef material fill:#eef6ee,stroke:#5a5
```

このページでは図にならず文字のまま見えます。図で見るには、`-o graph.md` で書いたファイルを GitHub・GitLab に置くか、VS Code の Markdown のプレビュー（Mermaid の拡張を入れる）か、[Mermaid Live Editor](https://mermaid.live/) に貼ります。

| 図の中 | 意味 |
| --- | --- |
| 枠 | 渡したフォルダ（置き場）。名前は、全部の置き場に共通の親フォルダから下の部分 |
| 箱 | 文書（名前とファイル名）。「ほかに n か所（同じ中身）」は同じ uuid の写しがあること。「⚠ 中身が違う」なら、どれかが古い |
| 実線の矢印 | 親 → 子。親が見つかり、SHA-256 も合っている。矢印の字は `<parent>` の key |
| 「⚠ hash」の矢印 | 子を作ったあとに親が変わった（`check` の `parent-hash`）。子を書き出し直す |
| 点線の矢印 | 親に SHA-256 が無い（「hash なし」）か、親が見つからない（赤い点線の箱「見つからない」） |
| 緑の丸（`--materials`） | 2 つ以上の文書に出てくる material（同じ uuid）。点線でその文書と結ぶ |

ファイルが多いと図は読めなくなります（BENTEN の公開用の 3,045 ファイルでも `graph` そのものは数秒で終わります）。全体は `--json` の数（`documents`・`links` の `status` ごとの件数・`copies`）で見て、図は `--focus` で 1 つの文書とつながるものに絞ります。

Python からは次のとおりです。

```python
from elabftw_toolkit import maiml

g = maiml.graph(["共有ドライブ_原料", "ELN_測定", "公開"], focus=None)
g["places"]      # 置き場（フォルダ）の一覧
g["documents"]   # [{uuid, name, file, place, copies: [{file, place, same}]}]
g["links"]       # [{child, parent, key, status}]   status: ok / hash-differs / no-hash / missing
g["materials"]   # 2 つ以上の文書に出てくる material: [{uuid, name, documents}]
print(maiml.to_mermaid(g, materials=True))
```

MCP サーバーでも、同じことを `check_maiml`・`maiml_graph` で聞けます（[16 章](16_MCPサーバー.md)）。

### VS Code で確かめる

2 つを組み合わせます。

| 何で | 分かること | いつ |
| --- | --- | --- |
| XML 拡張（Red Hat の **XML**、`redhat.vscode-xml`）＋ MaiML の XSD | XSD に合っているか（形・必須・参照の先） | 開いている間ずっと |
| タスク（`check` を呼ぶ） | 上の表のすべて（ファイルをまたぐつながりも） | タスクを動かしたとき |

**1. XML 拡張に XSD を結びつける**：XSD の場所は `python -m elabftw_toolkit.maiml xsd` で分かります（pymaiml に入っているもの）。
作業フォルダの `.vscode/settings.json` に書きます。
VS Code は、信頼していないフォルダ（左下に **Restricted Mode** と出る）ではこの設定を読まないので、左下を押して **Trust** を選びます。

```json
{
  "files.associations": { "*.maiml": "xml" },
  "xml.fileAssociations": [
    { "pattern": "**/*.maiml",
      "systemId": "C:/Users/<名前>/miniconda3/envs/elabftw/Lib/site-packages/pymaiml/schema/MaiML-Schema-1_0/maiml.xsd" }
  ]
}
```

**2. タスクを足す**：`.vscode/tasks.json` に書き、`Ctrl+Shift+P` →「Tasks: Run Test Task」で動かします。

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "MaiML: つながりを確かめる",
      "type": "process",
      "command": "C:/Users/<名前>/miniconda3/envs/elabftw/python.exe",
      "args": ["-m", "elabftw_toolkit.maiml", "check", "${workspaceFolder}"],
      "problemMatcher": {
        "owner": "maiml",
        "fileLocation": "absolute",
        "pattern": {
          "regexp": "^(.+?):(\\d+):(\\d+): (error|warning|info): (.*)$",
          "file": 1, "line": 2, "column": 3, "severity": 4, "message": 5
        }
      },
      "group": { "kind": "test", "isDefault": true },
      "presentation": { "reveal": "silent" }
    }
  ]
}
```

上の壊した例のフォルダで動かしたところです。ファイルの一覧に件数が付き、「問題」の一覧に XSD の誤り（`cvc-id.1`、XML 拡張から）と、つながりの誤り（タスクから）が並びます。

![MaiML を VS Code で確かめたところ。問題の一覧に 4 件](/screenshots/vscode-maiml-problems.png)

- XML 拡張の `cvc-id.1`（参照の先が無い）は、ファイルの最後の行に出ます。どこかは、タスクの `REF-01` の行（ここでは 180 行）で分かります。
- タスクの結果は、もう一度動かすまで残ります。直したら動かし直します。
- 自分でエディタの拡張を作らなくても、ここまではできます。書いている途中にファイルをまたいで確かめたくなったら、`check` を言語サーバーにする道もあります。

## 注意

- 同梱の MaiML-Schema の XSD は JAIMA の著作物で、改変は許されていません。
- pymaiml が入っていないと `tests/test_maiml.py` は飛ばされます。
- 使用例: SPring-8 BENTEN の XAFS / HAXPES 標準試料（`benten-cloud/eln/maiml_export.py`）。

次は [11. よくある作業の手順集](11_よくある作業の手順集.md) へ。
