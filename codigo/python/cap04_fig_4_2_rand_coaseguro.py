"""
Figura 4.2 — Respuesta de la demanda al coaseguro (esquema RAND).

Reproduce el patrón empírico canónico del RAND Health Insurance
Experiment (Manning et al., 1987, Cuadro 4) mostrando el gasto
anual per cápita relativo al plan sin coaseguro, E(c)/E(0), como
función del coaseguro c, para los cuatro planes con coaseguro
lineal: c = 0%, 25%, 50%, 95%.

Verificaciones numéricas embebidas:
  1. Elasticidad-arc (fórmula midpoint) entre c=0 y c=0.25.
     Nota: con los Q canónicos del Cuadro 4 y la fórmula midpoint
     estándar, la elasticidad resulta -0.105. La cifra de "≈ -0.2"
     reportada por Manning proviene de regresión sobre el dataset
     individual completo; el cuerpo del Cap. 4 (§4.2.2) distingue
     las dos magnitudes.
  2. Saturación: |E(0.95) - E(0.50)| / E(0.50) < 0.05.

Código de reproducibilidad de «Economía de la Salud».
"""

import matplotlib.pyplot as plt
import numpy as np

from config import OUT_DIR


def datos_canonicos():
    """Devuelve los cuatro puntos canónicos del RAND HIE.

    Valores extraídos de Manning et al. (1987, Cuadro 4) para el
    gasto total en atención médica, normalizado al plan sin
    coaseguro.
    """
    coaseguro = np.array([0.00, 0.25, 0.50, 0.95])
    gasto_relativo = np.array([1.00, 0.81, 0.69, 0.69])
    return coaseguro, gasto_relativo


def verificar_elasticidad_arc(c, Q):
    """Computa y verifica la elasticidad-arc midpoint c=0 -> c=0.25.

    Fórmula estándar:
        epsilon = (DeltaQ / Q_bar) / (Deltac / c_bar)
    donde Q_bar = (Q1+Q2)/2 y c_bar = (c1+c2)/2.
    """
    dQ = Q[1] - Q[0]
    Q_bar = (Q[0] + Q[1]) / 2.0
    dc = c[1] - c[0]
    c_bar = (c[0] + c[1]) / 2.0

    elasticidad = (dQ / Q_bar) / (dc / c_bar)

    # Valor esperado, computado analíticamente con los Q canónicos.
    elasticidad_esperada = -0.10497237569060776
    assert abs(elasticidad - elasticidad_esperada) < 1e-6, (
        f"Elasticidad-arc midpoint difiere del valor esperado:\n"
        f"  Computada: {elasticidad}\n"
        f"  Esperada:  {elasticidad_esperada}"
    )

    print("Verificación 1 — Elasticidad-arc midpoint c=0 -> c=0.25:")
    print(f"  Computada: {elasticidad:.6f}")
    print( "  Nota: §4.2.2 del Cap. 4 distingue las dos magnitudes —")
    print( "        -0.10 (arc-midpoint de dos puntos sobre el Cuadro 4)")
    print( "        vs. -0.20 (estimación de regresión de Manning et al.")
    print( "        sobre el dataset individual completo). Ambas son")
    print( "        consistentes con demanda inelástica.")
    return elasticidad


def verificar_saturacion(c, Q):
    """Verifica que |E(0.95) - E(0.50)| / E(0.50) < 0.05."""
    idx_50, idx_95 = 2, 3
    saturacion = abs(Q[idx_95] - Q[idx_50]) / Q[idx_50]
    assert saturacion < 0.05, (
        f"Saturación viola umbral: {saturacion:.4f} >= 0.05"
    )

    print("Verificación 2 — Saturación |E(0.95) - E(0.50)| / E(0.50):")
    print(f"  Valor: {saturacion:.6f}")
    print( "  Umbral: < 0.05  [OK]")
    return saturacion


def configurar_rcparams():
    """Tipografía serif sobria."""
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Computer Modern Roman"],
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "black",
        "axes.labelsize": 11,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.frameon": False,
        "legend.fontsize": 10,
        "figure.dpi": 300,
    })


def generar_figura(c, Q):
    """Construye la figura de gasto relativo vs coaseguro."""
    fig, ax = plt.subplots(figsize=(6.5, 4.5))

    # Curva ajustada por interpolación lineal entre los cuatro puntos.
    c_grid = np.linspace(0, 0.95, 200)
    Q_grid = np.interp(c_grid, c, Q)
    ax.plot(c_grid, Q_grid, color="black", linewidth=1.2, alpha=0.6)

    # Puntos canónicos del experimento.
    ax.scatter(c, Q, color="black", s=50, zorder=3)

    # Etiquetas sobre cada punto.
    for ci, qi in zip(c, Q):
        pct = int(round(ci * 100))
        ax.annotate(
            f"$c = {pct}\\%$",
            xy=(ci, qi),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=9,
        )

    # Anotación de saturación.
    ax.annotate(
        "Saturación",
        xy=(0.72, 0.69),
        xytext=(0.45, 0.88),
        fontsize=9,
        style="italic",
        arrowprops=dict(
            arrowstyle="->",
            color="gray",
            connectionstyle="arc3,rad=-0.2",
        ),
    )

    ax.set_xlabel("Coaseguro $c$")
    ax.set_ylabel("Gasto anual relativo al plan sin coaseguro,\n$E(c)/E(0)$")
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(0.55, 1.10)
    ax.set_xticks([0, 0.25, 0.50, 0.75, 0.95])
    ax.set_xticklabels(["0", "0.25", "0.50", "0.75", "0.95"])

    fig.tight_layout()
    return fig


def main():
    print("=" * 60)
    print("Figura 4.2 — Respuesta de la demanda al coaseguro")
    print("Esquema RAND HIE (Manning et al., 1987)")
    print("=" * 60)
    print()

    c, Q = datos_canonicos()
    verificar_elasticidad_arc(c, Q)
    print()
    verificar_saturacion(c, Q)
    print()

    configurar_rcparams()
    fig = generar_figura(c, Q)

    basename = "cap04_fig_4_2_rand_coaseguro"
    fig.savefig(OUT_DIR / f"{basename}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT_DIR / f"{basename}.pdf", bbox_inches="tight")

    print("Figuras generadas:")
    print(f"  {basename}.png (300 dpi)")
    print(f"  {basename}.pdf (vectorial)")
    print()
    print("=" * 60)


if __name__ == "__main__":
    main()
