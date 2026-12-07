"""Make the demo plot and data for the AI log example (needs numpy and matplotlib).

    python make_plot.py            -> fe_k_xanes.png / fe_k_xanes.svg / fe_k_xanes.csv

The spectra are made up (arctan edge + a Gaussian white line); they only stand in for real data.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

here = Path(__file__).parent
e = np.linspace(7080, 7200, 481)


def edge(e0, wl, width=1.6, rng=np.random.default_rng(0)):
    mu = 0.5 + np.arctan((e - e0) / width) / np.pi + wl * np.exp(-((e - e0 - 6) / 4) ** 2)
    return mu + rng.normal(0, 0.004, e.size)


samples = {"Fe foil": edge(7112.0, 0.05), "FeO": edge(7118.4, 0.45), "Fe2O3": edge(7122.6, 0.55)}

fig, ax = plt.subplots(figsize=(6.4, 3.8), dpi=150)
for name, mu in samples.items():
    ax.plot(e, mu, lw=1.4, label=name)
ax.set_xlabel("Energy (eV)")
ax.set_ylabel("Normalized μ(E)")
ax.set_xlim(7090, 7170)
ax.legend(frameon=False)
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(here / "fe_k_xanes.png")
fig.savefig(here / "fe_k_xanes.svg")

with open(here / "fe_k_xanes.csv", "w", encoding="utf-8") as f:
    f.write("energy_eV," + ",".join(samples) + "\n")
    for i, x in enumerate(e):
        f.write(f"{x:.2f}," + ",".join(f"{mu[i]:.5f}" for mu in samples.values()) + "\n")
print("wrote fe_k_xanes.png / .svg / .csv")
