"""
cap14_caja_sis_did.py
----------------------
Script reproducible de la Caja 14.1 del libro "Economía de la salud:
marco analítico y aplicaciones al sistema peruano y latinoamericano"
(Cap. 14 §14.2 y Caja 14.1).

Estima el efecto causal de la afiliación al Seguro Integral de Salud
(SIS) sobre el uso de servicios de salud, explotando la expansión
escalonada del SIS posterior a la Ley Marco de Aseguramiento Universal
en Salud (LMAUS, Ley 29344 de 2009) con un diseño de diferencias en
diferencias (DiD) de cohortes departamentales. Microdatos: Encuesta
Nacional de Hogares (ENAHO), Módulo 400 (Salud), años 2004-2018,
Instituto Nacional de Estadística e Informática del Perú (INEI).

Resuelve los cuatro datos (DATO 14.A-D) de la Caja 14.1 del Cap. 14:
  - 14.A: tasas de utilización por grupo (cohorte) y periodo.
  - 14.B: definición operativa de grupos y periodos (cohortes
          departamentales por cruce de umbral de cobertura SIS).
  - 14.C: estimador DiD-TWFE (coef, SE cluster, IC95%, test).
  - 14.D: robustez Callaway-Sant'Anna (manual), event study de
          tendencias paralelas y heterogeneidad por subgrupos.

DISEÑO DE IDENTIFICACIÓN.
El tratamiento no es la afiliación individual (endógena por selección,
como advierte el cuerpo del §14.2), sino la EXPOSICIÓN a un entorno
departamental de alta cobertura SIS. Se define para cada departamento
d el año de adopción g_d = primer año (entre 2010 y 2018) en que la
cobertura SIS ponderada del departamento cruza el umbral C_BAR. Los
departamentos que nunca cruzan son el grupo nunca-tratado
(contrafactual). SISexp_dt = 1{t >= g_d}. Es un diseño de forma
reducida (intención de tratar a nivel departamental) que evita la
selección individual y aprovecha la expansión escalonada post-LMAUS,
en línea con la lógica de la Caja 14.1. Su validez externa es local a
la expansión del SIS y al margen de hogares que responden a ella.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
import warnings
import glob
from pathlib import Path
from datetime import date

import numpy as np
import pandas as pd
import pyreadstat
import statsmodels.api as sm

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)
warnings.simplefilter("ignore", RuntimeWarning)

# La consola de Windows usa cp1252 por defecto y no codifica caracteres
# como Δ o tildes en el log; se fuerza UTF-8 en stdout/stderr.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# ===== CONSTANTES =====
SEED = 20260524
np.random.seed(SEED)

from config import DATA_DIR, OUT_DIR
RAW_ROOT = DATA_DIR / "cap04" / "enaho-raw"
ANEXO_OUT = OUT_DIR / "anexo_resultados_caja_14_1.md"

# Ventana temporal. Se excluye 2009 como año de transición de la LMAUS
# (Ley 29344, abril 2009), siguiendo la decisión declarada en la Caja
# 14.1.
ANIO_TRANSICION = 2009
ANIOS = [y for y in range(2004, 2019) if y != ANIO_TRANSICION]

# Umbral de cobertura SIS para definir adopción departamental. Parámetro
# ajustable; main() lo reduce automáticamente si no produce partición no
# trivial (>=3 cohortes y grupo nunca-tratado no vacío).
C_BAR = 0.40

# Primer y último año en que un departamento puede "adoptar" (cruzar el
# umbral). 2009 excluido; la adopción se evalúa sobre 2010-2018.
ADOPCION_MIN, ADOPCION_MAX = 2010, 2018

# Bootstrap por bloque (departamento) para la inferencia de Callaway-
# Sant'Anna.
N_BOOT = 1000

# Diccionario de variables ENAHO Módulo 400 por año. Tras sondear los
# metadatos de los 15 años (2004-2018), las variables relevantes
# resultaron ESTABLES en nomenclatura a lo largo de toda la ventana:
#   - P4195: afiliación al SIS (==1 ⇒ afiliado; el "no" se codifica 0 en
#     los años tempranos y 2 en los tardíos, pero 1 siempre = afiliado).
#   - P4191: afiliación a EsSalud.
#   - P414$01: recibió consulta (últimas 4 semanas)   → consulta.
#   - P414$09: recibió vacunas (últimos 3 meses)       } preventiva
#   - P414$10: recibió control de salud de niños       }
#   - P414$13: tuvo hospitalización (últimos 12 meses) → hospitalización.
#     (1=Sí, 2=No en todos los años para la familia P414$NN.)
#   - P203 parentesco, P207 sexo, P208A edad.
#   - UBIGEO (departamento = primeros 2 dígitos), DOMINIO (región
#     natural), ESTRATO (urbano/rural), CONGLOME (UPM = clúster),
#     VIVIENDA, HOGAR, CODPERSO, FACTOR07 (factor de expansión).
# Se mantiene la estructura VARIABLES_POR_ANIO (mapeo por año) por si
# el INEI re-publica versiones con cambios; hoy todas apuntan al mismo
# conjunto, validado contra los .sav reales.
VARS_COMUNES = {
    "sis": "P4195",
    "essalud": "P4191",
    "consulta": "P414$01",
    "vacunas": "P414$09",
    "control_ninos": "P414$10",
    "hospital": "P414$13",
    "parentesco": "P203",
    "sexo": "P207",
    "edad": "P208A",
    "ubigeo": "UBIGEO",
    "dominio": "DOMINIO",
    "estrato": "ESTRATO",
    "conglome": "CONGLOME",
    "vivienda": "VIVIENDA",
    "hogar": "HOGAR",
    "codperso": "CODPERSO",
    "peso": "FACTOR07",
}
VARIABLES_POR_ANIO = {y: dict(VARS_COMUNES) for y in ANIOS}

# Dominios INEI → región natural (Lima Metropolitana → costa por
# convención, idéntico a cap13_caja_gasto_oop.py).
REGION_NATURAL = {
    1: "costa", 2: "costa", 3: "costa", 8: "costa",
    4: "sierra", 5: "sierra", 6: "sierra",
    7: "selva",
}

# Nombre de departamento por código UBIGEO (2 primeros dígitos).
DEPARTAMENTOS = {
    "01": "Amazonas", "02": "Áncash", "03": "Apurímac", "04": "Arequipa",
    "05": "Ayacucho", "06": "Cajamarca", "07": "Callao", "08": "Cusco",
    "09": "Huancavelica", "10": "Huánuco", "11": "Ica", "12": "Junín",
    "13": "La Libertad", "14": "Lambayeque", "15": "Lima", "16": "Loreto",
    "17": "Madre de Dios", "18": "Moquegua", "19": "Pasco", "20": "Piura",
    "21": "Puno", "22": "San Martín", "23": "Tacna", "24": "Tumbes",
    "25": "Ucayali",
}

# Desenlaces de utilización.
DESENLACES = ["consulta", "preventiva", "hospitaliz"]
ETQ_DESENLACE = {
    "consulta": "Consulta médica (últimas 4 semanas)",
    "preventiva": "Atención preventiva (vacunas o control de salud del niño)",
    "hospitaliz": "Hospitalización (últimos 12 meses)",
}

# Variables de cobertura SIS oficial de referencia (INEI/ENAHO), para la
# verificación de validación. La cobertura nacional de afiliación al SIS
# reportada por la ENAHO fue del orden de 38-40% hacia 2008 y de ~49-50%
# hacia 2018; se usan como cifras de contraste de orden de magnitud.
REF_SIS = {2008: 38.3, 2018: 49.0}


# ===== UTILIDADES =====

def log(msg: str) -> None:
    print(f"[cap14] {msg}", flush=True)


def find_sav_400(anio: int) -> Path:
    """Localiza el .sav del Módulo 400 del año, case-insensitive."""
    pats = glob.glob(f"{RAW_ROOT}/{anio}/**/*-400.sav", recursive=True)
    pats += glob.glob(f"{RAW_ROOT}/{anio}/**/*-400.SAV", recursive=True)
    pats = sorted(set(p for p in pats if p.lower().endswith("-400.sav")))
    if not pats:
        raise FileNotFoundError(f"No .sav Módulo 400 para {anio} en {RAW_ROOT}/{anio}")
    return Path(pats[0])


def w_mean(x: pd.Series, w: pd.Series) -> float:
    mask = w.notna() & x.notna() & np.isfinite(x)
    if mask.sum() == 0 or w[mask].sum() == 0:
        return float("nan")
    return float(np.average(x[mask], weights=w[mask]))


# ===== CARGA Y CONSTRUCCIÓN POR AÑO =====

def cargar_anio(anio: int) -> pd.DataFrame:
    """Lee el Módulo 400 de un año, construye indicadores individuales y
    geografía, y devuelve un DataFrame estandarizado."""
    vm = VARIABLES_POR_ANIO[anio]
    path = find_sav_400(anio)
    cols = [vm["sis"], vm["essalud"], vm["consulta"], vm["vacunas"],
            vm["control_ninos"], vm["hospital"], vm["parentesco"],
            vm["sexo"], vm["edad"], vm["ubigeo"], vm["dominio"],
            vm["estrato"], vm["conglome"], vm["vivienda"], vm["hogar"],
            vm["codperso"], vm["peso"]]
    # Algunos años pueden no traer alguna col secundaria; leer solo las
    # presentes y avisar de faltantes.
    _, meta = pyreadstat.read_sav(str(path), metadataonly=True)
    presentes_upper = {c.upper() for c in meta.column_names}
    # Mapa nombre_real (respetando '$') -> requerido.
    real_por_upper = {c.upper(): c for c in meta.column_names}
    usecols, faltan = [], []
    for c in cols:
        if c.upper() in presentes_upper:
            usecols.append(real_por_upper[c.upper()])
        else:
            faltan.append(c)
    if faltan:
        log(f"  {anio}: ADVERTENCIA, columnas no halladas: {faltan}")
    df, _ = pyreadstat.read_sav(str(path), usecols=usecols)
    # Renombrar a claves canónicas (resuelve el '$' y la variación de caso).
    ren = {}
    for k, real in vm.items():
        for c in df.columns:
            if c.upper() == real.upper():
                ren[c] = k
                break
    df = df.rename(columns=ren)

    out = pd.DataFrame(index=df.index)
    num = lambda s: pd.to_numeric(df[s], errors="coerce") if s in df else pd.Series(np.nan, index=df.index)

    # Indicadores de utilización (1=Sí en la familia P414$NN).
    out["consulta"] = (num("consulta") == 1).astype(float)
    out["preventiva"] = ((num("vacunas") == 1) | (num("control_ninos") == 1)).astype(float)
    out["hospitaliz"] = (num("hospital") == 1).astype(float)
    # Afiliación al SIS (==1 en todos los años).
    out["sis_afil"] = (num("sis") == 1).astype(float)
    out["essalud_afil"] = (num("essalud") == 1).astype(float)

    # Demografía / controles.
    out["edad"] = num("edad")
    out["edad2"] = out["edad"] ** 2
    out["mujer"] = (num("sexo") == 2).astype(float)

    # Geografía.
    ubi = df["ubigeo"].astype(str).str.zfill(6) if "ubigeo" in df else pd.Series("", index=df.index)
    out["dep_cod"] = ubi.str[:2]
    out["departamento"] = out["dep_cod"].map(DEPARTAMENTOS)
    dom = num("dominio")
    out["region_natural"] = dom.map(REGION_NATURAL)
    estrato = num("estrato")
    out["area"] = np.where(estrato.isin([6, 7, 8]), "rural", "urbano")
    out["area_rural"] = (out["area"] == "rural").astype(float)

    # Identificadores y peso.
    out["conglome"] = df["conglome"].astype(str).str.strip() if "conglome" in df else ""
    out["peso"] = num("peso")
    out["anio"] = anio
    # Clúster único entre años: año + conglome (un conglomerado se repite
    # de nombre entre años pero corresponde a UPM distintas por panel
    # rotativo; se agrupa por (anio, conglome) para la inferencia).
    out["cluster"] = out["anio"].astype(str) + "_" + out["conglome"]
    return out


def cargar_panel() -> pd.DataFrame:
    frames = []
    for y in ANIOS:
        log(f"Cargando ENAHO Módulo 400 {y}...")
        frames.append(cargar_anio(y))
    df = pd.concat(frames, ignore_index=True)
    # Filtrar registros sin departamento válido o sin peso.
    df = df[df["departamento"].notna() & df["peso"].notna() & (df["peso"] > 0)].copy()
    log(f"Panel apilado: {len(df):,} personas-año, "
        f"{df['departamento'].nunique()} departamentos, "
        f"{df['anio'].nunique()} años.")
    return df


# ===== COBERTURA SIS Y DEFINICIÓN DE COHORTES (DATO 14.B) =====

def cobertura_dep_anio(df: pd.DataFrame) -> pd.DataFrame:
    """Cobertura SIS ponderada por departamento × año."""
    rows = []
    for (dep, y), g in df.groupby(["departamento", "anio"]):
        rows.append({
            "departamento": dep, "anio": y,
            "cob_sis": w_mean(g["sis_afil"], g["peso"]),
            "tasa_consulta": w_mean(g["consulta"], g["peso"]),
            "tasa_preventiva": w_mean(g["preventiva"], g["peso"]),
            "tasa_hospitaliz": w_mean(g["hospitaliz"], g["peso"]),
            "n": len(g),
        })
    return pd.DataFrame(rows).sort_values(["departamento", "anio"]).reset_index(drop=True)


def definir_cohortes(cob: pd.DataFrame, c_bar: float) -> dict:
    """g_d = primer año en [ADOPCION_MIN, ADOPCION_MAX] en que cob_sis>=c_bar.
    Devuelve dict departamento -> g_d (np.nan si nunca-tratado)."""
    gd = {}
    for dep, g in cob.groupby("departamento"):
        gsub = g[(g["anio"] >= ADOPCION_MIN) & (g["anio"] <= ADOPCION_MAX)]
        cruces = gsub[gsub["cob_sis"] >= c_bar]["anio"]
        gd[dep] = int(cruces.min()) if len(cruces) else np.nan
    return gd


def etiqueta_cohorte(g_d) -> str:
    if pd.isna(g_d):
        return "Nunca-tratado"
    if g_d == 2010:
        return "Temprano (2010)"
    if 2011 <= g_d <= 2014:
        return "Medio (2011-2014)"
    return "Tardío (2015-2018)"


# ===== TWFE within-transformation (DATO 14.C) =====

def two_way_demean(df: pd.DataFrame, cols: list[str], fe1: str, fe2: str,
                   w: str | None = None, n_iter: int = 30, tol: float = 1e-10) -> pd.DataFrame:
    """Demeaning a dos vías (alternating projections) para absorber efectos
    fijos de fe1 (departamento) y fe2 (año). Devuelve las columnas
    transformadas (residualizadas respecto de ambos FE). Si w no es None,
    usa medias ponderadas (no se usa en la estimación principal, que va
    sin ponderar siguiendo el patrón de cap13)."""
    X = df[cols].to_numpy(dtype=float).copy()
    g1 = df[fe1].astype("category").cat.codes.to_numpy()
    g2 = df[fe2].astype("category").cat.codes.to_numpy()
    n1, n2 = g1.max() + 1, g2.max() + 1
    for _ in range(n_iter):
        prev = X.copy()
        # demean por fe1
        for j in range(X.shape[1]):
            sums = np.bincount(g1, weights=X[:, j], minlength=n1)
            cnts = np.bincount(g1, minlength=n1)
            X[:, j] -= (sums / np.where(cnts == 0, 1, cnts))[g1]
        # demean por fe2
        for j in range(X.shape[1]):
            sums = np.bincount(g2, weights=X[:, j], minlength=n2)
            cnts = np.bincount(g2, minlength=n2)
            X[:, j] -= (sums / np.where(cnts == 0, 1, cnts))[g2]
        if np.max(np.abs(X - prev)) < tol:
            break
    return pd.DataFrame(X, columns=cols, index=df.index)


def estimar_twfe(df: pd.DataFrame, dep: str, controles: list[str]) -> dict:
    """DiD-TWFE: Y_idt = a_d + g_t + beta*SISexp + X*theta + e, con
    within-transformation de departamento y año, MCO (LPM) y SE cluster
    por (anio, conglome)."""
    sub = df.dropna(subset=[dep, "sisexp", "departamento", "anio", "cluster"] + controles).copy()
    cols = [dep, "sisexp"] + controles
    dm = two_way_demean(sub, cols, "departamento", "anio")
    y = dm[dep].to_numpy(dtype=float)
    Xmat = dm[["sisexp"] + controles].to_numpy(dtype=float)
    model = sm.OLS(y, Xmat)
    n_fe = sub["departamento"].nunique() + sub["anio"].nunique() - 1  # FE absorbidos
    res = model.fit(cov_type="cluster", cov_kwds={"groups": sub["cluster"].to_numpy()})
    # Índice 0 = sisexp (beta del DiD).
    beta = float(res.params[0]); se = float(res.bse[0])
    t = beta / se if se > 0 else float("nan")
    from scipy import stats as _st
    pval = float(2 * (1 - _st.norm.cdf(abs(t))))
    ci_lo, ci_hi = beta - 1.96 * se, beta + 1.96 * se
    return {"dep": dep, "beta": beta, "se": se, "t": t, "p": pval,
            "ci_lo": ci_lo, "ci_hi": ci_hi, "n": int(len(sub)),
            "n_clusters": int(sub["cluster"].nunique()), "n_fe": n_fe}


# ===== CALLAWAY-SANT'ANNA MANUAL (DATO 14.D) =====

def celdas_dep_anio(df: pd.DataFrame, outcome: str) -> dict:
    """Precalcula, por (departamento, año), la suma ponderada del desenlace
    (sw_y = Σ w·y), la suma de pesos (sw = Σ w) y el N de celda. Todas las
    medias de grupo se reconstruyen agregando estas celdas, lo que hace el
    cálculo del ATT y su bootstrap exactos y O(deps×años)."""
    cells = {}
    sub = df.dropna(subset=[outcome, "peso"])
    g = sub.groupby(["departamento", "anio"])
    swy = g.apply(lambda x: float(np.sum(x["peso"] * x[outcome]))).to_dict()
    sw = g["peso"].sum().to_dict()
    n = g.size().to_dict()
    for key in sw:
        cells[key] = (swy.get(key, 0.0), sw.get(key, 0.0), int(n.get(key, 0)))
    return cells


def _mean_grupo(cells: dict, deps: list, t: int) -> tuple[float, int]:
    """Media ponderada del desenlace para un conjunto de departamentos en el
    año t, a partir de las celdas precomputadas. Devuelve (media, N)."""
    swy = sw = 0.0
    nn = 0
    for d in deps:
        c = cells.get((d, t))
        if c is not None:
            swy += c[0]; sw += c[1]; nn += c[2]
    return (swy / sw if sw > 0 else float("nan")), nn


def calcular_att_cells(cells: dict, gd: dict) -> pd.DataFrame:
    """ATT(g,t) = (Y_{g,t}-Y_{g,g-1}) - (Y_{never,t}-Y_{never,g-1}) a partir
    de celdas. g-1 = último año pre-tratamiento disponible en la ventana."""
    deps_never = [d for d, g in gd.items() if pd.isna(g)]
    years = sorted({t for (_, t) in cells.keys()})

    def prev_year(g):
        ys = [y for y in ANIOS if y < g]
        return max(ys) if ys else None

    rows = []
    cohortes_g = sorted({int(g) for g in gd.values() if not pd.isna(g)})
    for g in cohortes_g:
        deps_g = [d for d, gg in gd.items() if (not pd.isna(gg)) and int(gg) == g]
        g_prev = prev_year(g)
        if g_prev is None:
            continue
        ybase_g, _ = _mean_grupo(cells, deps_g, g_prev)
        ybase_n, _ = _mean_grupo(cells, deps_never, g_prev)
        for t in years:
            if t < g:
                continue
            yt_g, n_g = _mean_grupo(cells, deps_g, t)
            yt_n, _ = _mean_grupo(cells, deps_never, t)
            att = (yt_g - ybase_g) - (yt_n - ybase_n)
            rows.append({"cohorte": g, "anio": t, "k": t - g,
                         "att": att, "n": n_g})
    return pd.DataFrame(rows)


def agregar_att(att_df: pd.DataFrame, pesos_cohorte: dict) -> dict:
    """ATT_simple (promedio simple), ATT_global (ponderado por peso
    poblacional de la cohorte) y ATT_dinamico(k)."""
    valid = att_df.dropna(subset=["att"])
    if len(valid) == 0:
        return {"simple": float("nan"), "global": float("nan"), "dinamico": {}}
    att_simple = float(valid["att"].mean())
    w = valid["cohorte"].map(pesos_cohorte).to_numpy(dtype=float)
    a = valid["att"].to_numpy(dtype=float)
    att_global = float(np.average(a, weights=w)) if np.nansum(w) > 0 else float("nan")
    dyn = valid.groupby("k")["att"].mean().to_dict()
    return {"simple": att_simple, "global": att_global, "dinamico": dyn}


def bootstrap_att(cells: dict, gd: dict, pesos_cohorte: dict,
                  n_boot: int) -> dict:
    """Bootstrap por bloque (departamento) sobre las celdas precomputadas.
    Remuestrea departamentos con reemplazo y recompone los agregados."""
    deps = sorted({d for (d, _) in cells.keys()})
    rng = np.random.default_rng(SEED)
    base = agregar_att(calcular_att_cells(cells, gd), pesos_cohorte)
    dyn_keys = sorted(base["dinamico"].keys())
    sims_simple, sims_global = [], []
    sims_dyn = {k: [] for k in dyn_keys}
    for _ in range(n_boot):
        sample = rng.choice(deps, size=len(deps), replace=True)
        cells_b, gd_b, pc_b = {}, {}, {}
        for i, d in enumerate(sample):
            db = f"{d}__b{i}"
            gd_b[db] = gd.get(d, np.nan)
            for t in {tt for (dd, tt) in cells.keys() if dd == d}:
                cells_b[(db, t)] = cells[(d, t)]
        # pesos por cohorte recompuestos sobre la muestra
        pc_b = {}
        for db, g in gd_b.items():
            if pd.isna(g):
                continue
            pc_b.setdefault(int(g), 0.0)
            pc_b[int(g)] += sum(cells_b[(db, t)][1] for (dd, t) in cells_b if dd == db)
        agg_b = agregar_att(calcular_att_cells(cells_b, gd_b), pc_b)
        sims_simple.append(agg_b["simple"])
        sims_global.append(agg_b["global"])
        for k in dyn_keys:
            sims_dyn[k].append(agg_b["dinamico"].get(k, np.nan))

    def se(v):
        v = np.array([x for x in v if x is not None and np.isfinite(x)])
        return float(np.std(v, ddof=1)) if len(v) > 1 else float("nan")
    return {"se_simple": se(sims_simple), "se_global": se(sims_global),
            "se_dinamico": {k: se(sims_dyn[k]) for k in dyn_keys}}


# ===== EVENT STUDY (DATO 14.D) =====

def estimar_event_study(df: pd.DataFrame, outcome: str,
                        kmin: int = -5, kmax: int = 8) -> pd.DataFrame:
    """Event study con dummies de tiempo relativo a la cohorte, omitiendo
    k=-1. Within-transformation de departamento y año; SE cluster."""
    sub = df.dropna(subset=[outcome, "departamento", "anio", "cluster"]).copy()
    sub["g_d"] = sub["departamento"].map(lambda d: df.attrs["gd"].get(d, np.nan))
    sub = sub[sub["g_d"].notna()].copy()  # solo tratados eventualmente
    sub["k"] = sub["anio"] - sub["g_d"]
    # binning en extremos
    sub["k_bin"] = sub["k"].clip(lower=kmin, upper=kmax).astype(int)
    ks = [k for k in range(kmin, kmax + 1) if k != -1]
    for k in ks:
        sub[f"d_{k}"] = (sub["k_bin"] == k).astype(float)
    dcols = [f"d_{k}" for k in ks]
    cols = [outcome] + dcols + ["edad", "edad2", "mujer", "area_rural"]
    sub2 = sub.dropna(subset=["edad", "edad2", "mujer", "area_rural"]).copy()
    dm = two_way_demean(sub2, cols, "departamento", "anio")
    y = dm[outcome].to_numpy(dtype=float)
    Xmat = dm[dcols + ["edad", "edad2", "mujer", "area_rural"]].to_numpy(dtype=float)
    res = sm.OLS(y, Xmat).fit(cov_type="cluster",
                              cov_kwds={"groups": sub2["cluster"].to_numpy()})
    rows = []
    for i, k in enumerate(ks):
        rows.append({"k": k, "beta": float(res.params[i]),
                     "se": float(res.bse[i])})
    rows.append({"k": -1, "beta": 0.0, "se": 0.0})  # referencia
    return pd.DataFrame(rows).sort_values("k").reset_index(drop=True)


# ===== HETEROGENEIDAD (DATO 14.D) =====

def estimar_heterogeneidad(df: pd.DataFrame, outcome: str) -> list[dict]:
    """TWFE por subgrupos: área (urbano/rural) y región natural
    (costa/sierra/selva). El quintil de gasto se omite (requiere fusión
    con el módulo Sumaria de los 15 años)."""
    controles = ["edad", "edad2", "mujer", "area_rural"]
    out = []
    for area in ["urbano", "rural"]:
        sub = df[df["area"] == area]
        r = estimar_twfe(sub, outcome, [c for c in controles if c != "area_rural"])
        out.append({"subgrupo": f"Área: {area}", "beta": r["beta"],
                    "se": r["se"], "n": r["n"]})
    for reg in ["costa", "sierra", "selva"]:
        sub = df[df["region_natural"] == reg]
        r = estimar_twfe(sub, outcome, controles)
        out.append({"subgrupo": f"Región: {reg}", "beta": r["beta"],
                    "se": r["se"], "n": r["n"]})
    return out


# ===== EXPORTACIÓN DEL ANEXO (secciones 1-7) =====

def _fmt(x, dec=3):
    if x is None or (isinstance(x, float) and (np.isnan(x) or not np.isfinite(x))):
        return "—"
    return f"{x:,.{dec}f}"


def _pct(x, dec=1):
    if x is None or (isinstance(x, float) and (np.isnan(x) or not np.isfinite(x))):
        return "—"
    return f"{100*x:,.{dec}f}"


def exportar_anexo(ctx: dict, path_out: Path) -> None:
    L: list[str] = []
    L.append("# Anexo de resultados — Caja 14.1: efecto del SIS sobre el uso "
             "de servicios (diferencias en diferencias, ENAHO 2004-2018)")
    L.append("")
    L.append("Fuente: ENAHO Módulo 400 (Salud), INEI, años "
             f"{min(ctx['anios'])}-{max(ctx['anios'])} (excluye "
             f"{ANIO_TRANSICION}, transición LMAUS). N = {ctx['n']:,} "
             "personas-año.")
    L.append("")

    # ---- 1 ----
    L.append("## 1. Decisiones operativas de la identificación")
    L.append("")
    L.append(f"- **Ventana temporal:** {min(ctx['anios'])}-{max(ctx['anios'])}, "
             f"excluyendo {ANIO_TRANSICION} (año de promulgación de la LMAUS, "
             "Ley 29344, tomado como transición).")
    L.append("- **Unidad de observación:** persona (ENAHO Módulo 400). "
             "Agregación auxiliar a departamento × año para definir el "
             "tratamiento.")
    L.append(f"- **Tratamiento escalonado:** cohortes departamentales. El "
             f"departamento d adopta en el año g_d = primer año entre "
             f"{ADOPCION_MIN} y {ADOPCION_MAX} en que su cobertura SIS "
             f"ponderada cruza el umbral C_BAR = {ctx['c_bar']:.0%}. "
             "SISexp_dt = 1 si t ≥ g_d. Departamentos que nunca cruzan = "
             "grupo nunca-tratado (contrafactual).")
    L.append("- **Por qué exposición departamental y no afiliación "
             "individual:** la afiliación individual al SIS es endógena por "
             "selección (quienes se afilian difieren en salud, ingreso y "
             "necesidad), como advierte el §14.2. El diseño de forma "
             "reducida a nivel departamental explota la expansión "
             "escalonada post-LMAUS y evita esa selección, a costa de "
             "estimar un efecto de intención de tratar local a la "
             "expansión.")
    L.append("- **Desenlaces:** consulta médica (últimas 4 semanas, "
             "`P414$01`), atención preventiva (vacunas `P414$09` o control "
             "de salud del niño `P414$10`), hospitalización (últimos 12 "
             "meses, `P414$13`).")
    L.append("- **Especificación TWFE:** modelo de probabilidad lineal con "
             "efectos fijos de departamento y de año (absorbidos por "
             "transformación *within*), controles individuales (edad, edad², "
             "sexo, área) y errores estándar agrupados por conglomerado de "
             "muestreo (interacción año × conglomerado de la ENAHO).")
    L.append("- **Verificación:** estimador de Callaway y Sant'Anna (2021) "
             "implementado manualmente sobre ATT(g,t) con los nunca-tratados "
             "como contrafactual, event study de tendencias paralelas y "
             "heterogeneidad por subgrupos.")
    L.append("")

    # ---- 2 ----
    L.append("## 2. Cobertura SIS por departamento y año de adopción (Tabla 1)")
    L.append("")
    L.append("Extracto: cobertura SIS ponderada en años seleccionados y "
             "cohorte de adopción resultante.")
    L.append("")
    L.append("| Departamento | 2004 | 2008 | 2012 | 2018 | Año adopción g_d | Cohorte |")
    L.append("|---|---:|---:|---:|---:|---:|---|")
    for r in ctx["tabla1"]:
        L.append(f"| {r['departamento']} | {_pct(r.get(2004))} | "
                 f"{_pct(r.get(2008))} | {_pct(r.get(2012))} | "
                 f"{_pct(r.get(2018))} | {r['g_d_str']} | {r['cohorte']} |")
    L.append("")
    L.append("*Cobertura SIS = proporción ponderada (FACTOR07) de personas "
             "afiliadas al SIS (`P4195==1`). Cifras en %.*")
    L.append("")

    # ---- 3 ----
    L.append("## 3. Tasas de utilización por cohorte y periodo (Tabla 2 — DATO 14.A)")
    L.append("")
    L.append("Tasas ponderadas de utilización por grupo de cohorte y periodo "
             "pre/post adopción.")
    L.append("")
    L.append("| Grupo (cohorte) | Periodo | Consulta % | Preventiva % | Hospitaliz. % | N |")
    L.append("|---|---|---:|---:|---:|---:|")
    for r in ctx["tabla2"]:
        L.append(f"| {r['cohorte']} | {r['periodo']} | {_pct(r['consulta'])} | "
                 f"{_pct(r['preventiva'])} | {_pct(r['hospitaliz'])} | {r['n']:,} |")
    L.append("")
    L.append("*Periodo pre = años anteriores a g_d de la cohorte; post = "
             "años desde g_d. Para nunca-tratados se usa el corte 2010. "
             "Tasas ponderadas por FACTOR07.*")
    L.append("")

    # ---- 4 ----
    L.append("## 4. Estimación DiD-TWFE del efecto del SIS (Tabla 3 — DATO 14.C)")
    L.append("")
    L.append("Variable de tratamiento: SISexp_dt (exposición a entorno "
             "departamental de alta cobertura SIS). Modelo de probabilidad "
             "lineal con FE de departamento y año.")
    L.append("")
    L.append("| Desenlace | β (DiD) | SE clúster | t | p-valor | IC95% | N |")
    L.append("|---|---:|---:|---:|---:|---|---:|")
    for dep in DESENLACES:
        r = ctx["twfe"][dep]
        L.append(f"| {ETQ_DESENLACE[dep]} | {_fmt(r['beta'],4)} | "
                 f"{_fmt(r['se'],4)} | {_fmt(r['t'],2)} | {_fmt(r['p'],4)} | "
                 f"[{_fmt(r['ci_lo'],4)}, {_fmt(r['ci_hi'],4)}] | {r['n']:,} |")
    L.append("")
    nc = ctx["twfe"]["consulta"]["n_clusters"]
    L.append(f"*Coeficientes en puntos de probabilidad (multiplicar por 100 "
             f"para puntos porcentuales). Errores estándar agrupados por "
             f"conglomerado (año × conglomerado ENAHO; {nc:,} clústeres en la "
             "regresión de consulta). FE de departamento y año absorbidos por "
             "transformación within.*")
    L.append("")

    # ---- 5 ----
    L.append("## 5. Verificación con Callaway-Sant'Anna (Tabla 4 — DATO 14.D)")
    L.append("")
    L.append("Estimador robusto a tratamiento escalonado con efectos "
             "heterogéneos. ATT(g,t) con nunca-tratados como contrafactual; "
             f"inferencia por bootstrap de bloque (departamento, {N_BOOT:,} "
             "réplicas).")
    L.append("")
    L.append("| Desenlace | ATT simple | SE | ATT global (pond.) | SE | β TWFE (comparación) |")
    L.append("|---|---:|---:|---:|---:|---:|")
    for dep in DESENLACES:
        cs = ctx["cs"][dep]
        L.append(f"| {ETQ_DESENLACE[dep]} | {_fmt(cs['agg']['simple'],4)} | "
                 f"{_fmt(cs['boot']['se_simple'],4)} | "
                 f"{_fmt(cs['agg']['global'],4)} | "
                 f"{_fmt(cs['boot']['se_global'],4)} | "
                 f"{_fmt(ctx['twfe'][dep]['beta'],4)} |")
    L.append("")
    L.append("ATT dinámico por años desde la adopción (k), desenlace consulta:")
    L.append("")
    L.append("| k (años desde adopción) | ATT(k) | SE |")
    L.append("|---:|---:|---:|")
    cs_c = ctx["cs"]["consulta"]
    for k in sorted(cs_c["agg"]["dinamico"]):
        L.append(f"| {k} | {_fmt(cs_c['agg']['dinamico'][k],4)} | "
                 f"{_fmt(cs_c['boot']['se_dinamico'].get(k),4)} |")
    L.append("")
    L.append("*Una coincidencia razonable entre el ATT global de "
             "Callaway-Sant'Anna y el β TWFE indica que la heterogeneidad de "
             "efectos no contamina gravemente el estimador de dos vías; una "
             "divergencia sustantiva señalaría lo contrario (§14.2.4).*")
    L.append("")

    # ---- 6 ----
    L.append("## 6. Event study: tendencias paralelas y dinámica (Tabla 5 — DATO 14.D)")
    L.append("")
    L.append("Coeficientes de tiempo relativo a la adopción (k), omitiendo "
             "k=−1 como referencia. Desenlace: consulta médica.")
    L.append("")
    L.append("| k | β_k | SE clúster |")
    L.append("|---:|---:|---:|")
    for _, r in ctx["event"]["consulta"].iterrows():
        L.append(f"| {int(r['k'])} | {_fmt(r['beta'],4)} | {_fmt(r['se'],4)} |")
    L.append("")
    L.append("*Coeficientes pre-adopción (k<0) cercanos a cero respaldan el "
             "supuesto de tendencias paralelas; coeficientes post (k≥0) "
             "crecientes describen la dinámica del efecto.*")
    L.append("")

    # ---- 7 ----
    L.append("## 7. Heterogeneidad por subgrupos (Tabla 6 — DATO 14.D)")
    L.append("")
    L.append("TWFE por subgrupos. Desenlace: consulta médica.")
    L.append("")
    L.append("| Subgrupo | β (DiD) | SE clúster | N |")
    L.append("|---|---:|---:|---:|")
    for r in ctx["het"]["consulta"]:
        L.append(f"| {r['subgrupo']} | {_fmt(r['beta'],4)} | "
                 f"{_fmt(r['se'],4)} | {r['n']:,} |")
    L.append("")
    L.append("*El quintil de gasto no se calcula en este anexo: requiere "
             "fusión con el módulo Sumaria de los 15 años, fuera del alcance "
             "mínimo de esta corrida. Heterogeneidad reportada por área y "
             "región natural, ambas derivables del Módulo 400.*")
    L.append("")

    # ---- Validación ----
    L.append("## Validación contra cifras de referencia")
    L.append("")
    for y in sorted(ctx["validacion"]):
        v = ctx["validacion"][y]
        L.append(f"- **Cobertura SIS nacional ponderada {y}:** "
                 f"{_pct(v['estimado'])}% (referencia INEI/ENAHO ≈ "
                 f"{v['ref']:.1f}%; |Δ| = {abs(100*v['estimado']-v['ref']):.1f} pp).")
    L.append("")

    L.append("*Generado por `codigo/python/cap14_caja_sis_did.py` "
             "(repositorio de reproducibilidad).*")

    path_out.parent.mkdir(parents=True, exist_ok=True)
    path_out.write_text("\n".join(L) + "\n", encoding="utf-8")


# ===== PIPELINE PRINCIPAL =====

def main() -> int:
    log("Inicio: Caja 14.1 — DiD del SIS sobre uso de servicios (ENAHO 2004-2018)")
    df = cargar_panel()

    # --- Cobertura y cohortes (DATO 14.B) ---
    cob = cobertura_dep_anio(df)
    c_bar = C_BAR
    gd = definir_cohortes(cob, c_bar)
    # Asegurar partición no trivial: >=3 cohortes y nunca-tratados no vacío.
    def particion_ok(gd):
        gs = [g for g in gd.values() if not pd.isna(g)]
        n_never = sum(1 for g in gd.values() if pd.isna(g))
        n_cohortes = len({etiqueta_cohorte(g) for g in gs})
        return (n_cohortes >= 3) and (n_never >= 1)
    while not particion_ok(gd) and c_bar > 0.15:
        c_bar -= 0.05
        gd = definir_cohortes(cob, c_bar)
        log(f"  Ajustando C_BAR -> {c_bar:.0%} para partición no trivial")
    log(f"C_BAR final: {c_bar:.0%}")
    n_never = sum(1 for g in gd.values() if pd.isna(g))
    log(f"Cohortes: {sorted({int(g) for g in gd.values() if not pd.isna(g)})}; "
        f"nunca-tratados: {n_never} departamentos")

    df["g_d"] = df["departamento"].map(gd)
    df["sisexp"] = np.where(df["g_d"].notna() & (df["anio"] >= df["g_d"]), 1.0, 0.0)
    df.attrs["gd"] = gd

    # Pesos poblacionales por cohorte (suma de FACTOR07) para ATT global.
    pesos_cohorte = {}
    for g in sorted({int(x) for x in gd.values() if not pd.isna(x)}):
        deps_g = [d for d, gg in gd.items() if gg == g]
        pesos_cohorte[g] = float(df[df["departamento"].isin(deps_g)]["peso"].sum())

    # --- Tabla 1: cobertura por dep × año seleccionados ---
    piv = cob.pivot(index="departamento", columns="anio", values="cob_sis")
    tabla1 = []
    for dep in sorted(piv.index):
        g = gd.get(dep, np.nan)
        row = {"departamento": dep,
               "g_d_str": (str(int(g)) if not pd.isna(g) else "—"),
               "cohorte": etiqueta_cohorte(g)}
        for y in [2004, 2008, 2012, 2018]:
            row[y] = piv.loc[dep, y] if y in piv.columns else np.nan
        tabla1.append(row)

    # --- Tabla 2: tasas por cohorte × periodo (DATO 14.A) ---
    df["grupo_cohorte"] = df["g_d"].map(etiqueta_cohorte)
    def periodo_row(r):
        if pd.isna(r["g_d"]):
            return "pre (≤2009)" if r["anio"] <= 2009 else "post (≥2010)"
        return "pre" if r["anio"] < r["g_d"] else "post"
    df["periodo"] = df.apply(periodo_row, axis=1)
    tabla2 = []
    for coh in ["Temprano (2010)", "Medio (2011-2014)", "Tardío (2015-2018)", "Nunca-tratado"]:
        for per in (["pre", "post"] if coh != "Nunca-tratado" else ["pre (≤2009)", "post (≥2010)"]):
            sub = df[(df["grupo_cohorte"] == coh) & (df["periodo"] == per)]
            if len(sub) == 0:
                continue
            tabla2.append({"cohorte": coh, "periodo": per,
                           "consulta": w_mean(sub["consulta"], sub["peso"]),
                           "preventiva": w_mean(sub["preventiva"], sub["peso"]),
                           "hospitaliz": w_mean(sub["hospitaliz"], sub["peso"]),
                           "n": len(sub)})

    # --- DATO 14.C: TWFE ---
    log("Estimando DiD-TWFE...")
    controles = ["edad", "edad2", "mujer", "area_rural"]
    twfe = {}
    for dep in DESENLACES:
        twfe[dep] = estimar_twfe(df, dep, controles)
        log(f"  {dep}: beta={twfe[dep]['beta']:.4f} SE={twfe[dep]['se']:.4f} "
            f"p={twfe[dep]['p']:.4f} N={twfe[dep]['n']:,}")

    # --- DATO 14.D: Callaway-Sant'Anna ---
    log("Estimando Callaway-Sant'Anna (ATT + bootstrap)...")
    cs = {}
    for dep in DESENLACES:
        cells = celdas_dep_anio(df, dep)
        att_df = calcular_att_cells(cells, gd)
        agg = agregar_att(att_df, pesos_cohorte)
        boot = bootstrap_att(cells, gd, pesos_cohorte, N_BOOT)
        cs[dep] = {"att_df": att_df, "agg": agg, "boot": boot}
        log(f"  {dep}: ATT_simple={agg['simple']:.4f} ATT_global={agg['global']:.4f}")

    # --- DATO 14.D: event study ---
    log("Estimando event study...")
    event = {dep: estimar_event_study(df, dep) for dep in ["consulta"]}

    # --- DATO 14.D: heterogeneidad ---
    log("Estimando heterogeneidad...")
    het = {dep: estimar_heterogeneidad(df, dep) for dep in ["consulta"]}

    # --- Validación ---
    log("Validación...")
    validacion = {}
    for y, ref in REF_SIS.items():
        sub = df[df["anio"] == y]
        est = w_mean(sub["sis_afil"], sub["peso"])
        validacion[y] = {"estimado": est, "ref": ref}
        log(f"  SIS {y}: estimado={100*est:.1f}% ref={ref:.1f}% "
            f"|Δ|={abs(100*est-ref):.1f}pp")

    ctx = {"anios": sorted(df["anio"].unique()), "n": len(df), "c_bar": c_bar,
           "tabla1": tabla1, "tabla2": tabla2, "twfe": twfe, "cs": cs,
           "event": event, "het": het, "validacion": validacion}

    log("Exportando anexo (secciones 1-7)...")
    exportar_anexo(ctx, ANEXO_OUT)
    log("Fin: anexo exportado a " + str(ANEXO_OUT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
