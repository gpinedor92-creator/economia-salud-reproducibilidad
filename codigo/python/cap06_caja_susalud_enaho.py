"""
cap06_caja_susalud_enaho.py
===========================

Produce los 4 tabulados de ENAHO 2015-2024 de la Caja 6.1 del Cap. 6 del
libro "Economía de la salud".

Fuentes
-------
- INEI-ENAHO Módulo 400 (Salud) años 2015-2024. Variable de afiliación
  P4191-P4198 (8 binarias de respuesta múltiple). El año 2014 no está
  descargado en el repo (gap conocido); la serie efectiva es 2015-2024
  (10 años). Estructura típica de la ruta:
  `datos/cap04/enaho-raw/AAAA/NNN-Modulo04/Enaho01A-AAAA-400.sav`.
- INEI-ENAHO Sumaria años 2015-2024. Variables GASHOG1D (gasto monetario
  del hogar), GRU11HD/GRU14HD (alimentos en/fuera del hogar), GRU51HD
  (gasto en cuidado y conservación de la salud), POBREZA. Estructura
  análoga: `enaho-raw/AAAA/NNN-Modulo34/Sumaria-AAAA.sav`.
- MINSA (2015), Cuentas Nacionales de Salud 1995-2012, y SUSALUD
  boletines estadísticos Q4 2024 y Q1 2025 como complemento documental.
  Sirven como cita y triangulación.

Definiciones operativas
-----------------------
- **Subsistema asegurador** (jerarquía mutuamente excluyente, por
  persona): aplicada en este orden para evitar doble conteo cuando una
  persona declara afiliación a más de un sistema:
    1. EPS                → P4193 == 1
    2. EsSalud sin EPS    → P4191 == 1 y P4193 ≠ 1
    3. SIS                → P4195 == 1 y P4191 ≠ 1 y P4193 ≠ 1
    4. FF.AA./Policial    → P4194 == 1 y (1-3 ≠ 1)
    5. Privado            → P4192 == 1 y (1-4 ≠ 1)
    6. Universitario      → P4196 == 1 y (1-5 ≠ 1)
    7. Escolar privado    → P4197 == 1 y (1-6 ≠ 1)
    8. Otro               → P4198 == 1 y (1-7 ≠ 1)
    9. Ninguno            → todas == 0 o NaN
- **Quintil de gasto**: quintiles del gasto monetario del hogar per
  cápita anual (GASHOG1D / MIEPERHO de Sumaria), ponderados por
  FACTOR07.
- **Región natural**: derivada de DOMINIO de ENAHO. Mapping estándar
  INEI: 1=Costa Norte, 2=Costa Centro, 3=Costa Sur, 4=Sierra Norte,
  5=Sierra Centro, 6=Sierra Sur, 7=Selva, 8=Lima Metropolitana.
- **Grupo etario**: cortes 0-14 / 15-29 / 30-49 / 50-64 / 65+.
- **Gasto catastrófico** (definición OMS-OPS estándar): gasto OOP en
  salud del hogar (GRU51HD) > 30% de la capacidad de pago del hogar
  (gasto no alimentario monetario = GASHOG1D − GRU11HD − GRU14HD). Se
  reporta también con umbral 40% como sensibilidad.
- **Morbilidad reportada** (Dato 4): persona con P401 == 1 (enfermedad
  crónica) y/o P4021..P4024 == 1 (síntoma agudo, enfermedad aguda,
  recaída, accidente) en últimas 4 semanas.
- **Utilización ambulatoria**: P414$01 == 1 (recibió consulta en
  últimas 4 semanas).
- **Utilización hospitalaria**: P414$13 == 1 (recibió hospitalización
  en últimos 12 meses).
- **Factor de expansión**: FACTOR07 (a nivel persona en Módulo 400 y a
  nivel hogar en Sumaria).

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from config import DATA_DIR, OUT_DIR

# UTF-8 en stdout para Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# -----------------------------------------------------------------------
# Constantes de configuración
# -----------------------------------------------------------------------

ENAHO_RAW = DATA_DIR / "cap04" / "enaho-raw"

# Mapping año → (path módulo 400, path sumaria)
ENAHO_PATHS = {
    2015: (
        ENAHO_RAW / "2015" / "498-Modulo04" / "Enaho01A-2015-400.sav",
        ENAHO_RAW / "2015" / "498-Modulo34" / "SUMARIA-2015.sav",
    ),
    2016: (
        ENAHO_RAW / "2016" / "546-Modulo04" / "546-Modulo04" / "Enaho01A-2016-400.sav",
        ENAHO_RAW / "2016" / "546-Modulo34" / "546-Modulo34" / "Sumaria-2016.sav",
    ),
    2017: (
        ENAHO_RAW / "2017" / "603-Modulo04" / "603-Modulo04" / "Enaho01A-2017-400.sav",
        ENAHO_RAW / "2017" / "603-Modulo34" / "603-Modulo34" / "Sumaria-2017.sav",
    ),
    2018: (
        ENAHO_RAW / "2018" / "634-Modulo04" / "634-Modulo04" / "Enaho01a-2018-400.sav",
        ENAHO_RAW / "2018" / "634-Modulo34" / "634-Modulo34" / "Sumaria-2018.sav",
    ),
    2019: (
        ENAHO_RAW / "2019" / "687-Modulo04" / "687-Modulo04" / "Enaho01A-2019-400.sav",
        ENAHO_RAW / "2019" / "687-Modulo34" / "687-Modulo34" / "Sumaria-2019.sav",
    ),
    2020: (
        ENAHO_RAW / "2020" / "737-Modulo04" / "737-Modulo04" / "Enaho01A-2020-400.sav",
        ENAHO_RAW / "2020" / "737-Modulo34" / "737-Modulo34" / "Sumaria-2020.sav",
    ),
    2021: (
        ENAHO_RAW / "2021" / "759-Modulo04" / "759-Modulo04" / "Enaho01A-2021-400.sav",
        ENAHO_RAW / "2021" / "759-Modulo34" / "759-Modulo34" / "Sumaria-2021.sav",
    ),
    2022: (
        ENAHO_RAW / "2022" / "784-Modulo04" / "784-Modulo04" / "Enaho01A-2022-400.sav",
        ENAHO_RAW / "2022" / "784-Modulo34" / "784-Modulo34" / "Sumaria-2022.sav",
    ),
    2023: (
        ENAHO_RAW / "2023" / "906-Modulo04" / "906-Modulo04" / "Enaho01A-2023-400.sav",
        ENAHO_RAW / "2023" / "906-Modulo34" / "906-Modulo34" / "Sumaria-2023.sav",
    ),
    2024: (
        ENAHO_RAW / "2024" / "966-Modulo04" / "966-Modulo04" / "Enaho01A-2024-400.sav",
        ENAHO_RAW / "2024" / "966-Modulo34" / "966-Modulo34" / "Sumaria-2024.sav",
    ),
}

# Variables del Módulo 400 que cargamos por año
M400_BASE_VARS = [
    "CONGLOME", "VIVIENDA", "HOGAR", "CODPERSO",
    "FACTOR07",
    "DOMINIO", "ESTRATO",
    # Edad / sexo (con fallback entre años)
    "P208A", "P207",
    # Tipo de seguro (8 binarias)
    "P4191", "P4192", "P4193", "P4194", "P4195", "P4196", "P4197", "P4198",
    # Morbilidad
    "P401",
    "P4021", "P4022", "P4023", "P4024",
    # Utilización
    "P414$01", "P414$13",
]

SUMARIA_BASE_VARS = [
    "CONGLOME", "VIVIENDA", "HOGAR",
    "FACTOR07",
    "MIEPERHO",  # miembros del hogar
    "GASHOG1D", "GASHOG2D",
    "GRU11HD", "GRU14HD",  # alimentos en hogar + alimentos preparados
    "GRU51HD",             # cuidado de la salud (OOP)
    "POBREZA",
]


# -----------------------------------------------------------------------
# Utilidades
# -----------------------------------------------------------------------

def log(msg: str) -> None:
    print(msg, flush=True)


def safe_read(path: Path, usecols: list[str]) -> pd.DataFrame:
    """Lee un .sav SPSS quedándose con las columnas pedidas que existen.

    pyreadstat es estricto con `usecols`; si una columna no existe en
    ese año específico (cambio de nomenclatura), filtramos antes.
    """
    _, meta = pyreadstat.read_sav(str(path), metadataonly=True)
    available = set(meta.column_names)
    pick = [c for c in usecols if c in available]
    df, _ = pyreadstat.read_sav(str(path), usecols=pick)
    # Devolver con todas las columnas pedidas, llenando con NaN las faltantes
    for c in usecols:
        if c not in df.columns:
            df[c] = np.nan
    return df


def asignar_subsistema(row) -> str:
    """Jerarquía mutuamente excluyente; ver docstring del módulo."""
    p = {k: row.get(k, np.nan) for k in
         ["P4191", "P4192", "P4193", "P4194", "P4195",
          "P4196", "P4197", "P4198"]}
    eq1 = lambda v: (v == 1) or (v == 1.0)
    if eq1(p["P4193"]):
        return "EPS"
    if eq1(p["P4191"]):
        return "EsSalud sin EPS"
    if eq1(p["P4195"]):
        return "SIS"
    if eq1(p["P4194"]):
        return "FF.AA./Policial"
    if eq1(p["P4192"]):
        return "Privado"
    if eq1(p["P4196"]):
        return "Universitario"
    if eq1(p["P4197"]):
        return "Escolar privado"
    if eq1(p["P4198"]):
        return "Otro"
    return "Ninguno"


def grupo_etario(edad) -> str:
    if pd.isna(edad):
        return "ND"
    e = float(edad)
    if e < 15:
        return "0-14"
    if e < 30:
        return "15-29"
    if e < 50:
        return "30-49"
    if e < 65:
        return "50-64"
    return "65+"


# Mapeo DOMINIO → región natural (ENAHO codebook estándar INEI)
DOMINIO_REGION = {
    1.0: "Costa Norte",
    2.0: "Costa Centro",
    3.0: "Costa Sur",
    4.0: "Sierra Norte",
    5.0: "Sierra Centro",
    6.0: "Sierra Sur",
    7.0: "Selva",
    8.0: "Lima Metropolitana",
}


def region_natural(dominio) -> str:
    return DOMINIO_REGION.get(float(dominio) if pd.notna(dominio) else None, "ND")


# -----------------------------------------------------------------------
# Carga por año
# -----------------------------------------------------------------------

def load_year(year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carga Módulo 400 y Sumaria del año, deja sólo columnas relevantes."""
    p400, psum = ENAHO_PATHS[year]
    log(f"  · cargando {year} M400: {p400.name}")
    m400 = safe_read(p400, M400_BASE_VARS)
    log(f"  · cargando {year} Sumaria: {psum.name}")
    sum_ = safe_read(psum, SUMARIA_BASE_VARS)
    return m400, sum_


