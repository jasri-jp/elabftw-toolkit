# 過去の実験ノートを検索してまとめて保存する

## やりたいこと

条件に合う過去の実験ノートを検索して一覧を CSV に書き出し、1 件ずつ PDF と添付ファイルを手元に保存します。
課題の終わりのバックアップや、報告書の準備に使えます。

## 完成スクリプト

```python
from pathlib import Path

from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()
elab = elabftw_toolkit.client("your-team-name")

OUT_DIR = Path("./backup/2026T0001")
OUT_DIR.mkdir(parents=True, exist_ok=True)

df = elab.experiments.query.search(
    title_contains="2026T0001",
    category_title="計測",
)
print(f"{len(df)} 件見つかりました")
df[["id", "title"]].to_csv(OUT_DIR / "list.csv", index=False)

for _, row in df.iterrows():
    exp_id = int(row["id"])
    exp = elab.experiments.entry(exp_id)

    exp.download(
        experiment_title=row["title"],
        file_path=OUT_DIR,
        formats=("pdf",),
    )
    exp.files.download_all_zip(OUT_DIR / f"{exp_id}_files.zip")
```

保存されるファイルの例:

```
backup/2026T0001/
├── list.csv
├── 101_2026T0001-sampleA-300K_2026-12-01_10-20-28_export.pdf
├── 101_files.zip
├── 102_2026T0001-sampleA-10K_2026-12-01_10-20-31_export.pdf
└── 102_files.zip
```

## ポイント

- **検索結果は表 (DataFrame)**：pandas の DataFrame で返ってくるので、`len(df)` で件数、`df[["id", "title"]]` で必要な列だけを取り出せます。
- **漏れなく全件探す**：検索は条件に合うものを全件取ってきます（サーバーからはページに分けて取得します）。新しいものから一部だけでよいときは `limit=50` のように指定します。
- **新しい順に並ぶ**：検索結果は日付の新しい順に並んでいます。
- **形式を選べる**：`formats=("pdf",)` を `("pdf", "eln", "json")` にすると、eLabFTW に読み込み直せる ELN 形式なども一緒に保存できます。
- **添付ファイルは zip で**：`download_all_zip()` は添付ファイルを 1 つの zip にまとめ、中身の一覧 (manifest) も入れます。

::: warning 件数が多いとき
1 件ごとにサーバーからダウンロードするので、件数が多いと時間がかかります。まず `print(len(df))` で件数を確認し、多すぎるときは検索条件を足して絞ってください。
:::

## 使っている関数

| 関数 | 詳しく |
| --- | --- |
| `experiments.query.search()` | [3. 一覧と検索](/manual/03) |
| `download()` | [5. 添付ファイルと画像](/manual/05) |
| `files.download_all_zip()` | [5. 添付ファイルと画像](/manual/05) |
