"""
cap09_ajl_kakwani.py
Descomposición Aronson–Johnson–Lambert del efecto redistributivo del
aporte público implícito al financiamiento sanitario, e índices de
Kakwani por fuente, para Perú con corte transversal ENAHO 2023.

Resuelve 3 datos del Cap. 9:
- §9.4.4 dato 1: aporte público implícito per cápita por subsistema
  y por quintil de gasto, ENAHO 2023.
- §9.4.4 dato 2: descomposición AJL (V, H, R) del efecto redistributivo.
- Caja 9.1 dato 6: Kakwani por fuente (impuestos generales SIS,
  contribuciones EsSalud, OOP).

Decisiones:
- Año del corte transversal ENAHO: 2023.
- Cifras agregadas de financiamiento: Cuentas Nacionales de Salud
  Perú 2002-2019 bajo SHA 2011 (MINSA, 2021), año 2019 (último año
  con publicación oficial). Brecha temporal 2019->2023 documentada
  como limitación principal.
- Aporte público implícito per cápita por subsistema DERIVADO en este
  script desde la Caja 8.1 y la población por subsistema medida con
  ENAHO 2023, no extraído directamente como cifra publicada (la
  Caja 8.1 solo reporta shares agregados, no per cápita).
- Kakwani impuestos SIS: K ≈ 0 (supuesto de proporcionalidad).
- Kakwani EsSalud: aporte 9 % sobre gasto per cápita (proxy de
  remuneración) entre afiliados a EsSalud.
- Kakwani OOP: CI(OOP) - G(gasto pc) directo sobre ENAHO 2023.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from config import OUT_DIR

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)

# Import del módulo del cálculo catastrófico (mismo directorio).
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from cap09_caja_catastrofico import (  # noqa: E402
    integrate_year,
    w_mean,
    SUBSISTEMA_ORDEN,
)

YEAR = 2023  # Año del corte transversal ENAHO.
ANIO_REFERENCIA_CIFRAS = 2019  # Año de las cifras agregadas Caja 8.1.

# ============================================================
# CIFRAS AGREGADAS DE FINANCIAMIENTO — Caja 8.1
# ============================================================
# Fuente: MINSA (2021). Cuentas de Salud, Perú 2002-2019 (SHA 2011).
# Cifras al cierre del año 2019.

GASTO_CORRIENTE_SALUD_2019_S = 39_850_000_000  # S/ 39,850 millones
SHARES_CAJA_8_1 = {
    "Gobierno general": 0.348,   # incluye MINSA + SIS + gobiernos regionales
    "EsSalud":          0.227,
    "EPS":              0.057,
    "Voluntarios":      0.084,
    "OOP_hogares":      0.283,
}

# Asignación operativa para el AJL (subsidio público implícito):
#   - "Gobierno general" se atribuye al subsistema SIS (operador del
#     fondo público no contributivo). MINSA + gobiernos regionales
#     financian la red prestadora que sirve a los afiliados SIS.
#   - "EsSalud" se atribuye al subsistema EsSalud.
#   - FFAA-PNP: la Caja 8.1 NO desagrega FFAA-PNP. Asumimos cero
#     subsidio público adicional aquí (limitación documentada).
#     Su sanidad opera con presupuesto institucional separado no
#     incluido en las CNS publicadas; se trata por separado en §8.4.3.
#   - "Privado" y "Ninguno": cero subsidio público.

TRANSFER_AGREGADO_S = {
    "SIS":      GASTO_CORRIENTE_SALUD_2019_S * SHARES_CAJA_8_1["Gobierno general"],
    "EsSalud":  GASTO_CORRIENTE_SALUD_2019_S * SHARES_CAJA_8_1["EsSalud"],
    "FFAA-PNP": 0.0,
    "Privado":  0.0,
    "Ninguno":  0.0,
}

# ============================================================
# UTILIDADES (no dependientes de cap09_caja_catastrofico)
# ============================================================

def weighted_gini(values: np.ndarray, weights: np.ndarray) -> float:
    """Gini ponderado de `values`. Robusto a valores no finitos."""
    mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    v = values[mask].astype(float)
    w = weights[mask].astype(float)
    if v.size == 0:
        return float("nan")
    order = np.argsort(v)
    v = v[order]; w = w[order]
    cum_w = np.cumsum(w); total_w = cum_w[-1]
    R = (cum_w - 0.5 * w) / total_w
    mean_v = np.average(v, weights=w)
    if mean_v == 0:
        return float("nan")
    cov = np.average((v - mean_v) * (R - np.average(R, weights=w)), weights=w)
    return float(2 * cov / mean_v)


def weighted_CI(target: np.ndarray, ranking: np.ndarray,
                weights: np.ndarray) -> float:
    """Índice de concentración de `target` ordenado por `ranking`, ponderado."""
    mask = (np.isfinite(target) & np.isfinite(ranking)
            & np.isfinite(weights) & (weights > 0))
    t = target[mask].astype(float); r = ranking[mask].astype(float)
    w = weights[mask].astype(float)
    if t.size == 0:
        return float("nan")
    order = np.argsort(r)
    t = t[order]; w = w[order]
    cum_w = np.cumsum(w); total_w = cum_w[-1]
    R = (cum_w - 0.5 * w) / total_w
    mean_t = np.average(t, weights=w)
    if mean_t == 0:
        return float("nan")
    cov = np.average((t - mean_t) * (R - np.average(R, weights=w)), weights=w)
    return float(2 * cov / mean_t)


def assign_quintile_pop(df: pd.DataFrame, var: str, weight: str) -> pd.Series:
    """Asigna quintil 1..5 ponderado por peso poblacional."""
    sub = df[[var, weight]].copy()
    sub = sub.sort_values(var, kind="mergesort").reset_index()
    w = sub[weight].to_numpy(dtype=float)
    cum = np.cumsum(w); total = cum[-1]
    breaks = total * np.array([0.2, 0.4, 0.6, 0.8])
    q = np.searchsorted(breaks, cum, side="left") + 1
    sub["quintil"] = q.clip(1, 5)
    return sub.set_index("index")["quintil"]


# ============================================================
# AJL: descomposición para una TRANSFERENCIA (subsidio público)
# ============================================================

def decompose_ajl_transfer(income_pre: np.ndarray,
                           transfer: np.ndarray,
                           weights: np.ndarray) -> dict:
    """
    Descomposición Aronson–Johnson–Lambert del efecto redistributivo
    de una TRANSFERENCIA (no impuesto): income_post = income_pre + transfer.

    Convención de signo:
    - K_transfer = CI_transfer - G_pre.
      Si la transferencia es pro-pobre (concentrada en quintiles
      inferiores), CI_transfer < G_pre ⇒ K_transfer < 0.
    - V = -g / (1 + g) × K_transfer.
      Con K_transfer < 0, V > 0 (componente vertical pro-equidad).
    - R = G_post - C_post_by_pre ≥ 0 (reranking).
    - H = V - R - RE (identidad construida; H ≥ 0 en casos típicos).
    - RE = G_pre - G_post (positivo si la transferencia es equalizante).

    Referencia: Lambert (2001), Ch. 9; Aronson, Johnson y Lambert (1994).
    """
    mask = (np.isfinite(income_pre) & np.isfinite(transfer)
            & np.isfinite(weights) & (weights > 0))
    Xpre = income_pre[mask].astype(float)
    T    = transfer[mask].astype(float)
    w    = weights[mask].astype(float)
    Xpost = Xpre + T

    G_pre  = weighted_gini(Xpre,  w)
    G_post = weighted_gini(Xpost, w)
    RE     = G_pre - G_post

    CI_T   = weighted_CI(T, Xpre, w)
    K_T    = CI_T - G_pre

    mean_X = float(np.average(Xpre, weights=w))
    mean_T = float(np.average(T,    weights=w))
    g      = mean_T / mean_X if mean_X != 0 else float("nan")

    V = -(g / (1.0 + g)) * K_T

    C_post_by_pre = weighted_CI(Xpost, Xpre, w)
    R = G_post - C_post_by_pre

    H = V - R - RE

    return {
        "RE":            RE,
        "V":             V,
        "H":             H,
        "R":             R,
        "K_transfer":    K_T,
        "CI_transfer":   CI_T,
        "g":             g,
        "G_pre":         G_pre,
        "G_post":        G_post,
        "C_post_by_pre": C_post_by_pre,
        "mean_income":   mean_X,
        "mean_transfer": mean_T,
        "residual_identidad": float(abs(RE - (V - H - R))),
    }


# ============================================================
# PIPELINE
# ============================================================

def main() -> int:
    print(f"Cargando ENAHO {YEAR} ...")
    df = integrate_year(YEAR)
    if "subsistema" not in df.columns:
        raise RuntimeError(f"ENAHO {YEAR}: subsistema no asignado.")

    # Quintil de gasto pc ponderado por peso poblacional (factor*miembros).
    df["quintil"] = assign_quintile_pop(df, "gasto_per_capita", "peso")

    # ---- 1. Población expandida por subsistema (ENAHO 2023) ----
    poblacion_por_sub = (
        df.groupby("subsistema")["peso"].sum().to_dict()
    )
    n_total_pop = sum(poblacion_por_sub.values())
    print(f"Población expandida ENAHO {YEAR}: {n_total_pop:,.0f}")
    for s in SUBSISTEMA_ORDEN:
        n = poblacion_por_sub.get(s, 0.0)
        print(f"  {s:10s}: {n:>10,.0f}  ({100*n/n_total_pop:.2f}%)")

    # ---- 2. Aporte público implícito per cápita por subsistema ----
    APORTE_PUBLICO_PC = {}
    for s in SUBSISTEMA_ORDEN:
        total_s = TRANSFER_AGREGADO_S.get(s, 0.0)
        pob_s = poblacion_por_sub.get(s, 0.0)
        APORTE_PUBLICO_PC[s] = (total_s / pob_s) if pob_s > 0 else 0.0

    print("\nAporte público implícito per cápita (S/ por persona al año):")
    for s in SUBSISTEMA_ORDEN:
        print(f"  {s:10s}: S/ {APORTE_PUBLICO_PC[s]:>10,.2f}")

    df["aporte_publico_pc"] = df["subsistema"].map(APORTE_PUBLICO_PC).astype(float)

    # ---- 3. Aporte público promedio por quintil ----
    por_quintil_rows: list[dict] = []
    for q in range(1, 6):
        dq = df[df["quintil"] == q]
        if dq.empty:
            continue
        total_peso_q = float(dq["peso"].sum())
        row = {
            "quintil": q,
            "aporte_pc_promedio_S":   w_mean(dq["aporte_publico_pc"], dq["peso"]),
            "gasto_pc_promedio_S":    w_mean(dq["gasto_per_capita"],   dq["peso"]),
            "oop_pc_promedio_S":      w_mean(
                dq["gasto_oop_salud"] / dq["miembros"], dq["peso"]),
            "n_pers_expandido":       int(total_peso_q),
        }
        for s in SUBSISTEMA_ORDEN:
            mask = dq["subsistema"] == s
            peso_s_q = float(dq.loc[mask, "peso"].sum())
            row[f"share_{s}"] = peso_s_q / total_peso_q if total_peso_q > 0 else 0.0
        por_quintil_rows.append(row)

    # ---- 4. Descomposición AJL ----
    ajl = decompose_ajl_transfer(
        income_pre=df["gasto_per_capita"].to_numpy(dtype=float),
        transfer=df["aporte_publico_pc"].to_numpy(dtype=float),
        weights=df["peso"].to_numpy(dtype=float),
    )
    print(f"\nAJL: G_pre={ajl['G_pre']:.4f}  G_post={ajl['G_post']:.4f}  "
          f"RE={ajl['RE']:.4f}  V={ajl['V']:.4f}  H={ajl['H']:.4f}  R={ajl['R']:.4f}")
    print(f"        K_T={ajl['K_transfer']:.4f}  g={ajl['g']:.4f}  "
          f"residual identidad={ajl['residual_identidad']:.6f}")

    # ---- 5. Kakwani por fuente ----
    G_pc = weighted_gini(df["gasto_per_capita"].to_numpy(dtype=float),
                         df["peso"].to_numpy(dtype=float))

    # 5a. Impuestos generales SIS: K = 0 (supuesto de proporcionalidad)
    K_imp_sis = 0.0

    # 5b. EsSalud: aporte 9 % de remuneración (proxy = gasto_per_capita)
    #     entre afiliados a EsSalud.
    df["aporte_essalud_pc"] = 0.0
    mask_es = df["subsistema"] == "EsSalud"
    df.loc[mask_es, "aporte_essalud_pc"] = 0.09 * df.loc[mask_es, "gasto_per_capita"]
    CI_essalud = weighted_CI(
        df["aporte_essalud_pc"].to_numpy(dtype=float),
        df["gasto_per_capita"].to_numpy(dtype=float),
        df["peso"].to_numpy(dtype=float),
    )
    K_essalud = CI_essalud - G_pc

    # 5c. OOP: CI(OOP_per_cápita) - G(gasto_per_cápita)
    oop_pc = (df["gasto_oop_salud"] / df["miembros"]).to_numpy(dtype=float)
    CI_oop = weighted_CI(
        oop_pc,
        df["gasto_per_capita"].to_numpy(dtype=float),
        df["peso"].to_numpy(dtype=float),
    )
    K_oop = CI_oop - G_pc

    kakwani = {
        "anio_enaho":                      YEAR,
        "anio_referencia_aportes":         ANIO_REFERENCIA_CIFRAS,
        "G_gasto_per_capita":              G_pc,
        "K_impuestos_generales_SIS":       K_imp_sis,
        "K_EsSalud_contribuciones":        K_essalud,
        "K_OOP":                           K_oop,
        "CI_EsSalud_contribuciones":       CI_essalud,
        "CI_OOP":                          CI_oop,
        "supuestos": {
            "impuestos_SIS": (
                "Aproximación de proporcionalidad: K ~= 0. Limitación: la "
                "incidencia tributaria real del IGV (regresiva) y del IR "
                "(progresivo) no se modela aquí; sale del alcance del Cap. 9. "
                "Para análisis específicos consultar literatura sobre "
                "incidencia tributaria peruana."
            ),
            "EsSalud": (
                "Aporte 9 % sobre proxy de remuneración (gasto per cápita) "
                "entre afiliados a EsSalud. Ignora informalidad parcial y "
                "evasión; aproximación pedagógica."
            ),
            "OOP": (
                "Cálculo directo sobre microdatos ENAHO 2023 (Sumaria GRU51HD)."
            ),
        },
    }
    print(f"\nKakwani por fuente:")
    print(f"  K(impuestos SIS, supuesto) = {K_imp_sis:+.4f}")
    print(f"  K(EsSalud 9% proxy)        = {K_essalud:+.4f}  (CI={CI_essalud:+.4f}, G={G_pc:+.4f})")
    print(f"  K(OOP directo)             = {K_oop:+.4f}  (CI={CI_oop:+.4f})")

    # ---- 6. Outputs CSV/JSON ----
    pd.DataFrame(por_quintil_rows).to_csv(
        OUT_DIR / "aporte_publico_por_quintil_2023.csv", index=False)

    ajl_full = {
        "anio_enaho":                YEAR,
        "anio_referencia_aportes":   ANIO_REFERENCIA_CIFRAS,
        "descomposicion":            ajl,
        "aporte_per_capita_por_subsistema_S": APORTE_PUBLICO_PC,
        "poblacion_por_subsistema":  {s: int(poblacion_por_sub.get(s, 0))
                                      for s in SUBSISTEMA_ORDEN},
        "transfer_agregado_S":       TRANSFER_AGREGADO_S,
        "shares_caja_8_1":           SHARES_CAJA_8_1,
        "gasto_corriente_salud_2019_S": GASTO_CORRIENTE_SALUD_2019_S,
    }
    with open(OUT_DIR / "ajl_descomposicion_2023.json", "w",
              encoding="utf-8") as f:
        json.dump(ajl_full, f, indent=2, ensure_ascii=False)
    with open(OUT_DIR / "kakwani_por_fuente_2023.json", "w",
              encoding="utf-8") as f:
        json.dump(kakwani, f, indent=2, ensure_ascii=False)

    return 0


if __name__ == "__main__":
    sys.exit(main())