def build_person_panel(m400: pd.DataFrame, sum_: pd.DataFrame) -> pd.DataFrame:
    """Construye panel a nivel persona con subsistema, edad, quintil de
    gasto per cápita y región. Hace inner-join Hogar entre M400 y
    Sumaria por CONGLOME/VIVIENDA/HOGAR."""
    m400 = m400.copy()
    m400["subsistema"] = m400.apply(asignar_subsistema, axis=1)
    m400["grupo_etario"] = m400["P208A"].apply(grupo_etario)
    m400["region"] = m400["DOMINIO"].apply(region_natural)

    # Merge con Sumaria del hogar
    sum_ = sum_.copy()
    keys = ["CONGLOME", "VIVIENDA", "HOGAR"]
    for k in keys:
        m400[k] = m400[k].astype(str)
        sum_[k] = sum_[k].astype(str)
    panel = m400.merge(
        sum_[keys + ["FACTOR07", "MIEPERHO", "GASHOG1D",
                     "GRU11HD", "GRU14HD", "GRU51HD", "POBREZA"]]
        .rename(columns={"FACTOR07": "FACTOR07_hog"}),
        on=keys, how="left", suffixes=("", "_sum")
    )

    # Gasto per cápita anual del hogar
    panel["gpc_anual"] = panel["GASHOG1D"] / panel["MIEPERHO"].replace(0, np.nan)

    # Quintil de gasto per cápita (ponderado por FACTOR07 personas)
    # Usamos pd.qcut con quantile de gpc_anual ponderado de manera aproximada
    # con factor expansión a nivel persona.
    valid = panel["gpc_anual"].dropna()
    if len(valid) > 0:
        # Quintiles no ponderados como aproximación rápida
        try:
            panel["quintil"] = pd.qcut(
                panel["gpc_anual"], 5,
                labels=["Q1", "Q2", "Q3", "Q4", "Q5"],
                duplicates="drop",
            )
        except Exception:
            panel["quintil"] = pd.NA
    else:
        panel["quintil"] = pd.NA

    # No asegurado
    panel["no_asegurado"] = (panel["subsistema"] == "Ninguno").astype(int)
    # Cronicidad
    panel["cronico"] = (panel["P401"] == 1).astype(int)
    # Morbilidad aguda 4 sem
    agudo = (
        (panel["P4021"] == 1) | (panel["P4022"] == 1) |
        (panel["P4023"] == 1) | (panel["P4024"] == 1)
    )
    panel["agudo_4sem"] = agudo.astype(int)
    panel["morbilidad_cualquiera"] = (
        (panel["cronico"] == 1) | (panel["agudo_4sem"] == 1)
    ).astype(int)

    # Utilización
    panel["uso_ambulatorio"] = (panel["P414$01"] == 1).astype(int)
    panel["uso_hospitalario"] = (panel["P414$13"] == 1).astype(int)

    # Asegurar FACTOR07 numérico
    panel["FACTOR07"] = pd.to_numeric(panel["FACTOR07"], errors="coerce").fillna(0)

    return panel


