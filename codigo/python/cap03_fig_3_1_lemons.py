"""
cap03_fig_3_1_lemons.py — Figura 3.1 del Cap. 3 (Fallas de mercado en salud).

Modelo de Akerlof (1970): equilibrio degradado en el mercado de calidad
incierta. Especificación canónica:
    q ~ U[0, 2], V_s(q) = q, V_b(q) = alpha * q  con alpha = 3/2.

En el espacio (Q, p), adoptando la convención Q = p en el conjunto factible
(longitud del intervalo de vendedores que entran al mercado):
    p_s(Q)     = Q                   (oferta inversa)
    p_d_FI(Q)  = alpha * Q           (demanda con información plena)
    p_d(Q)     = (alpha / 2) * Q     (demanda con información asimétrica)

Verificación numérica (tolerancia 1e-3):
    1) alpha/2 < 1 (condición de colapso, Q* = 0).
    2) Ganancias del comercio bajo información plena:
       int_0^2 (alpha - 1) q dq = (alpha - 1) * 2 = 1  con alpha = 3/2.
       Verificación analítica + numérica (regla del trapecio).
    3) Cruce de p_s y p_d en el origen, a tres decimales.

Código de reproducibilidad de «Economía de la Salud».
"""

from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

# rcParams sobrios
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Computer Modern Roman", "Liberation Serif"],
    "font.size": 10,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "black",
    "xtick.direction": "out",
    "ytick.direction": "out",
    "legend.frameon": False,
    "savefig.dpi": 300,
    "figure.dpi": 100,
})

# Parámetros del modelo
ALPHA = 1.5  # alpha = 3/2
TOL = 1e-3

# === Verificación numérica ===

# 1) Condición de colapso
assert ALPHA / 2 < 1, (
    f"Condición de colapso no se cumple: alpha/2 = {ALPHA/2}, "
    f"se requiere alpha/2 < 1."
)
print(f"[pre-flight 1/3] alpha/2 = {ALPHA/2:.4f} < 1 OK (colapso esperado, Q* = 0).")

# 2) Ganancias del comercio bajo información plena
# Analítica: int_0^2 (alpha - 1) q dq = (alpha - 1) * 2
ganancias_analiticas = (ALPHA - 1) * 2.0
ganancias_esperadas = 1.0  # con alpha = 1.5
q_grid = np.linspace(0, 2, 10001)
integrand_FI = (ALPHA - 1) * q_grid
ganancias_numericas = float(np.trapezoid(integrand_FI, q_grid))
assert abs(ganancias_analiticas - ganancias_esperadas) < TOL, (
    f"Ganancias analíticas: {ganancias_analiticas}, esperadas: {ganancias_esperadas}."
)
assert abs(ganancias_numericas - ganancias_esperadas) < TOL, (
    f"Ganancias numéricas (trapz): {ganancias_numericas}, esperadas: {ganancias_esperadas}."
)
print(
    f"[pre-flight 2/3] ganancias del comercio (info plena): "
    f"analítica = {ganancias_analiticas:.4f}, numérica = {ganancias_numericas:.4f}, "
    f"esperado = {ganancias_esperadas:.4f} OK."
)

# 3) Cruce de p_s y p_d en el origen
def p_s(Q):
    return Q

def p_d(Q, alpha=ALPHA):
    return (alpha / 2.0) * Q

cruce_origen = abs(p_s(0.0) - p_d(0.0))
assert cruce_origen < TOL, (
    f"Las curvas no se cortan en el origen: |p_s(0) - p_d(0)| = {cruce_origen}."
)
print(
    f"[pre-flight 3/3] |p_s(0) - p_d(0)| = {cruce_origen:.4e} OK "
    f"(cruce en origen a tres decimales)."
)

# === Construcción de la figura ===
Q = np.linspace(0, 2.2, 401)

fig, ax = plt.subplots(figsize=(6.5, 4.5))

# Sombreado tenue de las ganancias del comercio bajo información plena
mask = Q <= 2.0
ax.fill_between(
    Q[mask], Q[mask], ALPHA * Q[mask],
    color="lightgray", alpha=0.45,
    label=r"Ganancias del comercio (info plena) $=\int_0^2(\alpha-1)q\,dq=1$",
)

# Oferta inversa
ax.plot(Q, p_s(Q), color="black", linewidth=1.4,
        label=r"Oferta inversa $p_s(Q) = Q$")

# Demanda con información plena
ax.plot(Q, ALPHA * Q, color="dimgray", linewidth=1.2, linestyle="--",
        label=r"Demanda con información plena $p_d^{FI}(Q) = \alpha\,Q$")

# Demanda con información asimétrica
ax.plot(Q, p_d(Q), color="black", linewidth=1.2, linestyle=":",
        label=r"Demanda con información asimétrica $p_d(Q) = (\alpha/2)\,Q$")

# Punto de equilibrio degradado en el origen
ax.plot([0], [0], marker="o", color="black", markersize=5, zorder=5)
ax.annotate(
    r"$Q^{*} = 0$ (colapso)", xy=(0, 0), xytext=(0.18, 0.18),
    fontsize=10, ha="left", va="bottom",
)

ax.set_xlabel(r"Cantidad transada $Q$")
ax.set_ylabel(r"Precio $p$")
ax.set_xlim(0, 2.2)
ax.set_ylim(0, 3.4)
ax.set_xticks(np.arange(0, 2.5, 0.5))
ax.set_yticks(np.arange(0, 4, 1))
ax.legend(loc="upper left", fontsize=8.5, handlelength=2.4)

plt.tight_layout()

# Output: PNG y PDF a 300 dpi
from config import OUT_DIR
out_dir = OUT_DIR
out_dir.mkdir(parents=True, exist_ok=True)
png_path = out_dir / "fig_3_1_lemons.png"
pdf_path = out_dir / "fig_3_1_lemons.pdf"
fig.savefig(png_path, dpi=300, bbox_inches="tight")
fig.savefig(pdf_path, bbox_inches="tight")
plt.close(fig)

print(f"[output] {png_path}")
print(f"[output] {pdf_path}")
print("Figura 3.1 generada con éxito.")
