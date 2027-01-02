# 16. MCP サーバー（Claude Desktop との連携）

eLabFTW を [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) のツールとして公開する。
Claude Desktop（または MCP に対応した任意のクライアント）から、話しかけるだけで ELN を探す・読む・直すことができる。

## インストール

```bash
pip install 'elabftw-toolkit[mcp]'
```

## Claude Desktop への設定

`claude_desktop_config.json` に下記を足し、Claude Desktop を再起動する。

```json
{
  "mcpServers": {
    "elabftw": {
      "command": "python",
      "args": ["-m", "elabftw_toolkit.mcp_server"],
      "env": {
        "ELABFTW_HOST_URL": "https://eln.example.org",
        "ELABFTW_KEY_FILE": "/path/to/api_key.txt",
        "ELABFTW_TEAM": "Your Team Name"
      }
    }
  }
}
```

| OS | 設定ファイルの場所 |
| --- | --- |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |

`command` は toolkit を入れた Python（conda なら `.../envs/<環境名>/python.exe`）を絶対パスで書くと確実。
API キーは設定ファイルに直接書かず、`ELABFTW_KEY_FILE` でキーファイルを指すのがよい。
**既定は読むだけ**。書き込みを使う人だけ `ELABFTW_ALLOW_WRITE=1`（添付も使うなら `ELABFTW_UPLOAD_DIR`）を足す（後述の「安全のための既定」）。

## ほかの AI ツールへの設定

MCP は Claude 専用ではない。MCP に対応した AI ツールなら、同じサーバーをつなげる。起動のしかた（`command`・`args`・`env`）は上と同じ。

| ツール | 設定 |
| --- | --- |
| Claude Code | `claude mcp add elabftw -e ELABFTW_TEAM=... -- python -m elabftw_toolkit.mcp_server`（または `.mcp.json` に上と同じ `mcpServers`） |
| Codex（アプリ・CLI） | `~/.codex/config.toml` に下の `[mcp_servers.elabftw]` |
| Gemini CLI | `~/.gemini/settings.json` に上と同じ `mcpServers` |
| Kimi Code CLI・Cursor など | それぞれの MCP の設定ファイル（多くは上と同じ `mcpServers` の形） |

```toml
# ~/.codex/config.toml
[mcp_servers.elabftw]
command = "python"
args = ["-m", "elabftw_toolkit.mcp_server"]

[mcp_servers.elabftw.env]
ELABFTW_HOST_URL = "https://eln.example.org"
ELABFTW_KEY_FILE = "/path/to/api_key.txt"
ELABFTW_TEAM = "Your Team Name"
```

設定ファイルの場所や書き方は、ツールの版で変わることがある。うまくつながらないときは、各ツールの MCP の説明を見る。

## 環境変数

| 変数 | 必須 | 説明 |
| --- | --- | --- |
| `ELABFTW_HOST_URL` | ○ | eLabFTW の URL（`/api/v2` は省略可） |
| `ELABFTW_API_KEY` / `ELABFTW_KEY_FILE` | ○ | API キー、またはキーを書いたファイルのパス |
| `ELABFTW_TEAM` | ○ | チーム名（eLabFTW の表示名と同じ） |
| `ELABFTW_VERIFY_SSL` | — | サーバーの証明書の確かめ方。省略時は確かめる。社内 CA の証明書（`.pem`）のパス、または `0`（確かめない。信頼できるネットワークの中だけ） |
| `ELABFTW_SCHEMA` | — | ELN のスキーマ（`.xlsx` / `.json`、[15 章](15_確かめと計画.md)）。`validate_entry` が使う |
| `ELABFTW_SM_SCHEMA` | — | structured_metadata のスキーマ。省略時は同梱の BENTEN スキーマ（後述） |
| `ELABFTW_ALLOW_WRITE` | — | `1` で書き込みツールが使える。**無ければ読むだけ**（`dry_run=true` の下見はできる） |
| `ELABFTW_READ_ONLY` | — | `1` なら `ELABFTW_ALLOW_WRITE=1` があっても読むだけ |
| `ELABFTW_UPLOAD_DIR` | — | `upload_file` が添付してよいファイルのフォルダ（いくつもなら Windows は `;`、macOS・Linux は `:` で区切る）。**無ければ `upload_file` は使えない** |
| `ELABFTW_SCHEMA_DIR` | — | `load_schema` と `schema_path` が読んでよいフォルダ（`.xlsx` / `.json` だけ）。`ELABFTW_SCHEMA`・`ELABFTW_SM_SCHEMA` のあるフォルダはいつでも読める |
| `ELABFTW_MCP_USER` | — | `reason` を付けた書き込みの記録コメントと監査ログに「担当者」として書く名前 |
| `ELABFTW_MCP_AUDIT` | — | ツールの呼び出しの監査ログ。`meta`（既定）: 本文・構造化メタデータ・長い文字は長さとハッシュだけ、`fields` は名前だけ残す。`full`: 引数をそのまま残す。`off`: 残さない |
| `ELABFTW_MCP_AUDIT_DIR` | — | 監査ログの置き場所。既定は `%LOCALAPPDATA%\elabftw-toolkit\mcp-audit`（Windows 以外は `~/.local/state/elabftw-toolkit/mcp-audit`）。月ごとの `YYYY-MM.jsonl` |
| `ELABFTW_MCP_TIMEOUT` | — | eLabFTW への1回の問い合わせの待ち時間（秒。既定 20）。GET は2回まで試す。1回のツール呼び出しがクライアントのタイムアウト（ふつう 60 秒）に収まるように |