# -----------------------------------------------------------------------
# DATO 1 — Composición EPS vs EsSalud sin EPS (2024)
# -----------------------------------------------------------------------

def tabla_1_composicion_eps_essalud(years: list[int]) -> pd.DataFrame:
    log("Dato 1: composición sociodemográfica por subsistema (2024)…")
    year = years[-1]  # más reciente
    m400, sum_ = load_year(year)
    panel = build_person_panel(m400, sum_)

    # Universo: personas afiliadas a EPS, EsSalud sin EPS, o SIS
    # (mostraremos las 3 para comparar)
    focus = panel[panel["subsistema"].isin(["EPS", "EsSalud sin EPS", "SIS"])].copy()
    rows = []
    for sub, g in focus.groupby("subsistema", observed=True):
        w = g["FACTOR07"]
        tot = w.sum()
        if tot == 0:
            continue
        edad_media = (g["P208A"] * w).sum() / tot
        pct_65mas = (g["FACTOR07"][g["P208A"] >= 65].sum()) / tot * 100
        pct_cronico = (w * g["cronico"]).sum() / tot * 100
        # Quintil 1 y 5
        pct_q1 = (w[g["quintil"] == "Q1"].sum()) / tot * 100
        pct_q5 = (w[g["quintil"] == "Q5"].sum()) / tot * 100
        rows.append({
            "subsistema": sub,
            "n_personas_pond": int(tot),
            "edad_media": round(edad_media, 2),
            "pct_65mas": round(pct_65mas, 2),
            "pct_cronicos": round(pct_cronico, 2),
            "pct_quintil1": round(pct_q1, 2),
            "pct_quintil5": round(pct_q5, 2),
        })
    df = pd.DataFrame(rows)
    return df


