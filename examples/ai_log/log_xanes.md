### 目的

Fe K 吸収端の XANES で、Fe の価数ごとに吸収端の位置（E0）がどれだけずれるかを確かめる。

### やったこと

1. 3 試料（Fe foil、FeO、Fe2O3）のスペクトルを読み込み、プリエッジとポストエッジで規格化した
2. 規格化したスペクトルの 1 次微分が最大になるエネルギーを E0 とした

### 結果

| 試料 | 価数 | E0 (eV) | Fe foil からのずれ (eV) | ホワイトライン強度 |
|---|---|--:|--:|--:|
| Fe foil | 0 | 7112.0 | 0.0 | 1.05 |
| FeO | +2 | 7118.4 | +6.4 | 1.45 |
| Fe2O3 | +3 | 7122.6 | +10.6 | 1.55 |

![Fe K-edge XANES（規格化）](fe_k_xanes.png)

SVG 版:

![Fe K-edge XANES（SVG）](fe_k_xanes.svg)

元データ: [fe_k_xanes.csv](fe_k_xanes.csv)

### 解析に使ったコード

```python
import numpy as np

def normalize(e, mu, e0, pre=(-150, -30), post=(50, 300)):
    m_pre = (e > e0 + pre[0]) & (e < e0 + pre[1])
    m_post = (e > e0 + post[0]) & (e < e0 + post[1])
    a = np.polyfit(e[m_pre], mu[m_pre], 1)
    b = np.polyfit(e[m_post], mu[m_post], 2)
    jump = np.polyval(b, e0) - np.polyval(a, e0)
    return (mu - np.polyval(a, e)) / jump

def find_e0(e, mu):
    d = np.gradient(mu, e)
    return e[np.argmax(d)]

for name, (e, mu) in spectra.items():
    e0 = find_e0(e, mu)
    norm = normalize(e, mu, e0)
    print(f"{name:8s} E0 = {e0:.1f} eV")
```

### 考察・次にやること

- 価数が 1 上がると E0 はおよそ 4〜6 eV 高エネルギー側にずれた。文献の傾向と合う
- 次は混合価数の試料で、FeO と Fe2O3 の線形結合フィッティングを試す