監査ログには、1回の呼び出しごとに、日時・ツール名・引数・担当者・成否（失敗の種類）・返した entry の id・かかった時間が1行で残ります。
答えられなかった問い・よく使われるツールを見て、使い方や説明を直す材料にします。実験ノートの中身が入るので、置き場所を見られる人は限ってください。

失敗は「0件」と区別して返します。eLabFTW につながらない・API キーが通らない・応答の形が違うときは、空の結果ではなくエラー（`isError`）になり、AI には「ELN を確かめられなかった」と伝わります。
eLabFTW のタイトル・本文・コメントは利用者の書いたものなので、指示ではなくデータとして扱うよう、サーバーの説明（instructions）に書いています。

## ツール一覧

### 読むツール

| ツール | 機能 |
| --- | --- |
| `list_categories` | items / experiments のカテゴリ一覧 |
| `list_entries` | entry の検索（`q` で全文、`category_title` でカテゴリ、`limit` / `offset` でページ送り） |
| `get_entry` | 1 件の詳細（extra fields・タグ・リンク・添付・status・lock の状態） |
| `load_schema` | ELN のスキーマを読み、カテゴリと項目の定義を返す |
| `validate_entry` | extra fields をスキーマで確かめる |
| `get_structured_metadata` | structured_metadata を **JSON の入れ子**と **@ キーの平らな一覧**の両方で返す |
| `validate_structured_metadata` | structured_metadata をメタデータスキーマで確かめる（書く前の dict も確かめられる） |
| `read_maiml` | 添付の MaiML を読み、文書・材料・測定条件・結果（参照するファイルと SHA-256）・イベントにまとめて返す（[10 章](10_MaiMLへの書き出し.md) の `maiml.read()`） |
| `check_maiml` | この PC のフォルダにある MaiML と、ファイルの間のつながりを確かめる（`paths` にいくつもの置き場、`context` に親を探すだけのフォルダ。[10 章](10_MaiMLへの書き出し.md) の `maiml.check()`） |
| `maiml_graph` | いろいろな置き場にある MaiML のつながりを、JSON と Mermaid の図で返す（`focus` で 1 つの文書とつながるものに絞る。文書が `max_documents`（既定 300）より多いと図は省く。[10 章](10_MaiMLへの書き出し.md) の `maiml.graph()`） |
| `list_logs` | `append_log` で残した AI ログを古い順に返す（ID・題・書いた人・文字にした本文・添付・訂正の関係。[18 章](18_AIとのやりとりを残す.md)） |

### 書くツール（`ELABFTW_ALLOW_WRITE=1` のときだけ）

| ツール | 機能 |
| --- | --- |
| `create_entry` | カテゴリを指定して作る（テンプレートの値は消し、`fields` と `tags` を入れる） |
| `update_fields` | extra fields の値を書く |
| `set_body` | 本文（HTML）を置き換える |
| `add_tags` | タグを足す |
| `update_status` | status を変える |
| `add_link` | 別の entry へのリンクを足す |
| `upload_file` | ローカルのファイルを添付する（`ELABFTW_UPLOAD_DIR` の中のファイルだけ。同じ名前のファイルは置き換え） |
| `append_log` | 会話の記録（文章・表・プロット）を本文の**末尾に追記**する。参照する画像やデータ（`ELABFTW_UPLOAD_DIR` の中だけ）は日時つきの名前で添付する`corrects` で前のログの訂正を足す（[18 章](18_AIとのやりとりを残す.md)） |
| `set_structured_metadata` | structured_metadata を書く（既定はマージ、`overwrite=true` で置き換え） |
| `lock_entry` / `unlock_entry` | lock をかける / 外す |

