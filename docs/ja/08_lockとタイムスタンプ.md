# 8. lock とタイムスタンプ

entry の lock / unlock / timestamp と、lock された entry を安全に書き換える方法です。

## まずはこれだけ

```python
with elab.items.entry(item_id).unlocked() as entry:
    entry.fields["purity"] = "99.9%"
    entry.files.upload("coa.pdf")
```

with に入るときに lock を外し、抜けるとき（例外のときも）に元の状態に戻します。lock されていなければ何もしません。

## `unlocked()` のオプション

```python
# 元の状態によらず、終わったら必ず lock する（確定させる運用）
with elab.experiments.entry(experiment_id).unlocked(relock=True) as entry:
    entry.patch(body=new_body)
```

| `relock` | with を抜けるとき |
| --- | --- |
| `None`（既定） | 元の状態に戻す（lock されていたら lock し直す） |
| `True` | 元の状態によらず lock する |
| `False` | lock しない |

## lock / unlock / timestamp を直接呼ぶ

```python
# Experiment
elab.experiments.entry(experiment_id).timestamp()
elab.experiments.entry(experiment_id).lock()
elab.experiments.entry(experiment_id).unlock()

# Resource / Database item
elab.items.entry(item_id).timestamp()
elab.items.entry(item_id).lock()
elab.items.entry(item_id).unlock()

elab.items.entry(item_id).is_locked()   # 今 lock されているか（True / False）
```

通常は、metadata の更新、ファイルの添付、画像の追加、リンクの作成などをしたあとに `lock()` や `timestamp()` を実行します。

## `force` について（eLabFTW 6.x の lock は toggle）

`lock()` / `unlock()` は既定（`force=True`）で `forcelock` / `forceunlock` action を使うので、何度呼んでも結果は同じです。

`force=False` を指定すると、現在の lock 状態を確かめてから `lock` action を送ります。eLabFTW 6.x の `lock` action は状態を反転（toggle）し、6.0.6 には `unlock` action が無い（`Invalid update target.` になる）ためです。

## 注意

- timestamp は取り消せません。対象をよく確かめてから実行してください。

次は [9. HTML の表と Steps](09_HTMLの表とSteps.md) へ。
