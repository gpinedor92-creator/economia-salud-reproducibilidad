"""
cap09_ci_hi_utilizacion.py
Índices de concentración (CI) e inequidad horizontal (HI) sobre la
utilización de servicios de salud con modelado regresivo de necesidad,
ENAHO 2024. Insumo del §9.5.3.

Outcomes (O'Donnell et al. 2008, caps. 15-16):
- u1: consulta externa últimas 4 semanas (P414$01 == 1).
- u2: hospitalización últimos 12 meses (P414$13 == 1).
- u3: atención preventiva últimos 12 meses (composite: control niño,
      vacunas, planif. familiar, suplemento hierro, controles
      embarazo).

Modelo: lineal de probabilidad (WLS con factor de expansión persona).
HI = CI(u_observado) - CI(u_esperado_por_necesidad).
HI puntual (sin bootstrap; limitación documentada).

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
import statsmodels.api as sm

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from config import OUT_DIR  # noqa: E402
from cap09_caja_catastrofico import (  # noqa: E402
    integrate_year, DOMINIOS_INEI, SUBSISTEMA_ORDEN, find_sav,
)
from cap09_ajl_kakwani import weighted_CI  # noqa: E402

YEAR = 2024

# ---- Variables ENAHO 2024 M400 ----

OUTCOME_VARS = {
    "u1_consulta_externa": "P414$01",   # 1=recibió, 2=no
    "u2_hospitalizacion":  "P414$13",   # 1=recibió, 2=no
}
PREVENTIVA_VARS = ["P414$15", "P413B1", "P413B2", "P413D1", "P413D2"]
NEED_VARS_RAW = {
    "edad":         "P208A",   # años cumplidos
    "sexo":         "P207",    # 1=H, 2=M
    "enf_cronica":  "P401",    # 1=sí, 2=no
    "acute_gripe":  "P4022",   # 0/1 enfermedad reciente
    "acute_cron":   "P4023",   # 0/1 recaída crónica reciente
    "acute_accid":  "P4024",   # 0/1 accidente reciente
}
SES_VARS_RAW = {"educ":  "P301A"}   # nivel educativo (1-12)
KEYS = ["CONGLOME", "VIVIENDA", "HOGAR"]


# ===========================================================
# CARGA E INTEGRACIÓN
# ===========================================================

def load_persona() -> pd.DataFrame:
    """Carga ENAHO 2024 a nivel persona: M400 + merge con hogar (gasto pc,
    dominio, subsistema). Devuelve DataFrame con todas las variables
    construidas y filtradas."""
    p400 = find_sav(YEAR, 400)
    if p400 is None:
        raise FileNotFoundError(f"M400 {YEAR} no encontrado.")

    cols_m400 = (
        KEYS + ["CODPERSO", "FACTOR07", "DOMINIO"]
        + list(OUTCOME_VARS.values()) + PREVENTIVA_VARS
        + list(NEED_VARS_RAW.values()) + list(SES_VARS_RAW.values())
    )
    df_m400, _meta = pyreadstat.read_sav(str(p400), usecols=cols_m400)
    df_m400.columns = [c.upper() for c in df_m400.columns]

    # Normalizar claves a string (consistente con integrate_year)
    for k in KEYS:
        df_m400[k] = df_m400[k].astype(str).str.strip()

    # Datos a nivel hogar: gasto_pc + subsistema + dominio
    hogar = integrate_year(YEAR)
    hogar_cols = KEYS + ["gasto_per_capita", "subsistema", "factor_hogar", "miembros"]
    hogar = hogar[hogar_cols].copy()

    # Merge person ← hogar
    df = df_m400.merge(hogar, on=KEYS, how="left", validate="many_to_one")
    return df


# ===========================================================
# CONSTRUCCIÓN DE OUTCOMES, NECESIDAD Y SES
# ===========================================================

def build_outcomes(df: pd.DataFrame) -> pd.DataFrame:
    # u1, u2: P414$NN == 1 (Sí recibió). NaN se preserva como NaN.
    df["u1_consulta_externa"] = (pd.to_numeric(df[OUTCOME_VARS["u1_consulta_externa"]],
                                                errors="coerce") == 1).astype(int)
    df["u2_hospitalizacion"]  = (pd.to_numeric(df[OUTCOME_VARS["u2_hospitalizacion"]],
                                                errors="coerce") == 1).astype(int)
    # u3 preventiva = OR de los 5 servicios preventivos
    prev_flags = pd.DataFrame(index=df.index)
    for c in PREVENTIVA_VARS:
        prev_flags[c] = (pd.to_numeric(df[c], errors="coerce") == 1).astype(int)
    df["u3_preventiva"] = prev_flags.max(axis=1).astype(int)
    return df


def build_need(df: pd.DataFrame) -> pd.DataFrame:
    edad = pd.to_numeric(df[NEED_VARS_RAW["edad"]], errors="coerce")
    bins = list(range(0, 80, 5)) + [200]   # 0-4, 5-9, ..., 70-74, 75+
    labels = [f"{b:02d}-{b+4:02d}" for b in range(0, 75, 5)] + ["75+"]
    df["grupo_edad"] = pd.cut(edad, bins=bins, labels=labels, right=False, include_lowest=True)

    df["sexo"] = pd.to_numeric(df[NEED_VARS_RAW["sexo"]], errors="coerce").astype("Int64")
    df["enf_cronica"] = (pd.to_numeric(df[NEED_VARS_RAW["enf_cronica"]],
                                        errors="coerce") == 1).astype(int)
    g  = pd.to_numeric(df[NEED_VARS_RAW["acute_gripe"]],  errors="coerce").fillna(0) == 1
    rc = pd.to_numeric(df[NEED_VARS_RAW["acute_cron"]],   errors="coerce").fillna(0) == 1
    ac = pd.to_numeric(df[NEED_VARS_RAW["acute_accid"]],  errors="coerce").fillna(0) == 1
    df["morbilidad_aguda"] = (g | rc | ac).astype(int)
    return df


def build_ses(df: pd.DataFrame) -> pd.DataFrame:
    """educ_cat (4), dominio_cat (8), subsistema_cat (5)."""
    educ_raw = pd.to_numeric(df[SES_VARS_RAW["educ"]], errors="coerce")
    df["educ_cat"] = pd.cut(
        educ_raw,
        bins=[0, 2, 4, 6, 12],
        labels=["sin", "primaria", "secundaria", "superior"],
        right=True, include_lowest=True,
    )
    dom = pd.to_numeric(df["DOMINIO"], errors="coerce").astype("Int64")
    df["dominio_cat"] = dom.astype("category")
    df["subsistema_cat"] = df["subsistema"].astype("category")
    return df


# ===========================================================
# REGRESIÓN
# ===========================================================

NEED_COLS = ["grupo_edad", "sexo", "enf_cronica", "morbilidad_aguda"]
SES_COLS  = ["educ_cat", "dominio_cat", "subsistema_cat"]


def make_design(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    parts = []
    for c in cols:
        s = df[c]
        if isinstance(s.dtype, pd.CategoricalDtype) or s.dtype == object:
            dummies = pd.get_dummies(s, prefix=c, drop_first=True, dummy_na=False).astype(float)
            parts.append(dummies)
        else:
            parts.append(s.astype(float).to_frame(name=c))
    return pd.concat(parts, axis=1)


def regress_and_predict(df: pd.DataFrame, outcome: str, weight: str) -> dict:
    X_need = make_design(df, NEED_COLS)
    X_ses  = make_design(df, SES_COLS)
    X = pd.concat([X_need, X_ses], axis=1)
    X = sm.add_constant(X, has_constant="add")
    y = df[outcome].astype(float)
    w = df[weight].astype(float)

    mask = y.notna() & w.notna() & (w > 0) & X.notna().all(axis=1)
    X_fit = X[mask]; y_fit = y[mask]; w_fit = w[mask]
    if mask.sum() < 1000:
        raise RuntimeError(f"n efectivo < 1000 para {outcome}: {mask.sum()}")

    model = sm.WLS(y_fit, X_fit, weights=w_fit).fit()

    # Predicción contrafactual: necesidad real + SES sustituidas por su
    # media ponderada poblacional.
    X_counter = X.copy()
    ses_dummies = [c for c in X.columns if any(c.startswith(p + "_") for p in SES_COLS)
                   or c in SES_COLS]
    w_all = df[weight].astype(float)
    for col in ses_dummies:
        valid = X_counter[col].notna() & w_all.notna() & (w_all > 0)
        if valid.sum() == 0:
            continue
        mean_w = float(np.average(X_counter.loc[valid, col].to_numpy(dtype=float),
                                   weights=w_all.loc[valid].to_numpy(dtype=float)))
        X_counter[col] = mean_w

    yhat = model.predict(X_counter)

    return {
        "model":   model,
        "mask":    mask,
        "u_obs":   y.to_numpy(dtype=float),
        "u_hat":   yhat.to_numpy(dtype=float),
        "X_cols":  list(X.columns),
        "ses_dummies": ses_dummies,
    }


# ===========================================================
# PIPELINE
# ===========================================================

def main() -> int:
    print(f"Cargando ENAHO {YEAR} a nivel persona ...")
    df = load_persona()
    print(f"        N filas M400: {len(df):,}")
    df = build_outcomes(df)
    df = build_need(df)
    df = build_ses(df)

    weight_col = "FACTOR07"
    keep = (df[weight_col] > 0) & df["gasto_per_capita"].notna()
    df = df[keep].reset_index(drop=True)
    print(f"        N filas con peso > 0 y gasto_pc no nulo: {len(df):,}")

    # Quintil de gasto pc poblacional (peso = FACTOR07 a nivel persona)
    sub = df[["gasto_per_capita", weight_col]].sort_values(
        "gasto_per_capita", kind="mergesort").reset_index()
    cum = np.cumsum(sub[weight_col].to_numpy(dtype=float))
    breaks = cum[-1] * np.array([0.2, 0.4, 0.6, 0.8])
    sub["quintil"] = (np.searchsorted(breaks, cum, side="left") + 1).clip(1, 5)
    df["quintil"] = sub.set_index("index")["quintil"]

    outcomes = [
        ("u1_consulta_externa", "Consulta externa últimas 4 semanas"),
        ("u2_hospitalizacion",  "Hospitalización últimos 12 meses"),
        ("u3_preventiva",       "Atención preventiva (composite)"),
    ]

    results: dict[str, dict] = {}
    quintil_rows: list[dict] = []

    for outcome_key, label in outcomes:
        print(f"\nRegresión y CI/HI: {outcome_key}")
        try:
            res = regress_and_predict(df, outcome_key, weight_col)
        except Exception as e:
            print(f"  FALLA: {e}")
            results[outcome_key] = {"error": str(e)}
            continue

        mask = res["mask"]
        gasto_pc = df.loc[mask, "gasto_per_capita"].to_numpy(dtype=float)
        w_m = df.loc[mask, weight_col].to_numpy(dtype=float)
        u_obs_m = res["u_obs"][mask.values]
        u_hat_m = res["u_hat"][mask.values]

        CI_obs = weighted_CI(u_obs_m, gasto_pc, w_m)
        CI_hat = weighted_CI(u_hat_m, gasto_pc, w_m)
        HI = CI_obs - CI_hat

        tasa_obs = float(np.average(u_obs_m, weights=w_m))
        tasa_hat = float(np.average(u_hat_m, weights=w_m))
        r2 = float(res["model"].rsquared)
        n_obs = int(mask.sum())

        results[outcome_key] = {
            "label":                     label,
            "CI_observado":              CI_obs,
            "CI_esperado_por_necesidad": CI_hat,
            "HI":                        HI,
            "tasa_promedio_observada":   tasa_obs,
            "tasa_promedio_esperada":    tasa_hat,
            "n_muestra":                 n_obs,
            "r2_modelo":                 r2,
        }
        print(f"  n muestra={n_obs:,}  tasa_obs={tasa_obs:.4f}  tasa_hat={tasa_hat:.4f}")
        print(f"  CI_obs={CI_obs:+.4f}  CI_hat={CI_hat:+.4f}  HI={HI:+.4f}  R^2={r2:.3f}")

        # Tabla uso por quintil
        for q in range(1, 6):
            qmask = mask & (df["quintil"] == q)
            if qmask.sum() == 0:
                continue
            w_q = df.loc[qmask, weight_col].to_numpy(dtype=float)
            u_obs_q = df.loc[qmask, outcome_key].to_numpy(dtype=float)
            u_hat_q = res["u_hat"][qmask.values]
            quintil_rows.append({
                "outcome":         outcome_key,
                "quintil":         q,
                "tasa_observada":  float(np.average(u_obs_q, weights=w_q)),
                "tasa_esperada":   float(np.average(u_hat_q, weights=w_q)),
                "n_muestra":       int(qmask.sum()),
            })

    # ---- Outputs ----
    out_json = {
        "anio": YEAR,
        "metodologia": {
            "modelo":            "lineal de probabilidad (WLS, FACTOR07 persona)",
            "necesidad":         NEED_COLS,
            "socioeconomicas":   SES_COLS,
            "outcomes": {
                "u1": "P414$01 == 1 (Consulta externa últimas 4 semanas)",
                "u2": "P414$13 == 1 (Hospitalización últimos 12 meses)",
                "u3": "OR(P414$15, P413B1, P413B2, P413D1, P413D2) == 1 "
                      "(Preventiva composite: control embarazo, control niño, "
                      "vacunas, planificación familiar, suplemento hierro)",
            },
            "necesidad_definicion": {
                "edad":             "P208A (años cumplidos), binnado a quinquenios 0-4,...,70-74, 75+",
                "sexo":             "P207 (1=H, 2=M)",
                "enf_cronica":      "P401 == 1 (autoreporte)",
                "morbilidad_aguda": "OR(P4022, P4023, P4024) == 1 (enfermedad, recaída crónica o accidente últimas 4 semanas)",
            },
            "ses_definicion": {
                "educ_cat":        "P301A en {sin, primaria, secundaria, superior}",
                "dominio_cat":     "DOMINIO 1-8 INEI",
                "subsistema_cat":  "Mapping (SIS/EsSalud/FFAA-PNP/Privado/Ninguno con jerarquía Caja 7.1)",
            },
            "ranking":   "gasto per cápita del hogar",
            "bootstrap": "omitido (HI puntual; limitación documentada)",
            "limitaciones_variables": (
                "Lengua materna y días de actividad restringida no disponibles "
                "en ENAHO M400 2024 (residen en M200/M300 que no están descargados). "
                "Sustituidos respectivamente por educación + dominio (proxies "
                "socioeconómicos) y por morbilidad_aguda compuesta P4022/P4023/P4024 "
                "(proxy de intensidad de necesidad reciente)."
            ),
        },
        "resultados": results,
    }
    (OUT_DIR / "ci_hi_utilizacion_2024.json").write_text(
        json.dumps(out_json, indent=2, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame(quintil_rows).to_csv(
        OUT_DIR / "uso_por_quintil_2024.csv", index=False)

    print("\n=== Resumen CI/HI 2024 ===")
    for k, v in results.items():
        if "error" in v:
            print(f"  {k:25s}: ERROR {v['error']}")
            continue
        print(f"  {k:25s}: tasa_obs={v['tasa_promedio_observada']:.4f}  "
              f"CI_obs={v['CI_observado']:+.4f}  CI_hat={v['CI_esperado_por_necesidad']:+.4f}  "
              f"HI={v['HI']:+.4f}  R^2={v['r2_modelo']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
