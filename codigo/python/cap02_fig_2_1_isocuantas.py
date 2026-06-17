"""
cap02_fig_2_1_isocuantas.py
Figura 2.1 del Cap. 2 (La salud como bien económico): isocuantas
de la función de producción de salud con dos insumos —tiempo
dedicado a salud (TH) y atención de salud (M)— y dos líneas de
isocosto que ilustran el efecto sustitución cuando varía el
salario.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
from config import OUT_DIR
OUTDIR = OUT_DIR

# --- Función de producción Cobb-Douglas ----------------------------------
# I = A * TH^alpha * M^(1-alpha), con alpha = 0.4, A = 1 (ilustrativo).
ALPHA = 0.4
A = 1.0


def isocuanta_TH(M: np.ndarray, I: float, alpha: float = ALPHA, A: float = A) -> np.ndarray:
    """Despeja TH dada la cantidad de M y el nivel de salud I."""
    return (I / (A * M ** (1 - alpha))) ** (1 / alpha)


def isocosto_TH(M: np.ndarray, slope: float, M_tg: float, TH_tg: float) -> np.ndarray:
    """Línea de isocosto de pendiente `slope` que pasa por (M_tg, TH_tg)."""
    return TH_tg + slope * (M - M_tg)


def punto_tangencia(I: float, slope: float, alpha: float = ALPHA, A: float = A):
    """Calcula el punto (M*, TH*) donde la pendiente de la isocuanta
    iguala la pendiente del isocosto (slope = -P_M / W).

    Para Cobb-Douglas I = A · TH^α · M^(1−α):
      ∂I/∂TH = α · I / TH ;   ∂I/∂M = (1−α) · I / M
      TMS    = (∂I/∂M) / (∂I/∂TH) = [(1−α)/α] · TH/M
    En el óptimo TMS = P_M/W = -slope, luego
      TH/M     = [α/(1−α)] · (-slope)
      M/TH     = [(1−α)/α] / (-slope)
    Sustituyendo M = (M/TH) · TH en la isocuanta:
      I = A · TH · (M/TH)^(1−α)
      TH* = I / (A · (M/TH)^(1−α))
      M*  = (M/TH) · TH*
    """
    M_over_TH = (1 - alpha) / (alpha * (-slope))
    TH_tg = I / (A * M_over_TH ** (1 - alpha))
    M_tg = M_over_TH * TH_tg
    return M_tg, TH_tg


def main() -> int:
    OUTDIR.mkdir(parents=True, exist_ok=True)

    # Estilo sobrio.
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

    M_grid = np.linspace(0.1, 5.0, 400)
    niveles_I = [1.0, 2.0, 3.0]
    colores_iso = ["#888888", "#444444", "#000000"]

    # Isocuantas
    for I, c in zip(niveles_I, colores_iso):
        TH = isocuanta_TH(M_grid, I)
        ax.plot(M_grid, TH, color=c, linewidth=1.2,
                label=f"I = {I:.0f}")

    # Tangentes a I = 2 con dos pendientes (-P_M/W).
    # Cuando W aumenta, |pendiente| = P_M/W disminuye (recta menos
    # empinada). Por tanto:
    #   pendiente -3  ↔  W bajo  (P_M/W alto)
    #   pendiente -1  ↔  W alto  (P_M/W bajo)
    I_tg = 2.0
    pendientes = [-3.0, -1.0]
    etiquetas_W = ["Salario W bajo (P_M/W = 3)",
                   "Salario W alto (P_M/W = 1)"]
    estilos = [":", "--"]

    for slope, etiq, est in zip(pendientes, etiquetas_W, estilos):
        M_tg, TH_tg = punto_tangencia(I_tg, slope)
        # Línea de isocosto: trazar en torno al punto de tangencia.
        M_iso = np.linspace(0.1, 5.0, 200)
        TH_iso = isocosto_TH(M_iso, slope, M_tg, TH_tg)
        # Recortar valores no físicos.
        mask = (TH_iso > 0) & (TH_iso < 5.5)
        ax.plot(M_iso[mask], TH_iso[mask],
                color="black", linewidth=0.9, linestyle=est, label=etiq)
        ax.plot(M_tg, TH_tg, marker="o", color="black",
                markersize=6, zorder=5)
        ax.annotate(f"  ({M_tg:.2f}, {TH_tg:.2f})",
                    xy=(M_tg, TH_tg),
                    xytext=(8, 4), textcoords="offset points",
                    fontsize=9)

    # Anotación: efecto sustitución.
    # Salario alto ↔ pendiente -1 (P_M/W bajo) → punto sureste de la
    # isocuanta: más M, menos TH.
    M_W_bajo, TH_W_bajo = punto_tangencia(I_tg, -3.0)   # noroeste
    M_W_alto, TH_W_alto = punto_tangencia(I_tg, -1.0)   # sureste
    ax.annotate(
        "Efecto sustitución:\nsalario alto → más M, menos TH",
        xy=(M_W_alto, TH_W_alto),
        xytext=(M_W_alto + 0.6, TH_W_alto + 1.4),
        fontsize=9,
        ha="left",
        arrowprops=dict(arrowstyle="->", color="black", linewidth=0.7),
    )

    ax.set_xlabel("Atención de salud (M)")
    ax.set_ylabel("Tiempo dedicado a salud (TH)")
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 5)
    ax.set_xticks(np.arange(0, 5.1, 1))
    ax.set_yticks(np.arange(0, 5.1, 1))
    ax.legend(loc="upper right", frameon=False, fontsize=9)

    fig.tight_layout()

    out_png = OUTDIR / "fig_2_1_isocuantas.png"
    out_pdf = OUTDIR / "fig_2_1_isocuantas.pdf"
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    fig.savefig(out_pdf, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] {out_png.relative_to(ROOT)}  ({out_png.stat().st_size/1024:.1f} KB)")
    print(f"[OK] {out_pdf.relative_to(ROOT)}  ({out_pdf.stat().st_size/1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
