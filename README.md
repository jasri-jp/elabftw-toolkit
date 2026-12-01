# elabftw-toolkit

eLabFTW の実験ノート（Experiment）と Resource / Database item を Python から操作するための、非公式の toolkit です。
テンプレートからの作成、項目の読み書き、ファイルの添付、リンク、権限、lock などのよくある作業を、短いスクリプトで書けます。

**📖 ドキュメント（利用者ガイド・チートシート・レシピ集）: https://jasri-jp.github.io/elabftw-toolkit/**

[English](README_en.md) ／ [利用者ガイド](docs/ja/01_はじめに.md) ／ [ドキュメントサイト](https://jasri-jp.github.io/elabftw-toolkit/)

> eLabFTW 本体・公式 SDK とは別のプロジェクトです。eLabFTW のバージョンや設定によって動きが変わることがあるので、本番で使う前に検証用の entry で試してください。

## できること

- **作る**：テンプレートから実験ノートや Resource item を作る（本文・項目・Steps・権限を引き継ぐ）
- **読む・書く**：項目の値を `entry.fields["purity"]` のように dict と同じ感覚で扱う
- **探す**：一覧を表 (DataFrame) で、全件を JSON で取得する。条件検索や title での検索もできる
- **添付する**：ファイルの添付（同じファイルは飛ばす）、一括ダウンロード、本文への画像の追加、PDF / ELN / JSON での書き出し
- **つなぐ・管理する**：entry どうしのリンク、タグ、権限、lock とタイムスタンプ、本文の表と Steps
- **安全に書き込む**：書き込まずに試す（dry_run）、スキーマでの確認、二重登録の防止、変更者の記録
- **書き出す**：MaiML（JIS K 0200）形式への書き出し（追加インストールが必要）

## インストール

Python 3.10 以上が必要です。

```bash
git clone https://github.com/jasri-jp/elabftw-toolkit.git
cd elabftw-toolkit
python -m pip install -e .            # 基本
python -m pip install -e ".[maiml]"   # MaiML への書き出しも使う場合
```

## 設定

eLabFTW の接続先と API key を環境変数で指定します。

```bash
ELABFTW_HOST_URL="https://your-elabftw.example.jp"
ELABFTW_API_KEY="your-api-key"
```

- API key をファイルに置くときは、`ELABFTW_API_KEY` の代わりに `ELABFTW_KEY_FILE="/path/to/api_key.txt"` を使います。
- `.env` ファイルは自動では読みません。使うときは先に `from dotenv import load_dotenv; load_dotenv()` を呼びます。
- 引数での指定や SSL の設定は [1. はじめに](docs/ja/01_はじめに.md) を見てください。

## 5 分で試す

```python
import elabftw_toolkit

elab = elabftw_toolkit.client("your-team-name")

# 試料を title で探して開く
sample = elab.items.find("TEST_SAMPLE", category_title="試料")
entry = elab.items.entry(sample.id)

# 項目を読む・書く
print(entry.fields["purity"])
entry.fields.update({"purity": "99.9%", "form": "粉末"})

# lock されていても、一時的に外して書き換える（終わったら元に戻る）
with entry.unlocked():
    entry.fields["purity"] = "99.99%"

# ファイルを添付する（同じファイルがあれば飛ばす）
entry.files.upload("coa.pdf")

# テンプレートから実験ノートを作り、試料とつなぐ
exp_id = elab.experiments.init(
    title="2026T0001-XAFS-TEST_SAMPLE",
    template_name="計測試験",
    category_id=elab.experiments.categories.id("計測"),
)
elab.experiments.entry(exp_id).set_item_field_and_link(
    field_name="sample_id", item_title="TEST_SAMPLE", item_category_title="試料",
)
```

`"試料"`・`"計測"`・`"計測試験"` などの名前は例です。お使いの eLabFTW の設定に合わせてください。

## 利用者ガイド

| やりたいこと | ページ |
| --- | --- |
| 使い始める | [1. はじめに](docs/ja/01_はじめに.md)、[12. トラブルシューティング](docs/ja/12_トラブルシューティング.md) |
| 読む・探す | [2. entry と項目](docs/ja/02_entryと項目.md)、[3. 一覧と検索](docs/ja/03_一覧と検索.md) |
| 作る・添付する・つなぐ | [4. 作成とテンプレート](docs/ja/04_作成とテンプレート.md)、[5. 添付ファイルと画像](docs/ja/05_添付ファイルと画像.md)、[6. リンクとタグ](docs/ja/06_リンクとタグ.md) |
| 権限・lock・本文の表 | [7. 権限](docs/ja/07_権限.md)、[8. lock とタイムスタンプ](docs/ja/08_lockとタイムスタンプ.md)、[9. HTML の表と Steps](docs/ja/09_HTMLの表とSteps.md) |
| まとめて処理する・書き出す | [11. よくある作業の手順集](docs/ja/11_よくある作業の手順集.md)、[10. MaiML への書き出し](docs/ja/10_MaiMLへの書き出し.md) |
| 安全に書き込む | [15. 確かめと計画](docs/ja/15_確かめと計画.md) |
| 関数を調べる・古いスクリプトを直す | [14. API 一覧](docs/ja/14_API一覧.md) |
| 開発に参加する | [13. テストと開発](docs/ja/13_テストと開発.md) |
| Claude などの AI から使う・AI と一緒に作る | [16. MCP サーバー](docs/ja/16_MCPサーバー.md)、[17. AI と一緒に作る](docs/ja/17_AIと一緒に作る.md) |

## ドキュメントサイト

公開版: **https://jasri-jp.github.io/elabftw-toolkit/** （`main` に push すると GitHub Actions で作り直されます。`.github/workflows/docs.yml`）

同じガイドを、はじめての方向けの説明・チートシート・レシピと一緒にブラウザで読めます（[VitePress](https://vitepress.dev/)、[Node.js](https://nodejs.org/) が要る）。

```bash
npm install
npm run dev      # ガイドを取り込んで http://localhost:5173 で開く
npm run build    # docs/.vitepress/dist/ に HTML を書き出す
```

Windows では **`docs_preview.bat` をダブルクリック**すると、原稿を取り込んでブラウザで開きます（Node.js が要る）。
Google Drive などの同期フォルダの中でも動くように、サイトを `%USERPROFILE%\.cache\elabftw-toolkit-docs` に写して、そこで動かします
（初回だけ VitePress を入れるので少し時間がかかる）。原稿を直したら、もう一度ダブルクリックしてください。

| 内容 | 置き場所 |
| --- | --- |
| 利用者ガイドの原稿（日本語・英語） | `docs/ja`・`docs/en`（章の順は `mkdocs.yml`） |
| トップページ・はじめての方へ・チートシート・レシピ集 | `docs/index.md`・`docs/guide/`・`docs/recipes/`・`docs/en/index.md`・`docs/en/guide/` |
| 図・画像 | `docs/public/` |
| サイトの設定 | `docs/.vitepress/` |

`scripts/sync-manual.mjs` が原稿を章番号の URL（`/manual/04`、`/en/manual/04`）に写し、`examples/` の見本をダウンロードできるように置きます（どちらも生成物なので git には入れない）。
Google Drive などの同期フォルダの中では `node_modules` のリンクを作れず、`npm run dev` / `build` が失敗します。そのときは `docs_preview.bat` を使うか、同期の外に写して動かしてください。

## テスト

```bash
python -m pip install -e ".[maiml]" pytest
pytest    # eLabFTW には接続しない
```

`tests/live/` は実サーバーに書き込む確認用スクリプトで、`pytest` では実行しません。詳しくは [13. テストと開発](docs/ja/13_テストと開発.md) を見てください。

## ライセンス

Apache License 2.0（[LICENSE](LICENSE)）

このライブラリは eLabFTW の REST API を使うための補助ライブラリとして独自に実装したものです。eLabFTW のサーバー側のソースコードは含まず、改変・再配布もしていません。eLabFTW API の Python クライアント `elabapi-python`（MIT License）と組み合わせて使います。

設計と利用例の検討では、NAIST の eLabFTW 関連リポジトリ [naist-eln/eln](https://github.com/naist-eln/eln) を参考にしましたが、コードをそのまま複製したものではありません。なお、NAIST のリポジトリの `API/` には GNU Affero General Public License v3.0（AGPL-3.0）のライセンスファイルが含まれています。

---

Copyright 2026 Japan Synchrotron Radiation Research Institute (JASRI) and Takahiro Matsumoto
