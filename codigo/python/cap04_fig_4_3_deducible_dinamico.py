"""
Figura 4.3 — Demanda dinámica frente a un deducible no lineal.

Esquematiza el patrón de respuesta dinámica de la demanda por
atención de salud ante un esquema de cobertura con deducible
(Curto et al., 2021). Antes de que el gasto acumulado G_t cruce
el deducible D, el consumidor enfrenta el precio efectivo
completo (1) y consume a tasa baja r_1; una vez cruzado, enfrenta
precio cero y consume a tasa alta r_2 > r_1.

Valores ilustrativos:
  D   = 1,000 (deducible anual, unidades monetarias)
  r_1 =    50 / mes (tasa pre-deducible)
  r_2 =   150 / mes (tasa post-deducible)

Verificaciones numéricas embebidas:
  1. r_2 > r_1 (post-deducible más agresivo).
  2. G_t monotónicamente creciente.
  3. t* = D / r_1 = 20 meses (tiempo de cruce del deducible).

Código de reproducibilidad de «Economía de la Salud».
"""

import matplotlib.pyplot as plt
import numpy as np

from config import OUT_DIR


DEDUCIBLE = 1000.0
TASA_PRE = 50.0
TASA_POST = 150.0


def trayectoria_gasto(t_array):
    """Computa G_t para un array de tiempos t (en meses)."""
    t_estrella = DEDUCIBLE / TASA_PRE
    G = np.where(
        t_array < t_estrella,
        TASA_PRE * t_array,
        DEDUCIBLE + TASA_POST * (t_array - t_estrella),
    )
    return G


def verificar_regimenes():
    """Verifica r_2 > r_1 y t* = D / r_1 = 20 meses."""
    assert TASA_POST > TASA_PRE, (
        f"r_2 ({TASA_POST}) no es mayor que r_1 ({TASA_PRE})"
    )

    t_estrella = DEDUCIBLE / TASA_PRE
    t_estrella_esperado = 20.0
    assert abs(t_estrella - t_estrella_esperado) < 1e-10, (
        f"t* difiere del esperado: {t_estrella} vs {t_estrella_esperado}"
    )

    print("Verificación 1 — Regímenes y tiempo de cruce:")
    print(f"  r_1 (pre-deducible)  = {TASA_PRE:>6.1f} u.m. / mes")
    print(f"  r_2 (post-deducible) = {TASA_POST:>6.1f} u.m. / mes")
    print( "  r_2 > r_1: [OK]")
    print(f"  t* = D / r_1 = {DEDUCIBLE:.0f} / {TASA_PRE:.0f}"
          f" = {t_estrella:.0f} meses  [OK]")
    return t_estrella


def verificar_monotonicidad():
    """Verifica que G_t es monotónicamente creciente en t."""
    t_array = np.linspace(0, 24, 1000)
    G_array = trayectoria_gasto(t_array)

    diferencias = np.diff(G_array)
    assert np.all(diferencias >= 0), (
        "G_t no es monotónicamente creciente"
    )

    print("Verificación 2 — Monotonicidad de G_t:")
    print( "  Trayectoria G_t en t ∈ [0, 24] meses: creciente  [OK]")
    print(f"  G(0)   = {G_array[0]:>7.1f} u.m.")
    print(f"  G(t*)  = {trayectoria_gasto(np.array([20.0]))[0]:>7.1f} u.m.")
    print(f"  G(24)  = {G_array[-1]:>7.1f} u.m.")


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


def generar_figura():
    """Construye la figura de tasa de consumo vs gasto acumulado."""
    fig, ax = plt.subplots(figsize=(6.5, 4.5))

    G_max = 2500.0

    G_pre = np.linspace(0, DEDUCIBLE, 100, endpoint=False)
    G_post = np.linspace(DEDUCIBLE, G_max, 200)
    ax.plot(G_pre, np.full_like(G_pre, TASA_PRE),
            color="black", linewidth=1.5)
    ax.plot(G_post, np.full_like(G_post, TASA_POST),
            color="black", linewidth=1.5)

    ax.axvline(
        x=DEDUCIBLE,
        color="gray", linewidth=0.8,
        linestyle="--", alpha=0.7,
    )

    ax.scatter(
        [DEDUCIBLE, DEDUCIBLE],
        [TASA_PRE, TASA_POST],
        facecolors=["white", "black"],
        edgecolors="black",
        s=40, zorder=3,
        linewidth=0.8,
    )

    ax.annotate(
        f"$r_1 = {TASA_PRE:.0f}$\n(precio efectivo $= 1$)",
        xy=(500, TASA_PRE),
        xytext=(500, 90),
        fontsize=10, ha="center", va="bottom",
    )
    ax.annotate(
        f"$r_2 = {TASA_POST:.0f}$\n(precio efectivo $= 0$)",
        xy=(1750, TASA_POST),
        xytext=(1750, 185),
        fontsize=10, ha="center", va="bottom",
    )

    ax.text(
        DEDUCIBLE, 8,
        f"$G_t = D = {DEDUCIBLE:.0f}$",
        ha="center", va="bottom",
        fontsize=9, color="gray", style="italic",
    )

    ax.set_xlabel("Gasto acumulado en el año, $G_t$")
    ax.set_ylabel(
        "Tasa de consumo, $dG/dt$\n(unidades monetarias / mes)"
    )
    ax.set_xlim(0, G_max)
    ax.set_ylim(0, 210)

    fig.tight_layout()
    return fig


def main():
    print("=" * 60)
    print("Figura 4.3 — Demanda dinámica frente a deducible no lineal")
    print("Curto et al. (2021)")
    print("=" * 60)
    print()

    verificar_regimenes()
    print()
    verificar_monotonicidad()
    print()

    configurar_rcparams()
    fig = generar_figura()

    basename = "cap04_fig_4_3_deducible_dinamico"
    fig.savefig(OUT_DIR / f"{basename}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT_DIR / f"{basename}.pdf", bbox_inches="tight")

    print("Figuras generadas:")
    print(f"  {basename}.png (300 dpi)")
    print(f"  {basename}.pdf (vectorial)")
    print()
    print("=" * 60)


if __name__ == "__main__":
    main()
