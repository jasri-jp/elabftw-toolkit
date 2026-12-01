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
