"""
Computa las 4 cifras de la Caja 4.1 (Cap. 4) a partir de los
microdatos ENAHO 2015-2024.

Cifras:
1. Afiliación por subsistema (versiones overlap y jerárquica).
2. Gasto OOP per cápita anual por subsistema (jerárquico).
3. Tasa de consulta últimas 4 semanas por subsistema (jerárquico).
4. Gasto OOP como % del ingreso del hogar por quintil de ingreso pc.

Subsistemas (jerarquía SUSALUD): EsSalud > SALUDPOL/FFAA > Privado >
SIS > Sin seguro.

Pesos: FACTOR07 (proyecciones CPV-2007) a nivel hogar, replicado por
persona. Quintiles construidos sobre la población.

Fuente: INEI, Encuesta Nacional de Hogares (ENAHO), 2015-2024.

Código de reproducibilidad de «Economía de la Salud».
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from config import DATA_DIR, OUT_DIR

# ==== CONFIG ====
ENAHO_BASE = DATA_DIR / "cap04" / "enaho-raw"
ANIO_ANCLA = 2024
ANIOS = list(range(2015, 2025))   # 2015..2024
ANIOS_COVID = [2020, 2021]

VAR_M400_AFIL = {
    "essalud":   "P4191",
    "privado":   "P4192",
    "eps":       "P4193",
    "ffaa_pnp":  "P4194",
    "sis":       "P4195",
}
VAR_M400_UTIL = [f"P403{i}" for i in range(1, 10)]   # P4031..P4039

VAR_SUMARIA = {
    "gasto_oop":  "GRU51HD",
    "ingreso":    "INGHOG2D",
    "miembros":   "MIEPERHO",
    "factor":     "FACTOR07",
    "pobreza":    "POBREZA",
}

MERGE_KEYS = ["AÑO", "MES", "CONGLOME", "VIVIENDA", "HOGAR"]

SUBSISTEMAS_ORDEN = ["EsSalud", "SALUDPOL_FFAA", "Privado", "SIS", "Sin_seguro"]


# ==== UTILIDADES ====

def find_sav(year: int, suffix: str) -> Path | None:
    """Localiza .sav por sufijo en el dir de un año con glob recursivo."""
    year_dir = ENAHO_BASE / str(year)
    if not year_dir.exists():
        return None
    candidates = sorted(year_dir.rglob("*.sav"))
    for c in candidates:
        bn = c.name.lower()
        if suffix == "sumaria" and "sumaria" in bn and "12g" not in bn:
            # Excluir variantes -12g (gasto a 12 meses, no canónica)
            return c
        if suffix in ("100", "400"):
            if f"-{suffix}." in bn or f"_{suffix}." in bn or bn.endswith(f"{suffix}.sav"):
                return c
    return None


def load_modulo(year: int, suffix: str) -> pd.DataFrame | None:
    path = find_sav(year, suffix)
    if path is None:
        return None
    df, _ = pyreadstat.read_sav(str(path))
    return df


def asignar_subsistema_jerarquico(row) -> str:
    if row.get(VAR_M400_AFIL["essalud"]) == 1:
        return "EsSalud"
    if row.get(VAR_M400_AFIL["ffaa_pnp"]) == 1:
        return "SALUDPOL_FFAA"
    if row.get(VAR_M400_AFIL["privado"]) == 1 or row.get(VAR_M400_AFIL["eps"]) == 1:
        return "Privado"
    if row.get(VAR_M400_AFIL["sis"]) == 1:
        return "SIS"
    return "Sin_seguro"


def wmean(values, weights):
    """Promedio ponderado con manejo de NaN."""
    s = pd.Series(values)
    w = pd.Series(weights)
    mask = s.notna() & w.notna()
    if mask.sum() == 0:
        return np.nan
    return float((s[mask] * w[mask]).sum() / w[mask].sum())


def wpct(indicator, weights):
    """Porcentaje ponderado (indicator 0/1)."""
    return 100.0 * wmean(indicator, weights)


# ==== CÓMPUTO POR AÑO ====

def computar_year(year: int) -> dict:
    m400 = load_modulo(year, "400")
    sumaria = load_modulo(year, "sumaria")
    if m400 is None or sumaria is None:
        return {"year": year, "error": f"módulos faltantes (m400={m400 is not None}, sumaria={sumaria is not None})"}

    # Verificar variables clave (críticas para el cómputo; POBREZA es
    # referencia, no se usa operacionalmente — no bloquea)
    afil_cols = list(VAR_M400_AFIL.values())
    missing_afil = [c for c in afil_cols if c not in m400.columns]
    if missing_afil:
        return {"year": year, "error": f"M400 faltan variables afil: {missing_afil}"}
    vars_sumaria_criticas = {k: v for k, v in VAR_SUMARIA.items() if k != "pobreza"}
    missing_sum = [c for c in vars_sumaria_criticas.values() if c not in sumaria.columns]
    if missing_sum:
        return {"year": year, "error": f"Sumaria faltan variables: {missing_sum}"}

    # Subsistema jerárquico por persona
    m400 = m400.copy()
    m400["subsistema"] = m400.apply(asignar_subsistema_jerarquico, axis=1)

    # Indicador consulta formal (alguna P403X = 1 entre P4031-P4039)
    util_cols_present = [c for c in VAR_M400_UTIL if c in m400.columns]
    if util_cols_present:
        m400["consulto"] = (m400[util_cols_present].fillna(0).eq(1).any(axis=1)).astype(int)
    else:
        m400["consulto"] = np.nan

    # Asegurar merge keys uniformes (tipo)
    for k in MERGE_KEYS:
        if k in m400.columns:
            m400[k] = pd.to_numeric(m400[k], errors="coerce")
        if k in sumaria.columns:
            sumaria[k] = pd.to_numeric(sumaria[k], errors="coerce")

    # Subset de sumaria; POBREZA es opcional (puede no existir en 2017)
    sum_vars_disponibles = [v for v in VAR_SUMARIA.values() if v in sumaria.columns]
    sum_subset = sumaria[MERGE_KEYS + sum_vars_disponibles].copy()
    df = m400.merge(sum_subset, on=MERGE_KEYS, how="left", suffixes=("", "_sum"))

    df["weight"] = df[VAR_SUMARIA["factor"]]
    df["gasto_oop_pc"] = df[VAR_SUMARIA["gasto_oop"]] / df[VAR_SUMARIA["miembros"]]
    df["ingreso_pc"] = df[VAR_SUMARIA["ingreso"]] / df[VAR_SUMARIA["miembros"]]
    df["oop_pct_ingreso"] = np.where(
        df[VAR_SUMARIA["ingreso"]] > 0,
        100.0 * df[VAR_SUMARIA["gasto_oop"]] / df[VAR_SUMARIA["ingreso"]],
        np.nan,
    )

    # Quintiles poblacionales por ingreso per cápita
    df_q = df.dropna(subset=["ingreso_pc", "weight"]).copy()
    df_q = df_q.sort_values("ingreso_pc").reset_index(drop=True)
    total_w = df_q["weight"].sum()
    df_q["cumw"] = df_q["weight"].cumsum() / total_w
    df_q["quintil"] = pd.cut(
        df_q["cumw"],
        bins=[-0.001, 0.2, 0.4, 0.6, 0.8, 1.001],
        labels=["Q1", "Q2", "Q3", "Q4", "Q5"],
    )
    df = df.merge(df_q[["AÑO", "MES", "CONGLOME", "VIVIENDA", "HOGAR", "quintil"]].drop_duplicates(MERGE_KEYS), on=MERGE_KEYS, how="left")

    # ==== Cifra 1: Afiliación overlap + jerárquica ====
    c1_overlap = {}
    for label, var in VAR_M400_AFIL.items():
        c1_overlap[label] = round(wpct((df[var] == 1).astype(int), df["weight"]), 2)
    c1_overlap["sin_seguro"] = round(wpct((df["subsistema"] == "Sin_seguro").astype(int), df["weight"]), 2)

    c1_jer = {}
    for subs in SUBSISTEMAS_ORDEN:
        c1_jer[subs] = round(wpct((df["subsistema"] == subs).astype(int), df["weight"]), 2)

    # ==== Cifra 2: Gasto OOP per cápita anual por subsistema (jerárquico) ====
    c2 = {}
    for subs in SUBSISTEMAS_ORDEN:
        sub = df[df["subsistema"] == subs]
        c2[subs] = round(wmean(sub["gasto_oop_pc"], sub["weight"]), 2) if len(sub) else None

    # ==== Cifra 3: Tasa consulta últimas 4 semanas por subsistema (jerárquico) ====
    c3 = {}
    for subs in SUBSISTEMAS_ORDEN:
        sub = df[df["subsistema"] == subs]
        c3[subs] = round(wpct(sub["consulto"], sub["weight"]), 2) if len(sub) else None

    # ==== Cifra 4: OOP como % ingreso por quintil ====
    c4 = {}
    for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
        sub = df[df["quintil"] == q]
        c4[q] = round(wmean(sub["oop_pct_ingreso"], sub["weight"]), 2) if len(sub) else None

    return {
        "year": year,
        "is_covid_year": year in ANIOS_COVID,
        "n_personas_muestra": int(len(df)),
        "n_personas_expandido": int(df["weight"].sum()),
        "cifra1_afiliacion_overlap": c1_overlap,
        "cifra1_afiliacion_jerarquica": c1_jer,
        "cifra2_gasto_oop_pc_anual_por_subsistema_soles": c2,
        "cifra3_tasa_consulta_4sem_por_subsistema_pct": c3,
        "cifra4_oop_pct_ingreso_por_quintil": c4,
    }


# ==== MAIN ====

def main():
    resultados = []
    for year in ANIOS:
        print(f"[{year}] procesando...", file=sys.stderr)
        try:
            res = computar_year(year)
            resultados.append(res)
            if "error" in res:
                print(f"[{year}] ERROR: {res['error']}", file=sys.stderr)
            else:
                print(f"[{year}] OK (n_muestra={res['n_personas_muestra']:,})", file=sys.stderr)
        except Exception as e:
            resultados.append({"year": year, "error": f"excepción: {e}"})
            print(f"[{year}] EXCEPCIÓN: {e}", file=sys.stderr)

    output = {
        "metadata": {
            "fuente": "INEI, Encuesta Nacional de Hogares (ENAHO), microdatos 2015-2024",
            "anio_ancla": ANIO_ANCLA,
            "anios_anomalos_covid": ANIOS_COVID,
            "subsistemas_jerarquia": [
                "EsSalud", "SALUDPOL/FFAA", "Privado (EPS y otros)", "SIS", "Sin seguro"
            ],
            "variables_clave_M400": VAR_M400_AFIL,
            "variables_clave_Sumaria": VAR_SUMARIA,
            "definicion_consulta_formal": "alguna P4031..P4039 = 1 (excluye farmacia, domicilio, otro, no buscó)",
            "definicion_gasto_oop": "GRU51HD (Grupo 5 Sumaria: cuidado y conservación de la salud, gasto monetario anual)",
            "factor_expansion": "FACTOR07",
            "quintiles_definicion": "5 quintiles poblacionales por ingreso per cápita del hogar, ponderados por FACTOR07",
        },
        "resultados_por_anio": resultados,
    }

    json_path = OUT_DIR / "cifras_caja_4_1.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    # CSV long
    rows = []
    for r in resultados:
        if "error" in r:
            continue
        y = r["year"]
        for cifra_name, cifra_data in r.items():
            if not isinstance(cifra_data, dict):
                continue
            for key, value in cifra_data.items():
                rows.append({"anio": y, "cifra": cifra_name, "categoria": key, "valor": value})
    pd.DataFrame(rows).to_csv(OUT_DIR / "cifras_caja_4_1.csv", index=False, encoding="utf-8")

    # Resumen ejecutivo al stdout
    print("\n" + "=" * 70)
    print(f"RESUMEN — Año ancla {ANIO_ANCLA}")
    print("=" * 70)
    res_ancla = next((r for r in resultados if r["year"] == ANIO_ANCLA), None)
    if res_ancla and "error" not in res_ancla:
        print(f"N personas muestra: {res_ancla['n_personas_muestra']:,}")
        print(f"N personas expandido: {res_ancla['n_personas_expandido']:,}")
        print("\nAfiliación overlap (% población):")
        for k, v in res_ancla["cifra1_afiliacion_overlap"].items():
            print(f"  {k:18s}: {v:6.2f}%")
        print("\nAfiliación jerárquica (% población, mutex):")
        for k, v in res_ancla["cifra1_afiliacion_jerarquica"].items():
            print(f"  {k:18s}: {v:6.2f}%")
        print("\nGasto OOP per cápita anual por subsistema (S/.):")
        for k, v in res_ancla["cifra2_gasto_oop_pc_anual_por_subsistema_soles"].items():
            print(f"  {k:18s}: S/. {v if v is not None else 'NA':>10}")
        print("\nTasa consulta últimas 4 semanas por subsistema (%):")
        for k, v in res_ancla["cifra3_tasa_consulta_4sem_por_subsistema_pct"].items():
            print(f"  {k:18s}: {v if v is not None else 'NA':>6}%")
        print("\nGasto OOP como % ingreso por quintil:")
        for k, v in res_ancla["cifra4_oop_pct_ingreso_por_quintil"].items():
            print(f"  {k:3s}: {v if v is not None else 'NA':>6}%")
    print("=" * 70)
    print(f"JSON: {json_path}")
    print(f"CSV:  {OUT_DIR / 'cifras_caja_4_1.csv'}")
    print(f"Años procesados OK: {sum(1 for r in resultados if 'error' not in r)} / {len(resultados)}")


if __name__ == "__main__":
    main()
