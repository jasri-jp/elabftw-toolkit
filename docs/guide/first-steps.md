# はじめての方へ

このページでは、elabftw-toolkit を初めて使う方向けに「何ができるのか」「どう動くのか」「最初の実験ノートを作るまで」を順番に説明します。
Python の基本（関数の呼び出し・`pip install`）がわかれば読み進められます。

## elabftw-toolkit って何？

[eLabFTW](https://www.elabftw.net/) はブラウザで使うデジタル実験ノートです。
ふだんは画面から実験ノートを作ったりファイルを添付したりしますが、測定のたびに同じ操作を繰り返すのは大変です。

elabftw-toolkit は、その操作を **Python から 1 行で呼べるようにする** ライブラリです。

![elabftw-toolkit の全体像](/diagrams/overview.svg)

- あなたの Python スクリプト（Jupyter Notebook でも可）から toolkit の関数を呼びます
- toolkit が eLabFTW の API（プログラムから操作するための窓口）に命令を送ります
- 結果は eLabFTW の画面にそのまま反映されます。ブラウザで開けばいつもどおり確認できます

::: tip こんなときに便利
- 測定のたびに、決まった形式の実験ノートを自動で作りたい
- 測定データのファイルを、対応する実験ノートにまとめて添付したい
- 過去の実験ノートを条件で検索して、一覧を表 (DataFrame) で見たい
:::

## 公式の Python クライアントではだめなの？

eLabFTW には公式の Python クライアント [`elabapi-python`](https://github.com/elabftw/elabapi-python) があり、toolkit も内部でこれを使っています。
ただ公式クライアントは API をそのまま関数にしたもので、実験ノート 1 つ作るにも細かい手順を自分で書く必要があります。
toolkit はその「毎回書くことになる定型処理」をまとめたものです。

| やりたいこと | 公式クライアントだけの場合 | toolkit |
| --- | --- | --- |
| カテゴリ・ステータスを指定 | 数値 ID を調べて指定する | `categories.id("計測")` のように名前で指定 |
| 作成したノートの ID を知る | レスポンスのヘッダーから取り出す | `init()` の戻り値でそのまま受け取れる |
| 項目の値を書く | metadata の JSON 全体を読み出して組み立て直す | `fields.update({"項目名": 値})` で書きたい項目だけ |
| ファイルを添付 | 同名ファイルの確認・削除を自分で書く | `files.upload()` が重複を確認して置き換え |
| eLabFTW のバージョン差 | バージョンごとに書き分ける | toolkit 側で吸収 (lock / unlock など) |

toolkit にない操作は、`elab.api_client` で公式クライアントをそのまま使えます。両方を組み合わせても問題ありません。

## eLabFTW の基本用語

toolkit の関数名には eLabFTW の用語がそのまま出てきます。最初に全体の関係をつかんでおくと迷いません。

![eLabFTW の用語の関係](/diagrams/concepts.svg)

| 用語 | 意味 | toolkit での入口 |
| --- | --- | --- |
| 実験ノート (Experiment) | 1 回の実験・測定の記録 | `elab.experiments` |
| Resource (Database item) | 試料・装置・試薬など、繰り返し参照するもの | `elab.items` |
| テンプレート | 実験ノートの雛形。本文や metadata の項目をあらかじめ用意できる | `template_name=` |
| カテゴリ・ステータス | 「計測」「予定」など、ノートの分類と進み具合 | `categories.id()` / `statuses.id()` |
| 項目 (extra_fields) | 試料名・温度など、決まった項目の値。metadata の中に入っている | `.fields` |
| タグ | 検索用のラベル | `.tags` |
| Link | 実験ノートと Resource のつながり | `.links` |

## 最初の実験ノートを作るまで

5 つのステップで進めます。

![5 つのステップ](/diagrams/steps.svg)

### 1. API key を発行する

eLabFTW にブラウザでログインし、ユーザー設定の **API キー** の画面で新しいキーを作ります。
実験ノートを作成・更新するので、権限は **読み書き (Read/Write)** を選んでください。

表示されたキーはその場でしか見られないので、メモしておきます。

::: warning API key はパスワードと同じ
API key を持っている人は、あなたとして eLabFTW を操作できます。
メール・チャット・Git リポジトリに貼らないでください。
:::

### 2. toolkit をインストールする

```bash
python -m pip install elabftw-toolkit
```

[PyPI](https://pypi.org/project/elabftw-toolkit/) から入ります。MaiML や MCP サーバーも使うときは `"elabftw-toolkit[maiml,mcp]"` のように付け足します。

詳しくは [1. はじめに](/manual/01) を参照してください。

### 3. `.env` に接続先と API key を書く

作業フォルダに `.env` というファイルを作り、次の 2 行を書きます。

```bash
ELABFTW_HOST_URL="https://your-elabftw.example.jp"
ELABFTW_API_KEY="ここに発行した API key"
```

`ELABFTW_HOST_URL` には、ふだんブラウザで開いている eLabFTW のアドレス（`https://` からホスト名まで）を書きます。

::: tip Git を使っている場合
`.gitignore` に `.env` を追加して、API key がリポジトリに入らないようにしておきましょう。
:::

### 4. 接続を確認する

```python
from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()

elab = elabftw_toolkit.client("your-team-name")
elab.check_connection()
```

`"your-team-name"` には、eLabFTW で所属しているチーム名を入れます。
エラーが出なければ接続成功です。

::: details うまくつながらないときは
- 環境変数の名前が `ELABFTW_HOST_URL` / `ELABFTW_API_KEY` になっているか確認してください（以前の `HOST_URL` / `API_KEY` では読まれません）
- `load_dotenv()` を呼んでいるか確認してください（`.env` は自動では読まれません）
- API key をコピーするときに前後の空白が入っていないか確認してください
- チーム名が eLabFTW の表示と完全に一致しているか確認してください
:::

### 5. 最初の実験ノートを作る

```python
exp_id = elab.experiments.init(title="はじめての実験ノート")
print(exp_id)
```

表示された番号が、作成された実験ノートの ID です。
ブラウザで eLabFTW を開くと、実験ノートの一覧に「はじめての実験ノート」が増えているはずです。

続けて、手元のファイルを添付してみましょう。

```python
elab.experiments.entry(exp_id).files.upload("./data/result.dat")
```

最後に、タイトルで検索して見つかるか確認します。結果は pandas の DataFrame で返ってきます。

```python
df = elab.experiments.query.search(title_contains="はじめて")
df
```

## 次に読むページ

| やりたいこと | ページ |
| --- | --- |
| 関数の呼び方の決まりを知りたい | [関数の呼び方 (チートシート)](/guide/cheatsheet) |
| コピーしてすぐ使えるスクリプトがほしい | [レシピ集](/recipes/create-per-measurement) |
| テンプレート・カテゴリを使って本格的に作りたい | [4. 作成とテンプレート](/manual/04) |
| よくある作業の手順を一通り見たい | [11. よくある作業の手順集](/manual/11) |
| 試料名や条件をどこに記録するか知りたい | [metadata の全体像](/guide/metadata) |
| 測定結果の表を本文に書き込みたい | [9. HTML の表と Steps](/manual/09) |
| 過去のノートを条件で探したい | [3. 一覧と検索](/manual/03) |
| 完成したノートを編集できないようにしたい | [8. lock とタイムスタンプ](/manual/08) |
| 試料や測定の記録を MaiML で受け渡したい | [MaiML 連携のしくみ](/guide/maiml) |
