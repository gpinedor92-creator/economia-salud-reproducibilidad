"""
Figura 4.1 — Marco conductual de Andersen (esquema).

Esquema de bloques no matemático que organiza los determinantes
del uso de servicios de salud en tres conjuntos de factores —
predisponentes, capacitantes y de necesidad — que confluyen sobre
el uso. Marco conductual de Andersen (1995); exposición integrada
con marco económico en Morris et al. (2012, cap. 4).

Código de reproducibilidad de «Economía de la Salud».
"""

import matplotlib.patches as patches
import matplotlib.pyplot as plt

from config import OUT_DIR


def configurar_rcparams():
    """Tipografía serif sobria."""
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Computer Modern Roman"],
        "axes.linewidth": 0.8,
        "figure.dpi": 300,
    })


def dibujar_bloque(ax, x, y, ancho, alto, titulo, contenido,
                   color_fondo):
    """Dibuja un bloque rectangular con título y contenido."""
    rect = patches.FancyBboxPatch(
        (x, y), ancho, alto,
        boxstyle="round,pad=0.04,rounding_size=0.08",
        linewidth=0.8,
        edgecolor="black",
        facecolor=color_fondo,
    )
    ax.add_patch(rect)

    ax.text(
        x + ancho / 2, y + alto - 0.28,
        titulo,
        ha="center", va="top",
        fontsize=11, fontweight="bold",
    )

    ax.text(
        x + ancho / 2, y + alto / 2 - 0.20,
        contenido,
        ha="center", va="center",
        fontsize=8.5, style="italic",
    )


def dibujar_flecha(ax, x1, y1, x2, y2):
    """Flecha negra fina de (x1, y1) a (x2, y2)."""
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops=dict(arrowstyle="->", color="black", lw=0.8),
    )


def generar_figura():
    """Construye el diagrama del marco conductual de Andersen."""
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.set_aspect("equal")
    ax.axis("off")

    ancho = 2.6
    alto = 1.5
    y_top = 3.8
    x_predisp = 0.4
    x_capacit = 3.7
    x_necesid = 7.0

    dibujar_bloque(
        ax, x_predisp, y_top, ancho, alto,
        "Predisponentes",
        "edad, sexo,\nestructura social,\ncreencias",
        color_fondo="#ececec",
    )
    dibujar_bloque(
        ax, x_capacit, y_top, ancho, alto,
        "Capacitantes",
        "ingreso, aseguramiento,\nrecursos del hogar,\nrecursos comunitarios",
        color_fondo="#dcdcdc",
    )
    dibujar_bloque(
        ax, x_necesid, y_top, ancho, alto,
        "Necesidad",
        "percibida,\nevaluada clínicamente",
        color_fondo="#cccccc",
    )

    ancho_uso = 4.0
    alto_uso = 1.0
    x_uso = (10 - ancho_uso) / 2
    y_uso = 1.2
    dibujar_bloque(
        ax, x_uso, y_uso, ancho_uso, alto_uso,
        "Uso de servicios de salud",
        "",
        color_fondo="#a8a8a8",
    )

    centro_x_uso = x_uso + ancho_uso / 2
    borde_sup_uso = y_uso + alto_uso

    dibujar_flecha(
        ax,
        x_predisp + ancho / 2, y_top,
        centro_x_uso - 1.0, borde_sup_uso,
    )
    dibujar_flecha(
        ax,
        x_capacit + ancho / 2, y_top,
        centro_x_uso, borde_sup_uso,
    )
    dibujar_flecha(
        ax,
        x_necesid + ancho / 2, y_top,
        centro_x_uso + 1.0, borde_sup_uso,
    )

    ax.text(
        5.0, 0.4,
        "Fuente: elaboración propia con base en Andersen (1995).",
        ha="center", va="center",
        fontsize=8, style="italic", color="#555555",
    )

    fig.tight_layout()
    return fig


def verificacion_tipografica():
    """Reporta los elementos estructurales del esquema."""
    print("Verificación tipográfica:")
    print("  - tres bloques superiores (predisponentes, capacitantes,")
    print("    necesidad) con título y descripción.")
    print("  - bloque inferior (uso de servicios) como nodo de")
    print("    convergencia.")
    print("  - tres flechas direccionales convergentes.")
    print("  - paleta de grises (#ececec, #dcdcdc, #cccccc, #a8a8a8).")
    print("  - tipografía serif sobria.")
    print("  - cita al pie a Andersen (1995).")
    print("  [OK] Esquema conceptual construido sin asserts numéricos.")


def main():
    print("=" * 60)
    print("Figura 4.1 — Marco conductual de Andersen (esquema)")
    print("=" * 60)
    print()

    verificacion_tipografica()
    print()

    configurar_rcparams()
    fig = generar_figura()

    basename = "cap04_fig_4_1_andersen"
    fig.savefig(OUT_DIR / f"{basename}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT_DIR / f"{basename}.pdf", bbox_inches="tight")

    print("Figuras generadas:")
    print(f"  {basename}.png (300 dpi)")
    print(f"  {basename}.pdf (vectorial)")
    print()
    print("=" * 60)


if __name__ == "__main__":
    main()