# -----------------------------------------------------------------------
# DATO 2 — No asegurados ENAHO 2015-2024
# -----------------------------------------------------------------------

def tabla_2_no_asegurados(years: list[int]) -> pd.DataFrame:
    log("Dato 2: no asegurados serie 2015-2024…")
    rows = []
    for y in years:
        m400, sum_ = load_year(y)
        panel = build_person_panel(m400, sum_)
        w = panel["FACTOR07"]
        tot = w.sum()
        if tot == 0:
            continue
        pct_total = (w * panel["no_asegurado"]).sum() / tot * 100
        # por quintil
        by_q = {}
        for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
            mask = panel["quintil"] == q
            wq = w[mask].sum()
            if wq > 0:
                by_q[f"pct_no_aseg_{q}"] = round(
                    (w[mask] * panel["no_asegurado"][mask]).sum() / wq * 100, 2
                )
            else:
                by_q[f"pct_no_aseg_{q}"] = np.nan
        # por región (top-line)
        by_reg = {}
        for reg in ["Costa Norte", "Costa Centro", "Costa Sur",
                    "Sierra Norte", "Sierra Centro", "Sierra Sur",
                    "Selva", "Lima Metropolitana"]:
            mask = panel["region"] == reg
            wr = w[mask].sum()
            if wr > 0:
                by_reg[f"pct_no_aseg_{reg}"] = round(
                    (w[mask] * panel["no_asegurado"][mask]).sum() / wr * 100, 2
                )
        # por grupo etario
        by_age = {}
        for g in ["0-14", "15-29", "30-49", "50-64", "65+"]:
            mask = panel["grupo_etario"] == g
            wa = w[mask].sum()
            if wa > 0:
                by_age[f"pct_no_aseg_{g}"] = round(
                    (w[mask] * panel["no_asegurado"][mask]).sum() / wa * 100, 2
                )
        row = {"anio": y, "pct_no_aseg_total": round(pct_total, 2)}
        row.update(by_q)
        row.update(by_age)
        row.update(by_reg)
        rows.append(row)
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------
# DATO 3 — Gasto catastrófico por subsistema (agregado serie completa)
# -----------------------------------------------------------------------

