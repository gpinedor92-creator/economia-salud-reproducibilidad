"""
cap03_fig_3_2_pigouv.py — Figura 3.2 del Cap. 3 (Fallas de mercado en salud).

Externalidad positiva en el consumo: equilibrio privado, equilibrio social y
subsidio pigouviano. Modelo lineal:
    VMP(Q) = a - b Q   (valor marginal privado / demanda privada)
    CMg(Q) = c + d Q   (costo marginal / oferta)
    BMS(Q) = VMP(Q) + e   (beneficio marginal social, e > 0 constante)

Calibración: a = 10, b = 1, c = 2, d = 1, e = 2.

Equilibrios resultantes:
    Q^p   = (a - c) / (b + d)         = 4
    Q^*   = (a - c + e) / (b + d)     = 5
    tau   = e                          = 2
    DeltaW = (1/2) * e * (Q^* - Q^p)  = 1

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

# Parámetros del modelo (calibración)
A, B, C, D, E = 10.0, 1.0, 2.0, 1.0, 2.0
TOL = 1e-3

def VMP(Q): return A - B * Q
def CMg(Q): return C + D * Q
def BMS(Q): return VMP(Q) + E

# Equilibrios
Q_p = (A - C) / (B + D)
Q_star = (A - C + E) / (B + D)
tau = E
DeltaW = 0.5 * E * (Q_star - Q_p)

# === Pre-flight numérico ===

val_VMP_p = VMP(Q_p)
val_CMg_p = CMg(Q_p)
assert abs(val_VMP_p - val_CMg_p) < TOL, (
    f"VMP(Q^p) = {val_VMP_p}, CMg(Q^p) = {val_CMg_p}, no coinciden."
)
assert abs(val_VMP_p - 6.0) < TOL, (
    f"VMP(Q^p) = {val_VMP_p}, esperado = 6."
)
print(f"[pre-flight 1/4] VMP(Q^p) = CMg(Q^p) = {val_VMP_p:.4f} = 6 OK.")

val_BMS_star = BMS(Q_star)
val_CMg_star = CMg(Q_star)
assert abs(val_BMS_star - val_CMg_star) < TOL, (
    f"BMS(Q*) = {val_BMS_star}, CMg(Q*) = {val_CMg_star}, no coinciden."
)
assert abs(val_BMS_star - 7.0) < TOL, (
    f"BMS(Q*) = {val_BMS_star}, esperado = 7."
)
print(f"[pre-flight 2/4] BMS(Q*) = CMg(Q*) = {val_BMS_star:.4f} = 7 OK.")

diff_star = CMg(Q_star) - VMP(Q_star)
assert abs(diff_star - E) < TOL, (
    f"CMg(Q*) - VMP(Q*) = {diff_star}, esperado e = {E}."
)
print(f"[pre-flight 3/4] CMg(Q*) - VMP(Q*) = {diff_star:.4f} = e = {E:.4f} OK.")

assert abs(DeltaW - 1.0) < TOL, (
    f"DeltaW = {DeltaW}, esperado = 1."
)
print(f"[pre-flight 4/4] DeltaW = (1/2) e (Q* - Q^p) = {DeltaW:.4f} = 1 OK.")

print(
    f"Equilibrios: Q^p = {Q_p:.4f}, Q* = {Q_star:.4f}, "
    f"tau = {tau:.4f}, DeltaW = {DeltaW:.4f}."
)

# === Construcción de la figura ===
Q = np.linspace(0, 8, 401)

fig, ax = plt.subplots(figsize=(6.5, 4.5))

# Sombreado de la pérdida de bienestar (triángulo entre Q^p y Q*)
Q_loss = np.linspace(Q_p, Q_star, 100)
ax.fill_between(
    Q_loss, BMS(Q_loss), CMg(Q_loss),
    color="lightgray", alpha=0.55,
    label=r"$\Delta W = \frac{1}{2}\,e\,(Q^* - Q^p) = 1$",
)

# Curvas
ax.plot(Q, VMP(Q), color="black", linewidth=1.4,
        label=r"$\mathrm{VMP}(Q) = a - b\,Q$")
ax.plot(Q, BMS(Q), color="dimgray", linewidth=1.4, linestyle="--",
        label=r"$\mathrm{BMS}(Q) = \mathrm{VMP}(Q) + e$")
ax.plot(Q, CMg(Q), color="black", linewidth=1.4, linestyle=":",
        label=r"$\mathrm{CMg}(Q) = c + d\,Q$")

# Líneas verticales tenues en los equilibrios
ax.axvline(Q_p, color="black", linewidth=0.5, alpha=0.5)
ax.axvline(Q_star, color="black", linewidth=0.5, alpha=0.5)

# Marcadores en los puntos de equilibrio
ax.plot(Q_p, val_VMP_p, marker="o", color="black", markersize=5, zorder=5)
ax.plot(Q_star, val_BMS_star, marker="o", color="black", markersize=5, zorder=5)

# Anotaciones
ax.annotate(r"$Q^{p} = 4$", xy=(Q_p, 0), xytext=(Q_p, -0.7),
            fontsize=10, ha="center", va="top")
ax.annotate(r"$Q^{*} = 5$", xy=(Q_star, 0), xytext=(Q_star, -0.7),
            fontsize=10, ha="center", va="top")
ax.annotate(r"$\tau = e = 2$", xy=(Q_star, val_BMS_star),
            xytext=(Q_star + 0.4, val_BMS_star + 0.6),
            fontsize=10, ha="left", va="bottom",
            arrowprops=dict(arrowstyle="-", color="gray", lw=0.6))

ax.set_xlabel(r"Cantidad $Q$")
ax.set_ylabel(r"Valor marginal / costo marginal")
ax.set_xlim(0, 8)
ax.set_ylim(-1.0, 12)
ax.set_xticks(np.arange(0, 9, 1))
ax.set_yticks(np.arange(0, 13, 2))
ax.legend(loc="upper right", fontsize=8.5, handlelength=2.4)

plt.tight_layout()

# Output: PNG y PDF a 300 dpi
from config import OUT_DIR
out_dir = OUT_DIR
out_dir.mkdir(parents=True, exist_ok=True)
png_path = out_dir / "fig_3_2_pigouv.png"
pdf_path = out_dir / "fig_3_2_pigouv.pdf"
fig.savefig(png_path, dpi=300, bbox_inches="tight")
fig.savefig(pdf_path, bbox_inches="tight")
plt.close(fig)

print(f"[output] {png_path}")
print(f"[output] {pdf_path}")
print("Figura 3.2 generada con éxito.")
