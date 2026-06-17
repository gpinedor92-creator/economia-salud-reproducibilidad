"""
cap02_fig_2_2_mec.py
Figura 2.2 del Cap. 2: curva MEC (Marginal Efficiency of Capital
salud) decreciente y dos líneas horizontales del costo de uso del
capital salud (joven vs. mayor), con sus respectivos H* de
intersección. Ilustra cómo aumenta la depreciación con la edad y
desplaza el stock óptimo hacia abajo.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
from config import OUT_DIR
OUTDIR = OUT_DIR

# Parámetros (ilustrativos, no calibrados)
G_0 = 0.1
ETA = 0.5    # rendimientos decrecientes en MEC
W = 1.0
PI = 1.0
R = 0.04
DELTA_JOVEN = 0.02
DELTA_MAYOR = 0.06


def MEC(H: np.ndarray, G_0: float = G_0, eta: float = ETA,
        W: float = W, pi: float = PI) -> np.ndarray:
    """MEC(H) = (W * G(H)) / pi  con G(H) = G_0 * H^(-eta)."""
    return (W * G_0 * H ** (-eta)) / pi


def H_star(usercost: float, G_0: float = G_0, eta: float = ETA,
           W: float = W, pi: float = PI) -> float:
    """Iguala MEC(H) = costo de uso → H* = (W*G_0/(pi*usercost))^(1/eta)."""
    return (W * G_0 / (pi * usercost)) ** (1.0 / eta)


def main() -> int:
    OUTDIR.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Computer Modern Roman", "Times New Roman"],
            "font.size": 11,
            "axes.linewidth": 0.8,
            "axes.edgecolor": "black",
            "axes.labelcolor": "black",
            "xtick.color": "black",
            "ytick.color": "black",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 300,
        }
    )

    fig, ax = plt.subplots(figsize=(6.5, 5.0))

    # Computo en [1, 50]. Visualización con
    # zoom en [0, 10] para que los H* sean distinguibles.
    H_grid = np.linspace(1.0, 50.0, 600)
    mec = MEC(H_grid)

    ax.plot(H_grid, mec, color="black", linewidth=1.4,
            label="MEC(H)")

    user_joven = R + DELTA_JOVEN
    user_mayor = R + DELTA_MAYOR

    H_joven = H_star(user_joven)
    H_mayor = H_star(user_mayor)

    # Líneas horizontales del costo de uso
    ax.axhline(user_joven, color="#444444", linewidth=0.9, linestyle="--",
               label=f"r + δ_joven = {user_joven:.2f}")
    ax.axhline(user_mayor, color="#888888", linewidth=0.9, linestyle=":",
               label=f"r + δ_mayor = {user_mayor:.2f}")

    # Intersecciones marcadas con líneas verticales punteadas
    for H_ast, lbl, y_ast in [
        (H_joven, r"$H^*_{\mathrm{joven}}$", user_joven),
        (H_mayor, r"$H^*_{\mathrm{mayor}}$", user_mayor),
    ]:
        ax.plot([H_ast, H_ast], [0, y_ast], color="black",
                linestyle=":", linewidth=0.7)
        ax.plot(H_ast, y_ast, marker="o", color="black",
                markersize=5, zorder=5)

    # Etiquetas de H* posicionadas explícitamente para evitar solape.
    ax.annotate(
        rf"$H^*_{{\mathrm{{mayor}}}} = {H_mayor:.1f}$",
        xy=(H_mayor, user_mayor),
        xytext=(H_mayor + 0.5, user_mayor + 0.012),
        ha="left", va="bottom", fontsize=9,
        arrowprops=dict(arrowstyle="-", color="black", linewidth=0.5),
    )
    ax.annotate(
        rf"$H^*_{{\mathrm{{joven}}}} = {H_joven:.1f}$",
        xy=(H_joven, user_joven),
        xytext=(H_joven + 0.7, user_joven + 0.012),
        ha="left", va="bottom", fontsize=9,
        arrowprops=dict(arrowstyle="-", color="black", linewidth=0.5),
    )

    # Flecha mostrando el desplazamiento de joven → mayor (H* disminuye).
    y_arrow = (user_joven + user_mayor) / 2
    ax.annotate(
        "",
        xy=(H_mayor + 0.05, y_arrow),
        xytext=(H_joven - 0.05, y_arrow),
        arrowprops=dict(arrowstyle="->", color="black", linewidth=0.9),
    )
    ax.text(
        (H_joven + H_mayor) / 2,
        y_arrow + 0.004,
        "Edad ↑ → δ ↑ → H* ↓",
        ha="center", va="bottom",
        fontsize=9,
        style="italic",
    )

    ax.set_xlabel("Stock de capital salud (H)")
    ax.set_ylabel("Tasa monetaria de retorno / costo de uso")
    ax.set_xlim(0, 10)   # zoom visual; cómputo en [1, 50] sigue intacto
    ymax = MEC(np.array([1.0]))[0] * 1.10
    ax.set_ylim(0, ymax)
    ax.legend(loc="upper right", frameon=False, fontsize=9)

    fig.tight_layout()

    out_png = OUTDIR / "fig_2_2_mec.png"
    out_pdf = OUTDIR / "fig_2_2_mec.pdf"
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    fig.savefig(out_pdf, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] {out_png.relative_to(ROOT)}  ({out_png.stat().st_size/1024:.1f} KB)")
    print(f"[OK] {out_pdf.relative_to(ROOT)}  ({out_pdf.stat().st_size/1024:.1f} KB)")
    print(f"[INFO] H_joven* = {H_joven:.2f}  ;  H_mayor* = {H_mayor:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