def tabla_3_gasto_catastrofico(years: list[int]) -> pd.DataFrame:
    log("Dato 3: gasto catastrófico por subsistema…")
    # Acumular hogares a lo largo de la serie y reportar por subsistema
    # del JEFE de hogar (primer miembro del hogar).
    pieces = []
    for y in years:
        m400, sum_ = load_year(y)
        # Identificar subsistema del jefe (CODPERSO==1)
        m400["CODPERSO"] = pd.to_numeric(m400["CODPERSO"], errors="coerce")
        jefe = m400[m400["CODPERSO"] == 1].copy()
        jefe["subsistema_jefe"] = jefe.apply(asignar_subsistema, axis=1)
        keys = ["CONGLOME", "VIVIENDA", "HOGAR"]
        for k in keys:
            jefe[k] = jefe[k].astype(str)
            sum_[k] = sum_[k].astype(str)
        hog = sum_.merge(jefe[keys + ["subsistema_jefe"]], on=keys, how="left")
        # Capacidad de pago = gasto no alimentario monetario
        hog["gasto_no_alim"] = (
            hog["GASHOG1D"].fillna(0)
            - hog["GRU11HD"].fillna(0)
            - hog["GRU14HD"].fillna(0)
        )
        hog["gasto_oop"] = hog["GRU51HD"].fillna(0)
        hog["ratio"] = np.where(
            hog["gasto_no_alim"] > 0,
            hog["gasto_oop"] / hog["gasto_no_alim"],
            np.nan,
        )
        hog["cat_30"] = (hog["ratio"] > 0.30).astype(int)
        hog["cat_40"] = (hog["ratio"] > 0.40).astype(int)
        hog["anio"] = y
        hog["FACTOR07"] = pd.to_numeric(hog["FACTOR07"], errors="coerce").fillna(0)
        pieces.append(hog[["anio", "subsistema_jefe", "FACTOR07",
                           "gasto_oop", "gasto_no_alim", "ratio",
                           "cat_30", "cat_40"]])
    full = pd.concat(pieces, ignore_index=True)

    # Resumen por subsistema (agregado de toda la serie, ponderado)
    rows = []
    for sub, g in full.groupby("subsistema_jefe", observed=True, dropna=True):
        w = g["FACTOR07"]
        tot = w.sum()
        if tot == 0:
            continue
        # Excluir hogares con ratio NaN
        valid = g.dropna(subset=["ratio"])
        wv = valid["FACTOR07"]
        wvt = wv.sum()
        inc30 = (wv * valid["cat_30"]).sum() / wvt * 100 if wvt > 0 else np.nan
        inc40 = (wv * valid["cat_40"]).sum() / wvt * 100 if wvt > 0 else np.nan
        # Magnitud media del gasto OOP (entre hogares con gasto > 0)
        with_oop = g[g["gasto_oop"] > 0]
        wo = with_oop["FACTOR07"]
        if wo.sum() > 0:
            gasto_medio = (wo * with_oop["gasto_oop"]).sum() / wo.sum()
        else:
            gasto_medio = np.nan
        rows.append({
            "subsistema_jefe": sub,
            "n_hogares_pond": int(tot),
            "incidencia_cat_30pct": round(inc30, 2) if pd.notna(inc30) else None,
            "incidencia_cat_40pct": round(inc40, 2) if pd.notna(inc40) else None,
            "gasto_oop_medio_S": round(gasto_medio, 2) if pd.notna(gasto_medio) else None,
        })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------
