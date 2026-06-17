"""
Figura 7.1 — Panel comparado de indicadores de sistemas de salud.

Panel 2×3 que compara 6 países representativos de tres tipologías
en 6 indicadores (Tabla 7.1).

Fuentes
-------
- OECD Health Statistics 2023 / Health at a Glance 2023 (Reino Unido,
  Suecia, Alemania, Países Bajos, México; año de referencia 2022 para
  gasto total y per cápita; 2021 para cobertura formal y OOP; 2022
  para esperanza de vida; 2020 para Reino Unido esperanza de vida).
- Ministerio de Salud (2021), Cuentas de Salud Perú 2002-2019 (Perú
  año 2019: gasto %PIB total y público, gasto OOP).
- Banco Mundial WDI: SH.XPD.CHEX.PP.CD (per cápita PPP Perú 2019);
  SP.DYN.LE00.IN (esperanza de vida Perú 2019).
- INEI-ENAHO Módulo 400 (Perú año 2024: cobertura formal aproximada
  por afiliación reportada por hogares; el agregado MINSA 2019 no
  reporta cifra única de afiliación nacional).

Datos hardcodeados por convención del repo. El script es reproducible:
regenera los archivos PNG y SVG sin requerir conexión a red ni
microdatos.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

from config import OUT_DIR


# --- Datos ----------------------------------------------------------

PAISES = ["Reino Unido", "Suecia", "Alemania", "Países Bajos",
          "México", "Perú"]
TIPOLOGIA = ["Beveridge", "Beveridge", "Bismarck", "Bismarck",
             "Segmentado", "Segmentado"]

# Indicadores: 6 paneles ordenados 2 filas × 3 columnas.
# Cada dict: titulo, unidad, valores (6 valores en orden de PAISES).
INDICADORES = [
    {
        "titulo": "Gasto total en salud",
        "unidad": "% PIB",
        "valores": [11.3, 10.7, 12.7, 10.2, 5.5, 5.2],
    },
    {
        "titulo": "Gasto per cápita",
        "unidad": "USD PPP",
        "valores": [5493, 6438, 8011, 6729, 1181, 709],
    },
    {
        "titulo": "Esperanza de vida al nacer",
        "unidad": "años",
        "valores": [80.4, 83.1, 80.8, 81.4, 75.4, 76.3],
    },
    {
        "titulo": "Gasto de bolsillo",
        "unidad": "% gasto total",
        "valores": [12.7, 13.1, 12.0, 9.4, 41.4, 28.3],
    },
    {
        "titulo": "Cobertura formal de salud",
        "unidad": "% población",
        "valores": [100.0, 100.0, 99.9, 99.9, 72.4, 90.7],
    },
    {
        "titulo": "Gasto público en salud",
        "unidad": "% PIB",
        "valores": [9.3, 9.2, 10.9, 8.6, 2.9, 3.0],
    },
]

# Paleta colorblind-safe (azul/verde/naranja, distinguibles para
# protanopia, deuteranopia y tritanopia).
COLORES = {
    "Beveridge":  "#1f77b4",   # azul
    "Bismarck":   "#2ca02c",   # verde
    "Segmentado": "#ff7f0e",   # naranja
}


# --- Helpers --------------------------------------------------------

def fmt_valor(v: float) -> str:
    """Formatea valor para etiqueta sobre la barra."""
    if v >= 1000:
        return f"{v:,.0f}".replace(",", " ")
    if v >= 100:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    if v == int(v):
        return f"{int(v)}"
    return f"{v:.1f}"


# --- Main -----------------------------------------------------------

def main() -> int:
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 8.5))
    axes_flat = axes.flatten()

    colores_barras = [COLORES[t] for t in TIPOLOGIA]

    for i, indicador in enumerate(INDICADORES):
        ax = axes_flat[i]
        valores = indicador["valores"]
        bars = ax.bar(
            range(len(PAISES)), valores,
            color=colores_barras, edgecolor="black", linewidth=0.5,
        )
        ax.set_title(
            f"{indicador['titulo']}\n({indicador['unidad']})",
            fontsize=11, pad=8,
        )
        ax.set_xticks(range(len(PAISES)))
        ax.set_xticklabels(PAISES, rotation=30, ha="right", fontsize=9)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.set_axisbelow(True)
        # Margen superior para que las etiquetas no se corten
        ymax = max(valores) * 1.12
        ax.set_ylim(0, ymax)
        # Etiqueta valor sobre cada barra
        for bar, valor in zip(bars, valores):
            altura = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2, altura,
                fmt_valor(valor),
                ha="center", va="bottom", fontsize=8,
            )

    # Leyenda compartida (parches de color por tipología)
    handles = [
        mpatches.Patch(color=color, label=tipo)
        for tipo, color in COLORES.items()
    ]
    fig.legend(
        handles=handles,
        loc="upper center", ncol=3, fontsize=10,
        bbox_to_anchor=(0.5, 0.965), frameon=False,
    )

    fig.suptitle(
        "Figura 7.1. Indicadores comparados de sistemas de salud",
        fontsize=13, y=0.995,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])

    png_path = OUT_DIR / "figura_7_1.png"
    svg_path = OUT_DIR / "figura_7_1.svg"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(svg_path, bbox_inches="tight")
    plt.close(fig)

    print(f"Figuras generadas en {OUT_DIR}/", flush=True)
    print(f"  - {png_path.name} ({png_path.stat().st_size / 1024:.1f} KB)")
    print(f"  - {svg_path.name} ({svg_path.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