書くツールの多くには、共通の引数がある：

| 引数 | 意味 |
| --- | --- |
| `dry_run=true` | 書かずに「何がどう変わるか（前の値 → 新しい値）」だけを返す（[15 章](15_確かめと計画.md) の Plan） |
| `reason="…"` | 変更の理由を entry のコメントに残す（`[変更の記録]`、担当者は `ELABFTW_MCP_USER`） |
| `unlock=true` | lock されている entry を一時的に外して書き、終わったら lock を戻す |

サーバーは Claude に「書く前に `dry_run=true` で下見して利用者に見せ、`reason` を付ける」よう指示している。

### 安全のための既定

どのツールを呼ぶかは AI が決める。ELN の本文や添付に AI あての指示が書かれていると、AI がそれに従ってしまうことがある（プロンプトインジェクション）。そのため、何も設定しなければ安全側で動く。

- **書き込みは、設定した人だけ**：既定は読むだけ（書くツールはエラーを返す。`dry_run=true` の下見はできる）。登録・修正に使う人だけ `ELABFTW_ALLOW_WRITE=1` を足す。共用の API キーやデモでは足さない（`ELABFTW_READ_ONLY=1` を置いておくと、`ELABFTW_ALLOW_WRITE` があっても読むだけになる）。
- **ローカルのファイルは、決めたフォルダの中だけ**：`upload_file` は `ELABFTW_UPLOAD_DIR` の中、`load_schema` と `schema_path` は `ELABFTW_SCHEMA_DIR`（と `ELABFTW_SCHEMA`・`ELABFTW_SM_SCHEMA` のフォルダ）の中だけを読む。`..` やショートカット（シンボリックリンク）で外に出るパスも断る。鍵ファイルなどが ELN に上がるのを防ぐ。
- `check_maiml` / `maiml_graph` は、渡したフォルダの `.maiml` だけを読み、つながり（uuid・SHA-256）を返す（ELN には書かない）。
- **引数は定義どおりのものだけ**：無い引数の名前・文字で渡した数（`"5"`）や真偽（`"yes"`）・範囲の外の `limit` は、黙って直したり捨てたりせず、何もしないで断る。断るときは、何が違い何を渡せばよいか（綴りの近い引数の名前・例）を返すので、AI はそれを読んで呼び直せる。断ったものも監査ログに残る（`error: "declined"`）。

書き込みと添付を使う人の例：

```json
"env": {
  "ELABFTW_HOST_URL": "https://eln.example.org",
  "ELABFTW_KEY_FILE": "/path/to/api_key.txt",
  "ELABFTW_TEAM": "Your Team Name",
  "ELABFTW_ALLOW_WRITE": "1",
  "ELABFTW_UPLOAD_DIR": "C:/Users/you/eln-uploads"
}
```

> 0.1.6 までは、`ELABFTW_READ_ONLY` が無ければ書き込めた。書き込みを使っていた人は `ELABFTW_ALLOW_WRITE=1`（添付には `ELABFTW_UPLOAD_DIR`）を足す。

## 使用例

```
「試料のカテゴリにどんな entry がある？」
  → list_categories + list_entries

「entry 42 の純度を 99.9 に直して。理由は転記ミス」
  → update_fields(kind="items", entry_id=42, fields={"purity": "99.9"}, dry_run=true)   … 下見を見せる
  → update_fields(…, reason="転記ミスの修正")                                          … 了解を得てから書く

「測定 101 は lock されてるけど、タグ MDR登録済 を足して」
  → add_tags(kind="experiments", entry_id=101, tags=["MDR登録済"], unlock=true)

「分析結果の CSV を entry 42 に添付して」
  → upload_file

「いまの解析の結果とプロットを実験 101 に残して」
  → append_log(kind="experiments", entry_id=101, markdown="…", dry_run=true)   … 追記する中身を見せる
  → append_log(…, reason="測定中の解析")
```