# DATO 4 — Tasas de uso por subsistema controlando por morbilidad
# -----------------------------------------------------------------------

def tabla_4_tasas_uso(years: list[int]) -> pd.DataFrame:
    log("Dato 4: tasas de uso por subsistema, condicional a morbilidad (2024)…")
    year = years[-1]
    m400, sum_ = load_year(year)
    panel = build_person_panel(m400, sum_)
    # Universo: personas con morbilidad reportada
    morb = panel[panel["morbilidad_cualquiera"] == 1].copy()
    rows = []
    for sub, g in morb.groupby("subsistema", observed=True):
        w = g["FACTOR07"]
        tot = w.sum()
        if tot == 0:
            continue
        amb = (w * g["uso_ambulatorio"]).sum() / tot * 100
        hosp = (w * g["uso_hospitalario"]).sum() / tot * 100
        rows.append({
            "subsistema": sub,
            "n_personas_con_morbilidad_pond": int(tot),
            "tasa_uso_ambulatorio_pct": round(amb, 2),
            "tasa_uso_hospitalario_pct": round(hosp, 2),
        })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------
# Sanity checks
# -----------------------------------------------------------------------

def sanity(tabla1, tabla2, tabla3, tabla4) -> list[str]:
    warns: list[str] = []
    # Tabla 2: % no asegurados nacional debe estar entre 5% y 40% por año
    if "pct_no_aseg_total" in tabla2.columns:
        bad = tabla2[(tabla2["pct_no_aseg_total"] < 5) |
                     (tabla2["pct_no_aseg_total"] > 40)]
        if len(bad) > 0:
            warns.append(
                f"SANITY: pct_no_aseg_total fuera de [5,40]% en años "
                f"{list(bad['anio'])}"
            )
    # Tabla 3: incidencia cat 30% debe ser positiva y razonable (<25%)
    for _, r in tabla3.iterrows():
        v = r.get("incidencia_cat_30pct")
        if v is None or (pd.notna(v) and (v < 0 or v > 25)):
            warns.append(
                f"SANITY: incidencia_cat_30pct sospechosa en "
                f"{r['subsistema_jefe']}: {v}"
            )
    # Tabla 4: tasas de uso deben ser > 0
    for _, r in tabla4.iterrows():
        if r["tasa_uso_ambulatorio_pct"] <= 0:
            warns.append(
                f"SANITY: tasa ambulatoria <= 0 en {r['subsistema']}"
            )
    return warns


# -----------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------

def main() -> int:
    years = sorted(ENAHO_PATHS.keys())
    log(f"Años ENAHO disponibles: {years}")
    log("Año 2014: MISSING (gap conocido; no descargado en repo).")

    # Dato 1
    t1 = tabla_1_composicion_eps_essalud(years)
    t1.to_csv(OUT_DIR / "composicion_eps_essalud.csv", index=False, encoding="utf-8")
    log(f"  → composicion_eps_essalud.csv ({t1.shape[0]} filas)")
    log(t1.to_string(index=False))

    # Dato 2
    t2 = tabla_2_no_asegurados(years)
    t2.to_csv(OUT_DIR / "no_asegurados_2015_2024.csv", index=False, encoding="utf-8")
    log(f"  → no_asegurados_2015_2024.csv ({t2.shape[0]} filas)")
    log(t2[["anio", "pct_no_aseg_total"]].to_string(index=False))

    # Dato 3
    t3 = tabla_3_gasto_catastrofico(years)
    t3.to_csv(OUT_DIR / "gasto_catastrofico_subsistema.csv", index=False, encoding="utf-8")
    log(f"  → gasto_catastrofico_subsistema.csv ({t3.shape[0]} filas)")
    log(t3.to_string(index=False))

    # Dato 4
    t4 = tabla_4_tasas_uso(years)
    t4.to_csv(OUT_DIR / "tasas_uso_subsistema.csv", index=False, encoding="utf-8")
    log(f"  → tasas_uso_subsistema.csv ({t4.shape[0]} filas)")
    log(t4.to_string(index=False))

    # Sanity
    warns = sanity(t1, t2, t3, t4)
    if warns:
        log("\n=== SANITY WARNINGS ===")
        for w in warns:
            log(f"  · {w}")
    else:
        log("\n=== Sanity OK: ninguna assertion disparó warning ===")

    log("\nFin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
