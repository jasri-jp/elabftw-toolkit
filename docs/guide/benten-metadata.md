# BENTEN のメタデータとスキーマ

SPring-8 の研究データ基盤 **BENTEN** では、測定データ 1 件（データセット）ごとに `metadata.all.yml` というメタデータを持ちます。
BENTEN の標準試料データベース（eLabFTW: benten-eln）では、これを測定の entry の **structured_metadata** にそのまま入れています。
このページは、その中身、キーの書き方、BENTEN のメタデータスキーマでの確かめ方の解説です。

BENTEN 以外のデータには使わなくてかまいません。structured_metadata の一般的な扱いは [structured_metadata の読み書き](/guide/structured-metadata) を見てください。

::: tip スキーマの Excel をダウンロードして、自分のデータ向けに直して使えます
<a href="/examples/benten/benten_metadata_schema-2021.06.07.xlsx" download>benten_metadata_schema-2021.06.07.xlsx</a>（BENTEN のスキーマ 150 項目。先頭の README シートに書き方）。
項目を足す・消す、必須や選択肢を変える、セクションのシートを足す、といった直し方は [自分用にカスタマイズする](#自分用にカスタマイズする) にあります。
:::

## 中身（XAFS 標準試料の例）

BL14B2 の XAFS 標準試料、Ag₂O の Ag K 吸収端の測定です（一部）。

```yaml
data_info:                        # データの識別・権利・施設
  identifier:
    pid: spring8.424a4139-548c-4a03-8f8b-5f3b447e337b
    proposal_number: 2014S0000
    register_name: /SPring-8/BL14B2/XAFS_Standard/Ag/K/111/Ag2O
  date: {create_time: '2020-01-15 18:51:18', update_time: '2021-03-19 16:34:56'}
  access_rights: open
  facility: SPring-8
  class_name: BL14B2
facility:                         # 加速器（蓄積リング）の状態
  ring: {energy: 8.0, energy_unit: GeV, filling_pattern: 203 bunches, start_current: 99.5, start_current_unit: mA}
sample:                           # 試料（配列）
- {chemical_formula: Ag2O, name: Silver(I) oxide, supplier: KOJUNDO CHEMICAL LABORATORY, lot_number: '4050891'}
measurement:                      # 手法・吸収端・検出法・日時
  date: {start_time: '2016-04-12 01:57:00', end_time: '2016-04-12 02:01:00'}
  method: {category: spectroscopy, sub_category: XAFS, absorption_edge: Ag K-edge, detection: Transmission( 2)}
instrument:                       # 分光器・スリット・検出器
  monochrometer: {net_plane: Si(111), distance: 3.13551, distance_unit: A}
  slit:
  - {name: 4Dslit, vertical_size: 1.0, vertical_size_unit: mm, horizontal_size: 5.0, horizontal_size_unit: mm}
  xafs:
    I0:
      element: [{type: Ion Chamber, gas: Ar 100%, HV: 1000.0, HV_unit: V}]
local:                            # 施設ごとの独自項目（スキーマの外）
  measurement_time: 267.0
  measurement_time_unit: sec
  xafs_filename_list: [Ag-K_Ag2O_Si111_50ms_160412.dat]
```

| セクション | 入っているもの |
| --- | --- |
| `data_info` | PID・課題番号・登録名・作成日・公開区分・施設とビームライン・データの登録者 |
| `facility` | リングのエネルギー・電流・フィリングパターン |
| `sample` | 化学式・名前・購入元・型番・ロット（配列。試料が複数ありうる） |
| `measurement` | 手法（XAFS・HAXPES）・吸収端や光電子のスペクトル線・検出法・測定日時 |
| `instrument` | 分光結晶・スリット・検出器（XAFS は `xafs.I0` / `I1` / `I2`） |
| `dataset` | ファイルの一覧と説明 |
| `local` | スキーマに無い、施設ごとの項目（測定時間・生データの列の意味など） |

`monochrometer` はスキーマどおりの綴りです（monochromator ではありません）。

## キーの書き方（3 通り）

同じ値を、場面によって 3 通りに書きます。

| 書き方 | 例 | どこで |
| --- | --- | --- |
| BENTEN の Key name | `@sample.chemical_formula` | BENTEN のスキーマの Excel。`@` は辞書、`.` は配列の要素 |
| @ のキー（番号つき） | `@sample.0@chemical_formula` | entry の本文の表、`flatten_at()` の結果 |
| スキーマのパス | `sample[].chemical_formula` | toolkit のスキーマ、確かめの結果の `path` |

```python
from elabftw_toolkit import benten_schema as bs

bs.key_to_path("@sample.chemical_formula")       # Key name → パス:  "sample[].chemical_formula"
bs.path_of("@sample.0@chemical_formula")         # @ のキー → パス: "sample[].chemical_formula"
rows = bs.flatten_at(md)                         # 入れ子 → @ のキーの一覧
md2 = bs.unflatten_at(rows)                      # @ のキーの一覧 → 入れ子
```

## BENTEN のメタデータスキーマ

BENTEN のスキーマ（`metadata_schema-2021.06.07.xlsx`）を JSON にしたものを toolkit に同梱しています（`elabftw_toolkit/data/benten_schema.json`、150 項目）。

| 型 | 項目数 | 値 |
| --- | --- | --- |
| `keyword` / `text` | 69 / 29 | 文字列 |
| `double` | 23 | 数値 |
| `integer` / `long` | 6 / 1 | 整数 |
| `date` | 6 | `2016-04-12 01:57:00` のような日付・日時の文字列 |
| `array` | 16 | 配列（`sample`・`instrument.slit` など） |

必須（Option = required）は `data_info` の 7 項目です：課題番号（`identifier.proposal_number`）、データの出どころ（`data_origin`）、公開区分（`access_rights`: open / close）、
登録者の名前と所属、問い合わせ先の名前と所属。`data_origin` は、元の BENTEN の道具が空のとき `experiment` を補っていたので、無くても欠けとしません。

読むときに、Excel の明らかな誤記を 1 つ直しています：`@instrument@xafs@I2@element.amp_gain` が text になっているもの（I0・I1 は double、値も数値）を double にします。直さずに読むには `load_schema(raw=True)` です。

### 確かめる

```python
schema = bs.load_schema()
md = elab.experiments.entry(1563).metadata.structured()
problems = bs.validate(md, schema)
ok = all(p["kind"] == "local" for p in problems)     # local 以外が無ければ合格
```

公開している XAFS 標準試料 2282 件を確かめたところ、問題は `local`（5 項目、許すもの）のほかに 1 件だけでした。

```
[型の違い] measurement.date.start_time  date: 日付の形でない  値 '2016-06-24 05:4:00'
           measurement.date.end_time    date: 日付の形でない  値 '2016-06-24 05:5:00'
           例: …/XAFS_Standard/Ag/K/311/Ag2WO4/metadata.all.yml
```

分が 1 桁（`05:4:00`）になっていて、日付の形として読めません。このように、目で見ただけでは気づきにくい誤りを見つけられます。

### YAML の読み方と、`check` だけで分かること

`check` は、YAML を VS Code の YAML 拡張と同じ決まり（YAML 1.2）で読みます。そのため、コマンドと VS Code で判定がそろいます。
よく使われる PyYAML の `yaml.safe_load`（YAML 1.1）とは、次の値の読み方が違います。

| 書いたもの | `check`・VS Code（YAML 1.2） | `yaml.safe_load`（YAML 1.1） |
| --- | --- | --- |
| `create_time: 2023-02-03` | 文字列 `"2023-02-03"`（`"..."` で囲まなくてよい） | 日付の値 |
| `access_rights: yes`（`no`・`on`・`off` も） | 文字列 `"yes"` | `True` |
| `name: 0123` | 整数 `123` | `83`（8 進数として読む） |
| `time: 1:30` | 文字列 `"1:30"` | `90`（60 進数として読む） |

JSON Schema では書けないので VS Code では出ず、`check` だけが指摘するものもあります。

| 指摘 | 例 | 種類 |
| --- | --- | --- |
| 存在しない日付 | `2023-02-30`（形は合っている） | `type`（存在しない日付） |
| 重なったキー | 同じ辞書に `access_rights:` が 2 回。YAML は後のほうだけを読み、前の値は黙って消える | `duplicate` |

`--lines` を付けると、問題を 1 件 1 行で、ファイルと行の番号つきで出します（下の [VS Code のタスク](#5-タスクで-check-を呼ぶ) で使う形）。

```bash
python -m elabftw_toolkit.benten_schema check <フォルダか metadata.all.yml> --lines
# C:\…\metadata.all.yml:5:1: error: 重なったキー: data_info.access_rights キー 'access_rights' が重なっている（後のほうだけが読まれる） [duplicate]
```

Python からは `bs.check_files([...], schema)` で、問題ごとに `file`・`line` が付きます。`bs.load_yaml(text)` で、同じ決まりで YAML を読めます。

### スキーマの Excel と JSON

スキーマの Excel は、セクションごとのシート（`data_info`・`facility`・`sample`・`measurement`・`instrument`・`dataset`・`system`）に、
1 行 1 項目で次の列を持ちます（1 行目は見出し）。

| 列 | 中身 |
| --- | --- |
| A | Key name（`@sample.chemical_formula`） |
| B | Option（required / optional / automatic） |
| C | Data type（keyword・text・double・integer・long・date・array） |
| D・E | 説明（日本語・英語） |
| F・G | 例・その他 |
| H | Enum（選択肢をカンマ区切り） |
| I | Scope |

Excel から JSON に書き出すと、サーバーなど Excel を読めない所でも使えます。

```bash
python -m elabftw_toolkit.benten_schema export-json metadata_schema-2021.06.07.xlsx -o benten_schema.json
python -m elabftw_toolkit.benten_schema export-xlsx -o benten_schema.xlsx            # 同梱の JSON を Excel に戻す
python -m elabftw_toolkit.benten_schema check <フォルダか metadata.all.yml> --xlsx 結果.xlsx   # 確かめて Excel に
```

なお、XAFS 向けに 2023 年にまとめた別のスキーマ（`metadata_schema-xafs.xlsx`、218 項目）もありますが、項目の組み立てが違い（重なるのは 17 項目）、
今の BENTEN のデータはこのページの 2021 年版に従っています。

## VS Code で確かめる（書いている途中に）

`metadata.all.yml` を手で書いたり直したりするときは、VS Code の YAML 拡張に JSON Schema を読ませると、入力しながら確かめられます。

- キーにカーソルを合わせると、説明（日本語・英語）と必須かどうかが出る
- 型の違い・選択肢に無い値・スキーマに無いキー・必須の欠けに波線が出る
- `Ctrl+Space` でキーや選択肢（`access_rights` の open / close など）を補える

### 1. YAML 拡張を入れる

VS Code の拡張機能（`Ctrl+Shift+X`）で「YAML」を検索し、Red Hat の **YAML**（`redhat.vscode-yaml`）を入れます。

### 2. JSON Schema を用意する

| ファイル | 確かめ方 |
| --- | --- |
| <a href="/examples/benten/benten_metadata.schema.json" download>benten_metadata.schema.json</a>（strict） | 型を確かめ、スキーマに無いキーも指摘する（`local:` の下は自由）。空欄は必須でない項目だけ。標準試料のように整ったデータ向け |
| <a href="/examples/benten/benten_metadata.loose.schema.json" download>benten_metadata.loose.schema.json</a>（緩い） | 数値と文字列を区別せず、スキーマに無いキーと空欄も許す。必須・選択肢・配列の形は確かめる。書きかけのデータ向け |

どちらも同梱の BENTEN スキーマから作ったものです。カスタマイズしたスキーマからは、次のように作ります。

```bash
python -m elabftw_toolkit.benten_schema export-jsonschema my_schema.xlsx -o my_metadata.schema.json
python -m elabftw_toolkit.benten_schema export-jsonschema my_schema.xlsx -o my_metadata.loose.schema.json --loose
```

### 3. YAML のファイルと結びつける

3 通りあります。どれか 1 つで足ります。

| 結びつけ方 | 書く場所 | 向いているとき |
| --- | --- | --- |
| フォルダごと | 作業フォルダの `.vscode/settings.json` | 1 つのフォルダでまとめて書く・直す |
| 自分の PC 全体 | ユーザーの `settings.json` | いつも同じスキーマを使う |
| ファイルごと | YAML の 1 行目 | 1 つのファイルだけ・人に渡すファイル |

**フォルダごと**：作業フォルダに `.vscode/settings.json` を作ります（パスはフォルダから見た場所）。

```json
{
  "yaml.schemas": {
    "./benten_metadata.schema.json": ["metadata.all.yml", "metadata.*.yml"]
  }
}
```

::: warning フォルダを「信頼」する
VS Code は、信頼していないフォルダ（左下に **Restricted Mode** と出る）では `.vscode/settings.json` を読みません。
そのときは左下の Restricted Mode を押して **Trust** を選びます。自分の PC 全体の設定と、1 行目に書く方法は、信頼しなくても効きます。
:::

**自分の PC 全体**：`Ctrl+Shift+P` →「Preferences: Open User Settings (JSON)」で開く `settings.json` に書きます（パスはフルパスで）。

```json
{
  "yaml.schemas": {
    "C:/Users/<名前>/schemas/benten_metadata.schema.json": ["metadata.all.yml", "metadata.*.yml"]
  }
}
```

**ファイルごと**：YAML の 1 行目に書きます（パスは YAML のファイルから見た場所）。

```yaml
# yaml-language-server: $schema=./benten_metadata.schema.json
data_info:
  identifier:
    pid: spring8.…
```

![1 行目でスキーマを指定した YAML。1 行目の下にスキーマの名前が出て、誤りに波線が出ている](/screenshots/vscode-yaml-modeline.png)

結びつくと、1 行目の上（または下）とステータスバーの右に、スキーマの名前（`Metadata schema (…)`）が出ます。

### 4. 画面の見方

見本の `metadata.all.yml` に、わざと 4 つの誤り（選択肢に無い値 `opn`、数値でない `99.5 mA`、形の違う日付 `2016-04-12 1:57`、スキーマに無いキー `colour`）を入れて開いたところです。

![誤りに赤い波線が出た YAML](/screenshots/vscode-yaml-errors.png)

- 誤りに赤い波線が出て、左下に件数（ⓧ 4）が出ます。`local:` の下に書いた独自の項目には出ません。
- `Ctrl+Shift+M` で「問題」の一覧が開きます。項目の日本語の名前と行の番号が付くので、押すとその行に飛べます。

![問題の一覧。メッセージ・項目の名前・行の番号が並ぶ](/screenshots/vscode-yaml-problems.png)

| 出るメッセージ | 意味（`check` の種類） |
| --- | --- |
| `Value is not accepted. Valid values: …` | 選択肢に無い値（`enum`） |
| `Incorrect type. Expected …` | 型の違い（`type`） |
| `String does not match the pattern …` | 日付の形の違い（`type`。`2016-04-12` か `2016-04-12 01:57:00` の形。月は 01〜12、時は 00〜23 も確かめる） |
| `Property … is not allowed.` | スキーマに無いキー（`unknown`）。施設ごとの項目は `local:` の下へ |
| `Missing property "…".` | 必須の欠け（`required`）。波線は欠けたキーの親（例 `data_info:`）に出る |

**説明を見る**：キーにマウスを乗せると、項目の名前（日本語）、英語の説明、スキーマの Key name と必須かどうか・型、補足（Misc）、選べる値、例が出ます。

![access_rights にマウスを乗せたところ。アクセス権限、@data_info@access_rights (required · keyword)、補足、選べる値 open / close、例 open](/screenshots/vscode-yaml-hover.png)

**補う**：値を消して `Ctrl+Space` を押すと、選べる値が出ます。キーの位置で押すと、まだ書いていないキーが出ます。

![access_rights の値の候補に close と open が出たところ](/screenshots/vscode-yaml-completion.png)

### 5. タスクで check を呼ぶ

JSON Schema では分からない「存在しない日付」と「重なったキー」も VS Code の「問題」の一覧に出すには、`check --lines` をタスクにします。
作業フォルダの `.vscode/tasks.json` に書き、`Ctrl+Shift+P` →「Tasks: Run Test Task」で動かします。

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "BENTEN: メタデータを確かめる",
      "type": "process",
      "command": "C:/Users/<名前>/miniconda3/envs/elabftw/python.exe",
      "args": ["-m", "elabftw_toolkit.benten_schema", "check", "${workspaceFolder}", "--lines"],
      "problemMatcher": {
        "owner": "benten",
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

`--schema my_schema.xlsx` を足せば、カスタマイズしたスキーマで確かめます。`local:` の下の項目は info として出ます。
[MaiML のタスク](/manual/10#vs-code-で確かめる) と同じ形なので、両方を 1 つの `tasks.json` に並べられます。

### 使い分け

| いつ | 何で | 分かること |
| --- | --- | --- |
| 書いている途中 | VS Code（JSON Schema） | その場で 1 ファイルの問題 |
| 保存したあと | VS Code のタスク（`check --lines`） | 上に加えて、存在しない日付と重なったキー（行の番号つき） |
| 登録の前・まとめて | `check`（または MCP の `validate_structured_metadata`） | 多くのファイルの問題を種類・項目ごとに集計、Excel の報告、`local` の一覧 |

strict 版は、公開している XAFS 標準試料で `check` と同じ判定になることを確かめています（日付の誤り 1 件だけが出る）。
ただし、JSON Schema では集計や「`local` として許した項目」の一覧は出せないので、最後は `check` で確かめてください。

JSON Schema は Draft 2020-12 で書いていますが、Draft 7 と意味が同じキーワードだけを使っているので、Draft 7 までしか知らないエディタでも同じに確かめられます。

## 見本のファイル

今回、BENTEN の公開データ（BL14B2 の XAFS 標準試料）を確かめたときに使ったものです。

| ファイル | 中身 |
| --- | --- |
| <a href="/examples/benten/benten_metadata_schema-2021.06.07.xlsx" download>benten_metadata_schema-2021.06.07.xlsx</a> | BENTEN のスキーマ（同梱の JSON から `export-xlsx` で作り直した Excel。150 項目、セクションごとのシートと README。カスタマイズの元に使える） |
| <a href="/examples/benten/benten_schema_check_example.xlsx" download>benten_schema_check_example.xlsx</a> | 確かめた結果の Excel（`Ag/K/311` の 29 データセット。日付の誤り 1 件が出ている） |
| <a href="/examples/benten/metadata.all.yml" download>metadata.all.yml</a> | 確かめた `metadata.all.yml` の 1 つ（Ag₂O、Ag K 吸収端。登録者の名前は伏せた） |
| <a href="/examples/benten/benten_metadata.schema.json" download>benten_metadata.schema.json</a>・<a href="/examples/benten/benten_metadata.loose.schema.json" download>loose</a> | VS Code 用の JSON Schema（strict・緩い。[VS Code で確かめる](#vs-code-で確かめる書いている途中に)） |

確かめた結果の Excel は 4 枚のシートでできています。

| シート | 見るところ |
| --- | --- |
| まとめ | 使ったスキーマ・読むときに直した誤記・対象の件数と、問題の種類ごとの件数 |
| 問題の一覧 | 問題の種類と項目ごとに 1 行。何データセットに出たか、値の例（多い順）、例のファイル |
| 詳細 | 問題 1 件ごとに 1 行（どのファイルのどの値か）。フィルターで絞って直す対象を探す |
| スキーマ | 使ったスキーマの全項目（パス・Key name・必須・型・選択肢・説明） |

見本と同じものは、次のように作れます（`Ag/K/311` のフォルダを手元に置いた場合）。

```bash
python -m elabftw_toolkit.benten_schema check XAFS_Standard/Ag/K/311 --xlsx benten_schema_check_example.xlsx
```

## 自分用にカスタマイズする

BENTEN のスキーマを元に、施設・装置・研究室のデータに合わせたスキーマを作れます。

1. <a href="/examples/benten/benten_metadata_schema-2021.06.07.xlsx" download>スキーマの Excel</a> をダウンロードして、名前を付けて保存する（例 `my_schema.xlsx`）
2. 直す

   | したいこと | 直し方 |
   | --- | --- |
   | 項目を足す | そのセクションのシートに 1 行足す（Key name・Option・Data type。説明は任意） |
   | 使わない項目を外す | 行を消す（データにそのキーがあると `unknown` になる。残しておいて `optional` にする手もある） |
   | 必須にする・必須を外す | Option を `required` / `optional` に |
   | 選べる値を決める | Enum にカンマ区切りで（例 `transmission, fluorescence, TEY`） |
   | セクションを足す | シートを足し、1 行目を README 以外のシートと同じ見出しにする（A1 は `Key name`）。シート名がトップのキーになる |
   | 施設ごとの自由な項目 | スキーマに書かず、データの `local:` の下に置く（確かめでは `local` として許す） |

3. スキーマの Excel そのものを確かめる（`lint`）

   ```bash
   python -m elabftw_toolkit.benten_schema lint my_schema.xlsx
   ```

   | 指摘 | 例 |
   | --- | --- |
   | Key name の重なり | 同じ Key name の行が 2 つ（最初の行だけが使われる） |
   | 知らない Data type・Option | `strin`、`requird` などの打ち間違い |
   | 例が型や選択肢に合わない | double の項目の例が `value`、Enum に無い例 |
   | 値の下にキーがある | keyword の項目の下に、さらに項目を足している |

   同梱の BENTEN スキーマでも 2 件見つかります（`@facility@ring@filling_pattern_mode` の重なりと、`@instrument@monochrometer@section.dwell_time` の例 `value`）。どちらも元の Excel のとおりで、確かめには影響しません。
   AI に Excel を直してもらったときにも、まずこれを通すと安心です（[17. AI と一緒に作る](/manual/17)）。

4. データを確かめる

   ```bash
   python -m elabftw_toolkit.benten_schema check <フォルダか metadata.all.yml> --schema my_schema.xlsx --xlsx 結果.xlsx
   ```

5. VS Code で書きながら確かめるなら JSON Schema も作る（[VS Code で確かめる](#vs-code-で確かめる書いている途中に)）
6. サーバーや MCP で使うなら JSON にしておく（Excel を読む openpyxl が要らなくなる）

   ```bash
   python -m elabftw_toolkit.benten_schema export-json my_schema.xlsx -o my_schema.json
   ```

   MCP サーバーでは環境変数 `ELABFTW_SM_SCHEMA` に、Python では `load_schema("my_schema.json")` に渡します。

型の名前は `keyword`・`text`・`string`（文字列）、`double`（数値）、`integer`・`long`（整数）、`date`、`array` が使えます。
`@instrument@xafs@I2@element.amp_gain` の型の直しと、`data_info.data_origin` を欠けとしない扱いは BENTEN のための決まりで、その項目があるときだけ効きます。

## benten-eln での使われ方

- 測定（experiments「XAFS標準試料測定」「HAXPES標準試料測定」）の structured_metadata に `metadata.all.yml` が入っています。XAFS は登録のときに `data_info.license.name` を `CC BY 4.0` にしています。
- 本文には、同じ内容を @ のキーの表で載せています（セクションごとに折りたたみ）。
- 取り込みの道具（benten-cloud の `intake/intake.py`）と書き出し（`builder/export_from_eln.py`）も、このスキーマで確かめています。
- MCP サーバー（benten-cloud の `eln/mcp_server.py`）からは `get_structured_metadata`・`validate_structured_metadata`・`set_structured_metadata` で扱えます。
  「この metadata.all.yml を測定 101 に入れる前に BENTEN スキーマで確かめて」のように頼めます。

## 次に読むページ

- [structured_metadata の読み書き](/guide/structured-metadata)：読み書き・相互変換・自分のスキーマ
- [16. MCP サーバー](/manual/16)：AI から ELN を扱う
- [MaiML 連携のしくみ](/guide/maiml)：項目と添付ファイルから MaiML を作る