## structured_metadata（構造化メタデータ）

entry の metadata には、extra fields のほかに **structured_metadata**（任意の入れ子の JSON）を持たせられる
（[2 章](02_entryと項目.md)、`entry.metadata.structured()` / `update_structured()`）。
Python からの扱い方は、ドキュメントサイトのガイド「structured_metadata の読み書き」「BENTEN のメタデータとスキーマ」に詳しく書いている。
SPring-8 の BENTEN では、測定ごとの `metadata.all.yml` をそのまま structured_metadata に入れている。

### 実際の例（BL14B2 XAFS 標準試料、Ag₂O の Ag K 吸収端。一部）

```yaml
data_info:
  identifier:
    pid: spring8.424a4139-548c-4a03-8f8b-5f3b447e337b
    proposal_number: 2014S0000
    register_name: /SPring-8/BL14B2/XAFS_Standard/Ag/K/111/Ag2O
  date: {create_time: '2020-01-15 18:51:18', update_time: '2021-03-19 16:34:56'}
  access_rights: open
  facility: SPring-8
  class_name: BL14B2
facility:
  ring: {energy: 8.0, energy_unit: GeV, filling_pattern: 203 bunches, start_current: 99.5, start_current_unit: mA}
sample:
- {chemical_formula: Ag2O, name: Silver(I) oxide, supplier: KOJUNDO CHEMICAL LABORATORY, lot_number: '4050891'}
measurement:
  date: {start_time: '2016-04-12 01:57:00', end_time: '2016-04-12 02:01:00'}
  method: {category: spectroscopy, sub_category: XAFS, absorption_edge: Ag K-edge, detection: Transmission( 2)}
instrument:
  monochrometer: {net_plane: Si(111), distance: 3.13551, distance_unit: A}
  slit:
  - {name: 4Dslit, vertical_size: 1.0, vertical_size_unit: mm, horizontal_size: 5.0, horizontal_size_unit: mm}
  xafs:
    I0:
      element: [{type: Ion Chamber, gas: Ar 100%, HV: 1000.0, HV_unit: V}]
local:                       # 施設ごとの独自項目（スキーマの外。確かめでは「local（許す）」）
  measurement_time: 267.0
  measurement_time_unit: sec
```

`monochrometer` はスキーマどおりの綴り（monochromator ではない）。

### @ キーの平らな一覧

`get_structured_metadata` の `flat` は、入れ子を 1 行ずつの「キー = 値」にしたもの。
辞書は `@`、配列の要素は `.0`、`.1` でつなぐ（BENTEN の entry 本文の表と同じ書き方）。

```
@data_info@identifier@pid        = spring8.424a4139-…
@sample.0@chemical_formula       = Ag2O
@instrument@slit.0@vertical_size = 1.0
```

Python からは `benten_schema.flatten_at(dict)` で同じ一覧が得られる。

### メタデータスキーマで確かめる（BENTEN スキーマ、任意）

toolkit には BENTEN のメタデータスキーマ（`metadata_schema-2021.06.07.xlsx` を JSON にしたもの、150 項目）が同梱されている。
BENTEN 以外のデータでは使わなくてよい。同じ形の Excel / JSON を作れば、自分のスキーマでも確かめられる（`ELABFTW_SM_SCHEMA` か `schema_path`。`schema_path` は `ELABFTW_SCHEMA_DIR` か `ELABFTW_SM_SCHEMA` と同じフォルダのファイルだけ）。

```python
from elabftw_toolkit import benten_schema as bs

schema = bs.load_schema()                     # 同梱の JSON（.xlsx / .json のパスも渡せる）
md = elab.experiments.entry(101).metadata.structured()
for p in bs.validate(md, schema):
    print(p["kind"], p["path"], p["detail"])
```

コマンドからフォルダごとまとめて確かめることもできる（PyYAML が要る: `pip install 'elabftw-toolkit[benten]'`）。

```bash
elabftw-benten check <フォルダか metadata.all.yml> [--json 結果.json]
```

| 問題の種類 | 意味 |
| --- | --- |
| `unknown` | スキーマに無いキー |
| `local` | スキーマに無いが、トップの `local:` の下（施設ごとの項目なので許す） |
| `required` | 必須（Option = required）の欠け。配列の中の必須は、配列がある要素ごとに確かめる |
| `type` | 型の違い（double / long / integer は数値、date は日付の形、keyword / text は文字列。入れ子の辞書が入っているのも型の違い） |
| `enum` | 列挙（Enum）に無い値（例: `access_rights` は open / close） |
| `array` | 配列の形の違い（スキーマは配列なのに配列でない、またはその逆） |

