"""
cap13_caja_gasto_oop.py
-----------------------
Script reproducible de la Caja 13.1 del libro "Economía de la salud:
marco analítico y aplicaciones al sistema peruano y latinoamericano"
(Cap. 13, §13.4).

Estima un modelo de dos partes (probit + GLM gamma-log) sobre el gasto
de bolsillo en salud del hogar, con microdatos de la Encuesta Nacional
de Hogares 2023 del Instituto Nacional de Estadística e Informática
del Perú (ENAHO 2023, módulos 400 y Sumaria).

Compara la especificación principal con dos alternativas: MCO sobre
log(gasto+1) con corrección de Duan (smearing) y GLM gamma-log de una
parte sobre la subpoblación con gasto positivo. Reporta coeficientes,
efectos marginales, errores estándar robustos agrupados por conglomerado
(unidad primaria de muestreo de la ENAHO), y criterios AIC/BIC/RMSE para
la comparación.

Resuelve los cuatro [DATO PENDIENTE 13.A–D] de la Caja 13.1 del Cap. 13.

Fuente de datos: INEI, ENAHO 2023. Licencia de uso conforme a
condiciones del INEI para microdatos de uso público.

Decisión metodológica central (documentada en el anexo, Notas técnicas):
La variable dependiente `gasto_oop_anual_hogar` se toma de `GRU51HD`
del archivo Sumaria-2023 (gasto anual del hogar en el grupo 5 —Cuidado
y conservación de la salud— del esquema de gasto del INEI). Es la MISMA
medida de gasto OOP en salud usada por la Caja 9.1 (Cap. 9,
`cap09_caja_catastrofico.py`), lo que garantiza consistencia
inter-capítulo. `GRU51HD` ya incorpora la agregación de componentes
(consultas, medicamentos, hospitalización, exámenes, etc.) y la
anualización que el INEI aplica a partir del Módulo 400; se adopta en
lugar de re-derivarla a mano de las ~940 columnas del Módulo 400 para
evitar dos cifras nacionales de OOP discrepantes dentro del mismo libro.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path
from datetime import date

import numpy as np
import pandas as pd
import pyreadstat
import statsmodels.api as sm
import statsmodels.formula.api as smf

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)
warnings.simplefilter("ignore", RuntimeWarning)

# ===== CONSTANTES =====
SEED = 20260524
np.random.seed(SEED)
ANIO = 2023
from config import DATA_DIR, OUT_DIR
RAW_ROOT = DATA_DIR / "cap04" / "enaho-raw" / str(ANIO)
ANEXO_OUT = OUT_DIR / "anexo_resultados_caja_13_1.md"

MERGE_KEYS = ["CONGLOME", "VIVIENDA", "HOGAR"]

# Variable de agrupación de los errores estándar cluster-robustos.
# Se usa CONGLOME (conglomerado = unidad primaria de muestreo de la ENAHO,
# cientos de clústeres) en vez de DOMINIO (8 clústeres) por defensibilidad
# técnica de la inferencia con pocos clústeres (Cameron, Gelbach y Miller
# 2008). Solo cambian SE y p-valores; coeficientes puntuales, AIC, BIC y
# RMSE no cambian.
CLUSTER_VAR = "CONGLOME"

# Nº de conglomerados (clústeres) efectivo en la muestra de modelado;
# lo fija main() antes de exportar el anexo, para las notas de las tablas.
N_CLUSTERS = None

# Regresores del modelo. Base de categóricas: costa (región), urbano (área),
# SIS (aseguramiento del jefe). decil_gasto entra continuo (1..10).
REGRESORES = [
    "edad_jefe", "tam_hogar",
    "region_sierra", "region_selva",       # costa = base
    "area_rural",                          # urbano = base
    "adulto_mayor_hogar", "menor_5_hogar",
    "seg_essalud", "seg_otro", "seg_sin",  # SIS = base
    "cronica_hogar",
    "decil_gasto",                         # continuo 1..10
]

# Etiquetas legibles para las tablas del anexo.
ETIQUETAS = {
    "Intercept": "Constante",
    "edad_jefe": "Edad del jefe del hogar (años)",
    "tam_hogar": "Tamaño del hogar (miembros)",
    "region_sierra": "Región sierra (base: costa)",
    "region_selva": "Región selva (base: costa)",
    "area_rural": "Área rural (base: urbano)",
    "adulto_mayor_hogar": "Hogar con adulto mayor (≥60)",
    "menor_5_hogar": "Hogar con menor de 5 años",
    "seg_essalud": "Jefe afiliado a EsSalud (base: SIS)",
    "seg_otro": "Jefe con otro seguro (base: SIS)",
    "seg_sin": "Jefe sin seguro (base: SIS)",
    "cronica_hogar": "Hogar con enfermedad crónica",
    "decil_gasto": "Decil de gasto total del hogar (1..10)",
}

# Dominios INEI → región natural (Lima Metropolitana → costa por convención).
REGION_NATURAL = {
    1: "costa", 2: "costa", 3: "costa", 8: "costa",   # Costa N/C/S + Lima Metro
    4: "sierra", 5: "sierra", 6: "sierra",            # Sierra N/C/S
    7: "selva",                                       # Selva
}

# Afiliación (Módulo 400): valor == 1 ⇒ afiliado.
VAR_AFIL = {
    "EsSalud": "P4191",
    "Priv1": "P4192", "Priv2": "P4193", "FFAA": "P4194",
    "SIS": "P4195", "Univ": "P4196", "Priv3": "P4197", "Otro": "P4198",
}


# ===== UTILIDADES =====

def log(msg: str) -> None:
    print(f"[cap13] {msg}", flush=True)


def find_sav(module) -> Path:
    """Localiza el .sav de (ANIO, module). Para Sumaria prefiere el archivo
    legacy `Sumaria-AAAA.sav` (esquema de 5 grupos: GRU51HD = salud OOP),
    consistente con cap09_caja_catastrofico.py."""
    candidates: list[Path] = []
    for path in RAW_ROOT.rglob("*.sav"):
        nl = path.name.lower()
        if module == 400 and nl == f"enaho01a-{ANIO}-400.sav":
            candidates.append(path)
        elif module == "sumaria" and "sumaria" in nl and str(ANIO) in nl:
            candidates.append(path)
    if module == "sumaria":
        legacy = [p for p in candidates
                  if "-12g" not in p.name.lower() and "-12." not in p.name.lower()]
        if legacy:
            return legacy[0]
    if not candidates:
        raise FileNotFoundError(f"No .sav para module={module} en {RAW_ROOT}")
    return candidates[0]


def _bic_llf(res, nobs: int) -> float:
    """BIC basado en log-verosimilitud, uniforme entre modelos:
    BIC = -2·llf + k·ln(n), con k = nº de parámetros estimados. Se usa para
    evitar el BIC basado en devianza que statsmodels reporta por defecto en
    GLM (que puede ser negativo y no es comparable con el de OLS/Probit)."""
    return float(-2.0 * res.llf + len(res.params) * np.log(nobs))


def w_mean(x: pd.Series, w: pd.Series) -> float:
    mask = w.notna() & x.notna() & np.isfinite(x)
    if mask.sum() == 0 or w[mask].sum() == 0:
        return float("nan")
    return float(np.average(x[mask], weights=w[mask]))


# ===== CARGA =====

def cargar_sumaria() -> pd.DataFrame:
    path = find_sav("sumaria")
    log(f"Sumaria: {path}")
    cols = MERGE_KEYS + ["GRU51HD", "GASHOG2D", "FACTOR07", "DOMINIO",
                         "ESTRATO", "MIEPERHO"]
    df, _ = pyreadstat.read_sav(str(path), usecols=cols)
    df.columns = [c.upper() for c in df.columns]
    return df


def cargar_modulo400() -> pd.DataFrame:
    path = find_sav(400)
    log(f"Módulo 400: {path}")
    cols = MERGE_KEYS + ["CODPERSO", "P203", "P207", "P208A", "P401"] + \
        list(VAR_AFIL.values())
    df, _ = pyreadstat.read_sav(str(path), usecols=cols)
    df.columns = [c.upper() for c in df.columns]
    return df


# ===== CONSTRUCCIÓN DE VARIABLES =====

def construir_gasto_oop_hogar(df_sum: pd.DataFrame) -> pd.DataFrame:
    """Gasto OOP anual del hogar en S/. de 2023 a partir de GRU51HD (grupo 5
    de gasto del INEI = salud). Nulos → 0. Variable dependiente de la Caja
    13.1. (Ver decisión metodológica en el docstring del módulo.)"""
    df = df_sum[MERGE_KEYS].copy()
    g = pd.to_numeric(df_sum["GRU51HD"], errors="coerce").fillna(0.0)
    df["gasto_oop_anual_hogar"] = g.clip(lower=0)
    df["gasto_oop_positivo"] = (df["gasto_oop_anual_hogar"] > 0).astype(int)
    return df


def _aseguramiento_jefe(df_400: pd.DataFrame) -> pd.DataFrame:
    """Categoría de aseguramiento del jefe del hogar (P203==1).
    Jerarquía para afiliaciones múltiples (consistente con Caja 9.1):
    EsSalud > SIS > otro (FFAA/privado/universitario/escolar/otro) > sin_seguro.
    Resultado: {SIS, EsSalud, otro, sin_seguro}."""
    jefe = df_400[pd.to_numeric(df_400["P203"], errors="coerce") == 1].copy()
    flags = jefe[MERGE_KEYS].copy()
    for nombre, col in VAR_AFIL.items():
        flags[nombre] = (pd.to_numeric(jefe[col], errors="coerce") == 1).astype(int)
    flags["otro"] = flags[["Priv1", "Priv2", "FFAA", "Univ", "Priv3", "Otro"]].max(axis=1)

    def asignar(r):
        if r["EsSalud"] == 1:
            return "EsSalud"
        if r["SIS"] == 1:
            return "SIS"
        if r["otro"] == 1:
            return "otro"
        return "sin_seguro"

    flags["aseguramiento_jefe"] = flags.apply(asignar, axis=1)
    # Si hay >1 jefe por hogar (no debería), quedarse con el primero.
    flags = flags.drop_duplicates(subset=MERGE_KEYS, keep="first")
    return flags[MERGE_KEYS + ["aseguramiento_jefe"]]


def construir_explicativas(df_sum: pd.DataFrame, df_400: pd.DataFrame) -> pd.DataFrame:
    """Panel de variables explicativas a nivel hogar."""
    base = df_sum[MERGE_KEYS].copy()

    # --- desde Sumaria ---
    base["tam_hogar"] = pd.to_numeric(df_sum["MIEPERHO"], errors="coerce")
    base["gasto_total"] = pd.to_numeric(df_sum["GASHOG2D"], errors="coerce")
    base["factor07"] = pd.to_numeric(df_sum["FACTOR07"], errors="coerce")
    dom = pd.to_numeric(df_sum["DOMINIO"], errors="coerce")
    base["dominio"] = dom.astype("Int64")
    base["region_natural"] = dom.map(REGION_NATURAL)
    base["region_sierra"] = (base["region_natural"] == "sierra").astype(int)
    base["region_selva"] = (base["region_natural"] == "selva").astype(int)
    estrato = pd.to_numeric(df_sum["ESTRATO"], errors="coerce")
    # Convención INEI: estrato 1-5 urbano, 6-8 rural.
    base["area_rural"] = estrato.isin([6, 7, 8]).astype(int)

    # --- desde Módulo 400 (agregados persona → hogar) ---
    m = df_400.copy()
    m["edad"] = pd.to_numeric(m["P208A"], errors="coerce")
    m["es_jefe"] = (pd.to_numeric(m["P203"], errors="coerce") == 1)
    m["cronica_p"] = (pd.to_numeric(m["P401"], errors="coerce") == 1)

    edad_jefe = (m[m["es_jefe"]].groupby(MERGE_KEYS)["edad"].first()
                 .rename("edad_jefe").reset_index())
    agg = m.groupby(MERGE_KEYS).agg(
        adulto_mayor_hogar=("edad", lambda s: int((s >= 60).any())),
        menor_5_hogar=("edad", lambda s: int((s < 5).any())),
        cronica_hogar=("cronica_p", lambda s: int(s.any())),
    ).reset_index()

    aseg = _aseguramiento_jefe(df_400)

    out = (base.merge(edad_jefe, on=MERGE_KEYS, how="left")
                .merge(agg, on=MERGE_KEYS, how="left")
                .merge(aseg, on=MERGE_KEYS, how="left"))

    # Dummies de aseguramiento (base: SIS)
    out["aseguramiento_jefe"] = out["aseguramiento_jefe"].fillna("sin_seguro")
    out["seg_essalud"] = (out["aseguramiento_jefe"] == "EsSalud").astype(int)
    out["seg_otro"] = (out["aseguramiento_jefe"] == "otro").astype(int)
    out["seg_sin"] = (out["aseguramiento_jefe"] == "sin_seguro").astype(int)

    # Decil de gasto total del hogar (GASHOG2D), ponderado por FACTOR07.
    out["decil_gasto"] = _decil_ponderado(out["gasto_total"], out["factor07"], 10)
    return out


def _decil_ponderado(var: pd.Series, peso: pd.Series, n: int) -> pd.Series:
    """Asigna n-tiles 1..n ponderando por `peso` (factor de expansión del
    hogar). Devuelve serie alineada al índice original."""
    sub = pd.DataFrame({"v": pd.to_numeric(var, errors="coerce"),
                        "w": pd.to_numeric(peso, errors="coerce")})
    valid = sub.dropna()
    orden = valid.sort_values("v", kind="mergesort")
    w = orden["w"].to_numpy(dtype=float)
    cum = np.cumsum(w)
    total = cum[-1]
    breaks = total * (np.arange(1, n) / n)
    tile = np.searchsorted(breaks, cum, side="left") + 1   # 1..n
    res = pd.Series(np.nan, index=sub.index)
    res.loc[orden.index] = tile
    return res


# ===== DESCRIPTIVOS Y DATO 13.A =====

def descriptivos(df: pd.DataFrame) -> dict:
    """Tabla descriptiva ponderada (DATO 13.B) del desenlace y explicativas."""
    w = df["factor07"]
    n = len(df)
    cont = {}
    for v, lab in [("edad_jefe", "Edad del jefe del hogar (años)"),
                   ("tam_hogar", "Tamaño del hogar (miembros)"),
                   ("gasto_oop_anual_hogar", "Gasto OOP anual del hogar (S/.)")]:
        x = pd.to_numeric(df[v], errors="coerce")
        cont[lab] = {
            "n": int(x.notna().sum()),
            "media": w_mean(x, w),
            "de": float(np.sqrt(np.average((x - w_mean(x, w))**2,
                        weights=w.where(x.notna(), 0).fillna(0) + 0*x.fillna(0))))
                  if x.notna().any() else float("nan"),
            "p25": float(x.quantile(0.25)),
            "mediana": float(x.quantile(0.50)),
            "p75": float(x.quantile(0.75)),
        }
    cat = {}
    cat["Región natural — costa"] = w_mean((df["region_natural"] == "costa").astype(float), w)
    cat["Región natural — sierra"] = w_mean((df["region_natural"] == "sierra").astype(float), w)
    cat["Región natural — selva"] = w_mean((df["region_natural"] == "selva").astype(float), w)
    cat["Área rural"] = w_mean(df["area_rural"].astype(float), w)
    cat["Hogar con adulto mayor (≥60)"] = w_mean(df["adulto_mayor_hogar"].astype(float), w)
    cat["Hogar con menor de 5 años"] = w_mean(df["menor_5_hogar"].astype(float), w)
    cat["Aseguramiento del jefe — SIS"] = w_mean((df["aseguramiento_jefe"] == "SIS").astype(float), w)
    cat["Aseguramiento del jefe — EsSalud"] = w_mean((df["aseguramiento_jefe"] == "EsSalud").astype(float), w)
    cat["Aseguramiento del jefe — otro"] = w_mean((df["aseguramiento_jefe"] == "otro").astype(float), w)
    cat["Aseguramiento del jefe — sin seguro"] = w_mean((df["aseguramiento_jefe"] == "sin_seguro").astype(float), w)
    cat["Hogar con enfermedad crónica"] = w_mean(df["cronica_hogar"].astype(float), w)
    return {"n": n, "continuas": cont, "categoricas": cat}


def estimar_gasto_por_quintil(df: pd.DataFrame) -> list[dict]:
    """Media/mediana ponderada del gasto OOP y % con gasto>0, nacional y por
    quintil de gasto total del hogar (DATO 13.A)."""
    q = _decil_ponderado(df["gasto_total"], df["factor07"], 5)
    rows = []
    for k in range(1, 6):
        sub = df[q == k]
        rows.append({
            "quintil": f"Q{k}",
            "n": len(sub),
            "media": w_mean(sub["gasto_oop_anual_hogar"], sub["factor07"]),
            "mediana": float(sub["gasto_oop_anual_hogar"].median()),
            "pct_pos": 100 * w_mean(sub["gasto_oop_positivo"].astype(float), sub["factor07"]),
        })
    rows.append({
        "quintil": "Nacional",
        "n": len(df),
        "media": w_mean(df["gasto_oop_anual_hogar"], df["factor07"]),
        "mediana": float(df["gasto_oop_anual_hogar"].median()),
        "pct_pos": 100 * w_mean(df["gasto_oop_positivo"].astype(float), df["factor07"]),
    })
    return rows


# ===== ESTIMACIÓN =====

def _formula(dep: str) -> str:
    return dep + " ~ " + " + ".join(REGRESORES)


def estimar_twopart(df: pd.DataFrame) -> dict:
    """Modelo de dos partes con errores agrupados por conglomerado (UPM).
    Parte 1: probit sobre I(gasto>0). Parte 2: GLM Gamma-log sobre gasto>0."""
    cl = {"groups": df[CLUSTER_VAR]}
    p1 = smf.probit(_formula("gasto_oop_positivo"), data=df).fit(
        disp=False, cov_type="cluster", cov_kwds=cl)
    me1 = p1.get_margeff(at="overall")

    dpos = df[df["gasto_oop_anual_hogar"] > 0].copy()
    clp = {"groups": dpos[CLUSTER_VAR]}
    p2 = smf.glm(_formula("gasto_oop_anual_hogar"), data=dpos,
                 family=sm.families.Gamma(link=sm.families.links.Log())).fit(
        cov_type="cluster", cov_kwds=clp)

    # Esperanza no condicional E[y] = P(y>0) * E[y|y>0] sobre toda la muestra.
    prob_pos = p1.predict(df)
    ey_cond = p2.predict(df)               # exp(xb): media condicional gamma-log
    yhat = prob_pos * ey_cond
    y = df["gasto_oop_anual_hogar"].to_numpy(dtype=float)
    rmse = float(np.sqrt(np.mean((y - yhat.to_numpy(dtype=float))**2)))

    aic = float(p1.aic + p2.aic)
    bic = _bic_llf(p1, len(df)) + _bic_llf(p2, len(dpos))
    return {"probit": p1, "glm": p2, "me_probit": me1,
            "n_full": len(df), "n_pos": len(dpos),
            "aic": aic, "bic": bic, "rmse": rmse}


def estimar_mco_log_smearing(df: pd.DataFrame) -> dict:
    """MCO sobre log(gasto+1) con corrección de Duan (smearing)."""
    d = df.copy()
    d["log_oop"] = np.log(d["gasto_oop_anual_hogar"] + 1.0)
    cl = {"groups": d[CLUSTER_VAR]}
    m = smf.ols("log_oop ~ " + " + ".join(REGRESORES), data=d).fit(
        cov_type="cluster", cov_kwds=cl)
    resid = m.resid
    smear = float(np.mean(np.exp(resid)))     # factor de smearing de Duan
    xb = m.predict(d)
    yhat = np.exp(xb) * smear - 1.0
    y = d["gasto_oop_anual_hogar"].to_numpy(dtype=float)
    rmse = float(np.sqrt(np.mean((y - yhat.to_numpy(dtype=float))**2)))
    return {"ols": m, "smearing": smear, "n": len(d),
            "aic": float(m.aic), "bic": _bic_llf(m, len(d)), "rmse": rmse,
            "r2": float(m.rsquared)}


def estimar_glm_gamma_una_parte(df: pd.DataFrame) -> dict:
    """GLM Gamma-log de una parte sobre la subpoblación con gasto>0.
    La familia Gamma no admite el cero exacto; se opera sobre gasto>0 y se
    reporta así (decisión conservadora documentada en Notas técnicas)."""
    dpos = df[df["gasto_oop_anual_hogar"] > 0].copy()
    cl = {"groups": dpos[CLUSTER_VAR]}
    m = smf.glm(_formula("gasto_oop_anual_hogar"), data=dpos,
                family=sm.families.Gamma(link=sm.families.links.Log())).fit(
        cov_type="cluster", cov_kwds=cl)
    yhat = m.predict(dpos)
    y = dpos["gasto_oop_anual_hogar"].to_numpy(dtype=float)
    rmse = float(np.sqrt(np.mean((y - yhat.to_numpy(dtype=float))**2)))
    return {"glm": m, "n": len(dpos),
            "aic": float(m.aic), "bic": _bic_llf(m, len(dpos)), "rmse": rmse}


def comparar_especificaciones(tp: dict, mco: dict, g1: dict) -> list[dict]:
    return [
        {"esp": "Two-part (probit + GLM gamma-log)", "n": tp["n_full"],
         "aic": tp["aic"], "bic": tp["bic"], "rmse": tp["rmse"]},
        {"esp": "MCO log(gasto+1) con smearing", "n": mco["n"],
         "aic": mco["aic"], "bic": mco["bic"], "rmse": mco["rmse"]},
        {"esp": "GLM gamma-log una parte (gasto>0)", "n": g1["n"],
         "aic": g1["aic"], "bic": g1["bic"], "rmse": g1["rmse"]},
    ]


# ===== EXPORTACIÓN DEL ANEXO =====

def _fmt(x, dec=2):
    if x is None or (isinstance(x, float) and (np.isnan(x) or not np.isfinite(x))):
        return "—"
    return f"{x:,.{dec}f}"


def _tabla_coef_probit(res) -> list[str]:
    p = res["probit"]
    me = res["me_probit"]
    me_df = me.summary_frame()
    lines = ["| Regresor | Coef. | SE clúster | p-valor | Efecto marginal promedio |",
             "|---|---:|---:|---:|---:|"]
    for name in p.params.index:
        lab = ETIQUETAS.get(name, name)
        coef = p.params[name]; se = p.bse[name]; pv = p.pvalues[name]
        if name in me_df.index:
            ame = me_df.loc[name, "dy/dx"]
        else:
            ame = None
        lines.append(f"| {lab} | {_fmt(coef,4)} | {_fmt(se,4)} | {_fmt(pv,4)} | {_fmt(ame,4)} |")
    return lines


def _tabla_coef_glm(res) -> list[str]:
    g = res["glm"]
    lines = ["| Regresor | Coef. | SE clúster | p-valor | Efecto multiplicativo exp(β) |",
             "|---|---:|---:|---:|---:|"]
    for name in g.params.index:
        lab = ETIQUETAS.get(name, name)
        coef = g.params[name]; se = g.bse[name]; pv = g.pvalues[name]
        lines.append(f"| {lab} | {_fmt(coef,4)} | {_fmt(se,4)} | {_fmt(pv,4)} | {_fmt(np.exp(coef),4)} |")
    return lines


def exportar_anexo(desc: dict, quint: list[dict], tp: dict, mco: dict,
                   g1: dict, comp: list[dict], path_out: Path) -> None:
    L: list[str] = []
    L.append("# Anexo de resultados — Caja 13.1: gasto de bolsillo en salud, "
             "modelo de dos partes (ENAHO 2023)")
    L.append("Fuente: ENAHO 2023, Instituto Nacional de Estadística e "
             "Informática del Perú. Año de referencia: 2023.")
    L.append(f"N hogares en la muestra: {desc['n']:,}.")
    L.append("")
    L.append("Este anexo reúne las cuatro piezas de evidencia (DATO 13.A–D) "
             "de la Caja 13.1 del Cap. 13.")
    L.append("")

    # ---- DATO 13.A ----
    L.append("## DATO 13.A — Gasto OOP anual del hogar, nacional y por quintil")
    L.append("")
    L.append("| Quintil de gasto total | N hogares | Media S/. | Mediana S/. | % con gasto > 0 |")
    L.append("|---|---:|---:|---:|---:|")
    etq = {"Q1": "Q1 (más pobre)", "Q2": "Q2", "Q3": "Q3", "Q4": "Q4",
           "Q5": "Q5 (más rico)", "Nacional": "Nacional"}
    for r in quint:
        L.append(f"| {etq.get(r['quintil'], r['quintil'])} | {r['n']:,} | "
                 f"{_fmt(r['media'],1)} | {_fmt(r['mediana'],1)} | {_fmt(r['pct_pos'],1)} |")
    L.append("")
    L.append("*Nota: media y % ponderados por factor de expansión del hogar "
             "(FACTOR07). Quintiles de gasto total del hogar (GASHOG2D) "
             "ponderados por FACTOR07.*")
    L.append("")

    # ---- DATO 13.B ----
    L.append("## DATO 13.B — Distribución de variables explicativas")
    L.append("")
    L.append("| Variable | N | Media / % | DE / — |")
    L.append("|---|---:|---:|---:|")
    for lab, d in desc["continuas"].items():
        L.append(f"| {lab} | {d['n']:,} | {_fmt(d['media'],1)} | {_fmt(d['de'],1)} |")
    for lab, p in desc["categoricas"].items():
        L.append(f"| {lab} | {desc['n']:,} | {_fmt(100*p,1)}% | — |")
    L.append("")
    L.append("*Continuas: media ponderada (FACTOR07) y desviación estándar "
             "ponderada. Categóricas: porcentaje ponderado de hogares.*")
    L.append("")

    # ---- DATO 13.C ----
    L.append("## DATO 13.C — Coeficientes del modelo de dos partes")
    L.append("")
    L.append(f"### Parte 1: probit sobre P(gasto OOP > 0) — N = {tp['n_full']:,}")
    L.append("")
    L += _tabla_coef_probit(tp)
    L.append("")
    L.append(f"### Parte 2: GLM gamma-log sobre gasto OOP positivo — N = {tp['n_pos']:,}")
    L.append("")
    L += _tabla_coef_glm(tp)
    L.append("")
    L.append("*Errores estándar agrupados por conglomerado (unidad primaria "
             f"de muestreo de la ENAHO; {N_CLUSTERS:,} clústeres). El efecto "
             "marginal promedio del probit es el cambio en la probabilidad de "
             "gasto positivo; exp(β) en la parte 2 es el efecto multiplicativo "
             "sobre la magnitud condicional del gasto.*")
    L.append("")

    # ---- DATO 13.D ----
    L.append("## DATO 13.D — Comparación de especificaciones")
    L.append("")
    L.append("| Especificación | N efectivo | AIC | BIC | RMSE (escala S/.) |")
    L.append("|---|---:|---:|---:|---:|")
    for r in comp:
        L.append(f"| {r['esp']} | {r['n']:,} | {_fmt(r['aic'],1)} | "
                 f"{_fmt(r['bic'],1)} | {_fmt(r['rmse'],1)} |")
    L.append("")
    # Preferencia por RMSE (la métrica comparable en escala S/.).
    pref = min(comp, key=lambda r: r["rmse"])
    L.append(f"*Especificación preferida según el criterio comparable (RMSE "
             f"en escala de S/.): **{pref['esp']}** (RMSE = {_fmt(pref['rmse'],1)}). "
             "AIC/BIC NO son directamente comparables entre las tres "
             "especificaciones porque la variable de respuesta difiere "
             "(nivel en S/. para gamma; log(gasto+1) para MCO) y el two-part "
             "suma las verosimilitudes de dos submodelos; se reportan por "
             "completitud, pero la comparación sustantiva se hace con el "
             "RMSE en la escala original.*")
    L.append("")

    # ---- Notas técnicas ----
    L.append("## Notas técnicas")
    L.append("")
    L.append("- **Construcción del gasto OOP (variable dependiente).** Se "
             "usa `GRU51HD` del archivo `Sumaria-2023.sav` (gasto anual del "
             "hogar en el grupo 5 del esquema de gasto del INEI: cuidado y "
             "conservación de la salud), expresado en S/. de 2023. Es la "
             "misma medida de gasto OOP en salud que la Caja 9.1 del Cap. 9 "
             "(`cap09_caja_catastrofico.py`), lo que garantiza consistencia "
             "inter-capítulo. `GRU51HD` ya incorpora la agregación de "
             "componentes (consultas, medicamentos, hospitalización, "
             "exámenes, etc.) y la anualización que el INEI aplica a partir "
             "del Módulo 400; se adoptó en lugar de re-derivarla a mano de "
             "las ~940 columnas del Módulo 400 para no producir dos cifras "
             "nacionales de OOP discrepantes dentro del mismo libro.")
    L.append("- **Variable de gasto positivo.** `gasto_oop_positivo` = "
             "I(gasto_oop_anual_hogar > 0). Los nulos de `GRU51HD` se tratan "
             "como gasto cero.")
    L.append("- **Definición del decil/quintil de gasto.** Sobre el gasto "
             "total del hogar `GASHOG2D` (no per cápita), "
             "ponderado por `FACTOR07`. (Alternativa estándar de bienestar: "
             "gasto per cápita con peso poblacional FACTOR07×MIEPERHO; no "
             "adoptada aquí.)")
    L.append("- **Aseguramiento del jefe.** Tomado del Módulo 400 para la "
             "persona con `P203 == 1` (jefe). Jerarquía para afiliación "
             "múltiple: EsSalud > SIS > otro (FFAA/privado/universitario/"
             "escolar/otro) > sin seguro. Base de regresión: SIS.")
    L.append("- **Región natural.** Derivada de `DOMINIO`: costa = {1,2,3,8} "
             "(Costa Norte/Centro/Sur + Lima Metropolitana, por convención "
             "INEI); sierra = {4,5,6}; selva = {7}.")
    L.append("- **Área rural.** `ESTRATO ∈ {6,7,8}` (convención INEI: "
             "estratos 1–5 urbano, 6–8 rural).")
    L.append("- **Edad del jefe, adulto mayor, menor de 5, crónico.** "
             "Derivados del Módulo 400 (P208A edad, P203 parentesco, P401 "
             "enfermedad crónica). No se requirió el Módulo 200: el Módulo "
             "400 contiene el roster demográfico (P203, P207, P208A, P209) y "
             "las variables de aseguramiento (P4191–P4198) y crónico (P401).")
    L.append("- **Errores estándar.** Agrupados por conglomerado (`CONGLOME`, "
             f"unidad primaria de muestreo de la ENAHO; {N_CLUSTERS:,} "
             "clústeres). Se prefirió el conglomerado sobre el dominio de "
             "muestreo (8 dominios) por defensibilidad técnica de la "
             "inferencia: con pocos clústeres los SE cluster-robustos se "
             "sesgan a la baja (Cameron, Gelbach y Miller 2008); con cientos "
             "de conglomerados la aproximación asintótica del estimador "
             "cluster-robusto es fiable.")
    L.append("- **Estimación de las regresiones.** Sin ponderar (los factores "
             "de expansión se usan en descriptivos y quintiles, no en la "
             "estimación de coeficientes), con SE cluster-robustos por "
             "conglomerado.")
    L.append("- **Smearing de Duan.** Factor = media de exp(residuos) del "
             f"MCO sobre log(gasto+1) = {_fmt(mco['smearing'],4)}; usado para "
             "retransformar a la escala de S/.")
    L.append(f"- **Semilla aleatoria.** `np.random.seed({SEED})` (flujo "
             "determinístico; la semilla se fija por convención de "
             "reproducibilidad).")
    L.append("")
    L.append("*Generado por `codigo/python/cap13_caja_gasto_oop.py` "
             "(repositorio de reproducibilidad).*")

    path_out.parent.mkdir(parents=True, exist_ok=True)
    path_out.write_text("\n".join(L) + "\n", encoding="utf-8")


# ===== PIPELINE PRINCIPAL =====

def main() -> int:
    log("Inicio: Caja 13.1 — gasto OOP ENAHO 2023")

    df_sum = cargar_sumaria()
    df_400 = cargar_modulo400()
    for df in (df_sum, df_400):
        for k in MERGE_KEYS:
            df[k] = df[k].astype(str).str.strip()

    df_gasto = construir_gasto_oop_hogar(df_sum)
    df_exp = construir_explicativas(df_sum, df_400)
    df = df_exp.merge(df_gasto, on=MERGE_KEYS, how="inner")
    log(f"Panel hogar: {len(df):,} hogares")

    # Muestra de modelado: sin NA en regresores, desenlace, dominio ni
    # variable de cluster.
    needed = REGRESORES + ["gasto_oop_anual_hogar", "gasto_oop_positivo",
                           "dominio", "factor07", CLUSTER_VAR]
    df_model = df.dropna(subset=needed).copy()
    df_model["dominio"] = df_model["dominio"].astype(int)
    globals()["N_CLUSTERS"] = int(df_model[CLUSTER_VAR].nunique())
    log(f"Muestra de modelado (sin NA): {len(df_model):,} hogares "
        f"({len(df) - len(df_model)} descartados por NA)")
    log(f"Clústeres ({CLUSTER_VAR}): {N_CLUSTERS:,}")

    log("Descriptivos (DATO 13.B)...")
    desc = descriptivos(df_model)
    log("Gasto por quintil (DATO 13.A)...")
    quint = estimar_gasto_por_quintil(df_model)
    log("Two-part model (DATO 13.C)...")
    tp = estimar_twopart(df_model)
    log("MCO log + smearing (comparador 1)...")
    mco = estimar_mco_log_smearing(df_model)
    log("GLM gamma una parte (comparador 2)...")
    g1 = estimar_glm_gamma_una_parte(df_model)
    comp = comparar_especificaciones(tp, mco, g1)

    # Consola: sanity checks.
    nac = [r for r in quint if r["quintil"] == "Nacional"][0]
    log(f"OOP medio nacional (S/.): {nac['media']:.1f} | %>0: {nac['pct_pos']:.1f}%")
    log(f"  Q1..Q5 media: " + " ".join(
        f"{r['media']:.0f}" for r in quint if r["quintil"].startswith("Q")))
    log(f"  probit coef seg_sin: {tp['probit'].params.get('seg_sin', float('nan')):.4f} "
        f"| seg_essalud: {tp['probit'].params.get('seg_essalud', float('nan')):.4f}")
    log(f"  glm coef decil_gasto: {tp['glm'].params.get('decil_gasto', float('nan')):.4f} "
        f"| cronica: {tp['glm'].params.get('cronica_hogar', float('nan')):.4f}")
    log(f"  RMSE  twopart={tp['rmse']:.1f}  mco={mco['rmse']:.1f}  glm1={g1['rmse']:.1f}")

    log("Exportando anexo...")
    exportar_anexo(desc, quint, tp, mco, g1, comp, ANEXO_OUT)
    log("Fin: anexo exportado a " + str(ANEXO_OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
