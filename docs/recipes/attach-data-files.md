# 測定データのファイルをまとめて添付する

## やりたいこと

測定データが入ったフォルダのファイルを、対応する実験ノートにまとめて添付します。
添付が終わったら、あとから書き換えられないように lock します。

## 完成スクリプト

```python
from pathlib import Path

from dotenv import load_dotenv
import elabftw_toolkit

load_dotenv()
elab = elabftw_toolkit.client("your-team-name")

EXP_ID = 101
DATA_DIR = Path("./data/sampleA-300K")

data_files = sorted(DATA_DIR.glob("*.dat"))
print(f"{len(data_files)} 個のファイルを添付します")

exp = elab.experiments.entry(EXP_ID)
exp.files.upload(data_files)
exp.lock()
```

## ポイント

- **ファイルはリストでまとめて渡せる**：`files.upload()` には 1 つのパスでも、パスのリストでも渡せます。
- **やり直しても重複しない**：同じ名前のファイルがすでに添付されていれば、置き換えます。中身が同じなら何もしません。途中で止まっても、もう一度実行して大丈夫です。
- **添付後に確認する**：既定で、upload したあとにサーバー上のファイルと一致しているかを確認します。
- **最後に lock する**：`lock()` すると eLabFTW の画面からも編集できなくなります。追加の添付があるなら、lock は最後にしてください。

::: tip lock したあとにファイルを足す
`with ... unlocked():` の中で操作すると、入るときに lock を外し、抜けるときに元の lock 状態へ戻します。途中でエラーになっても lock は戻ります。

```python
with elab.experiments.entry(EXP_ID).unlocked() as exp:
    exp.files.upload("./data/sampleA-300K/extra.dat")
```
:::

::: tip 試料ごとにまとめて添付する
[測定ごとに実験ノートを作る](/recipes/create-per-measurement) で作った `created`（試料名 → ID）があれば、試料名のフォルダごとに添付できます。

```python
for sample, exp_id in created.items():
    files = sorted(Path("./data", sample).glob("*.dat"))
    elab.experiments.entry(exp_id).files.upload(files)
```
:::

## 使っている関数

| 関数 | 詳しく |
| --- | --- |
| `files.upload()` | [5. 添付ファイルと画像](/manual/05) |
| `lock()` | [8. lock とタイムスタンプ](/manual/08) |