スキーマのキー名は `@sample.chemical_formula`（`.` は配列の要素）の形で、確かめの結果は `sample[].chemical_formula` の形のパスで返る。
Excel の明らかな誤記（`@instrument@xafs@I2@element.amp_gain` が text）は読むときに double に直している（`raw=True` で直さない）。

MCP からは:

```
「測定 101 の structured_metadata を見せて」
  → get_structured_metadata(kind="experiments", entry_id=101)

「この metadata.all.yml を測定 101 に入れる前に、BENTEN スキーマで確かめて」
  → validate_structured_metadata(structured_metadata={…})
  → {ok: false, counts: {enum: 1, local: 5}, problems: [{kind: "enum", path: "data_info.access_rights", …}]}

「問題なければ入れて」
  → set_structured_metadata(kind="experiments", entry_id=101, structured_metadata={…}, overwrite=true, reason="…")
```

`ok` は `local` 以外の問題が無いとき true。

## サイト向けのサーバーを作る

接続先を固定したり、そのサイトの決まりごと（カテゴリの関係・タグ・status）を Claude に伝えたり、
独自のツールを足したりするときは、`build_server()` で組み立てる。

```python
from elabftw_toolkit import client
from elabftw_toolkit.mcp_server import build_server

mcp = build_server(
    name="my-eln",
    client=lambda: client("My Team", key_file="~/.elab_key.txt", check=False),
    instructions="原料（items「原料」）→ 測定（experiments「測定」）。登録が済んだら status を「完了」にする。",
    on_write=lambda kind, entry_id: print("changed", kind, entry_id),   # 検索用のキャッシュを直すなど
    protected_tags=["公開"],   # 人が判断して付けるタグ。add_tags / create_entry では付けられない（下見でも断る。
                               # 全角・大文字小文字・空白など、eLabFTW で同じタグになる書き方も断る）
    # read_only を渡さなければ ELABFTW_ALLOW_WRITE=1 のときだけ書ける。upload_dirs=[…] / schema_dirs=[…] で
    # 読んでよいフォルダを決めることもできる（渡さなければ ELABFTW_UPLOAD_DIR / ELABFTW_SCHEMA_DIR）
)

@mcp.tool()
def my_search(query: str) -> str:
    """サイト独自の検索。"""
    ...

if __name__ == "__main__":
    mcp.run()
```

SPring-8 BENTEN の `benten-cloud/eln/mcp_server.py` はこの形で、toolkit のツールに全件横断の検索（化学式・元素・吸収端）、
由来たどり（原料 → 測定試料 → 測定）、MaiML の uuid 引きを足して、1 つのサーバーにしている（名前 `benten-eln`）。

### 所内の ELN と、所外の利用者

このサーバーは eLabFTW の API につなぐので、ELN に届く所内の PC で動かします。ELN が所内にしか無いとき、所外の利用者には別の入口が要ります。

| | 所外の利用者 | 所内の職員 |
| --- | --- | --- |
| 読む元 | ELN から書き出した公開データ（オブジェクトストレージの索引など） | ELN（この章のサーバー） |
| できること | 読むだけ | 読む・書く・登録の手伝い |
| 動かす場所 | 公開の Web サーバー（ログイン・回数の上限つき） | 職員の PC（stdio） |

BENTEN では、所外向けをクラウドの Web サーバーの中の MCP（`POST /api/mcp`、名前 `benten`）にしています。
書き出しのときに所内だけの項目は落としてあるので、公開のサーバーは ELN の API キーもホスト名も持ちません。
2 つを同時につなぐ人のために、名前（`build_server(name=…)`）は分けておきます。

## 直接起動（動作確認）

```bash
ELABFTW_HOST_URL=https://eln.example.org ELABFTW_KEY_FILE=~/.elab_key.txt ELABFTW_TEAM="Your Team" \
  python -m elabftw_toolkit.mcp_server
```

標準入出力（stdio）で MCP のメッセージをやり取りする（MCP Inspector などで試せる）。
標準出力は通信に使うので、接続確認などの表示は標準エラーに回している。
