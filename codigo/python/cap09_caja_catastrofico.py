"""
Replicación Wagstaff–O'Donnell con microdatos ENAHO 2004–2024.
Construye la Caja 9.1: serie anual nacional de H, MPG y ΔP con tres
umbrales canónicos; desagregaciones por quintil de gasto pc, por dominio
geográfico (8 dominios INEI) y por subsistema de aseguramiento
(2015–2024); CI del OOP 2024.

Fuente: INEI, Encuesta Nacional de Hogares (ENAHO), 2004-2024.
Módulos por año: Sumaria (gasto agregado), 100 (Vivienda), 400 (Salud).
Peso: FACTOR07 × MIEPERHO (peso poblacional; convención INEI para
incidencia a nivel personas).

Mapeo de variables de gasto en salud:
    Archivo legacy `Sumaria-AAAA.sav` para todos los años (2004-2024).
    GRU51HD = Salud OOP (uniformemente). El archivo `Sumaria-AAAA-12g.sav`
    reorganiza a 12-grupos (GRU61HD = Salud), pero el legacy retiene el
    esquema de 5-grupos siempre, y 2017-12 además carece de LINEA/POBREZA.

Mapeo de subsistemas (jerarquía Caja 7.1):
    EsSalud (P4191) > SIS (P4195) > FFAA-PNP (P4194)
                                   > Privado (P4192 OR P4193 OR P4197)
                                   > Ninguno (sin afiliación reportada)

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

from config import DATA_DIR, OUT_DIR

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)

# ============================================================
# CONFIG
# ============================================================

ENAHO_ROOT = DATA_DIR / "cap04" / "enaho-raw"

YEARS = list(range(2004, 2025))
YEARS_AFILIACION = list(range(2015, 2025))
ANCLA = 2024

# Umbrales canónicos: (proporción, base_col)
UMBRALES = [
    (0.10, "gasto_total"),
    (0.25, "gasto_total"),
    (0.10, "gasto_no_alimentario"),
]

DOMINIOS_INEI = {
    1: "Costa Norte", 2: "Costa Centro", 3: "Costa Sur",
    4: "Sierra Norte", 5: "Sierra Centro", 6: "Sierra Sur",
    7: "Selva", 8: "Lima Metropolitana",
}

# Jerarquía Caja 7.1
SUBSISTEMA_ORDEN = ["EsSalud", "SIS", "FFAA-PNP", "Privado", "Ninguno"]
VAR_AFIL = {
    "EsSalud":  "P4191",
    "Privado1": "P4192",
    "Privado2": "P4193",
    "FFAA-PNP": "P4194",
    "SIS":      "P4195",
    "Privado3": "P4197",
}

MERGE_KEYS = ["CONGLOME", "VIVIENDA", "HOGAR"]


# ============================================================
# CARGA
# ============================================================

def find_sav(year: int, module) -> Path | None:
    """Localiza .sav para (year, module). Para Sumaria prefiere el archivo
    legacy (Sumaria-AAAA.sav, sin sufijo -12g/-12) porque mantiene la
    estructura de 5-grupos uniformemente: GRU51HD = Salud OOP a lo largo
    de toda la serie 2004-2024. El archivo -12g introduce la
    reorganización a 12 grupos (GRU61HD = Salud) pero el legacy retiene
    siempre el 5-grupos y además 2017-12 carece de LINEA/POBREZA."""
    year_dir = ENAHO_ROOT / str(year)
    if not year_dir.exists():
        return None

    candidates: list[Path] = []
    for path in year_dir.rglob("*.sav"):
        nl = path.name.lower()
        if module == 100 and nl == f"enaho01-{year}-100.sav":
            candidates.append(path)
        elif module == 400 and nl == f"enaho01a-{year}-400.sav":
            candidates.append(path)
        elif module == "sumaria" and "sumaria" in nl and str(year) in nl and "deflact" not in nl:
            candidates.append(path)

    if not candidates:
        return None
    if module == "sumaria":
        # Preferir archivo legacy (sin -12g ni -12)
        legacy = [p for p in candidates if "-12g" not in p.name.lower() and "-12." not in p.name.lower()]
        if legacy:
            return legacy[0]
    return candidates[0]


def load_module(year: int, module) -> pd.DataFrame:
    path = find_sav(year, module)
    if path is None:
        raise FileNotFoundError(f"No .sav para year={year} module={module}")
    df, _meta = pyreadstat.read_sav(str(path))
    df.columns = [c.upper() for c in df.columns]
    return df


def oop_col_name(year: int) -> str:
    # Usar siempre el archivo legacy Sumaria-AAAA.sav (preferido por find_sav),
    # que mantiene la estructura de 5-grupos uniformemente con GRU51HD = Salud
    # OOP a lo largo de toda la serie 2004-2024.
    return "GRU51HD"


# ============================================================
# AFILIACION (subsistema principal por hogar)
# ============================================================

def assign_subsistema_hogar(m400: pd.DataFrame) -> pd.DataFrame:
    """Asigna subsistema 'principal' por hogar con jerarquía
    EsSalud > SIS > FFAA-PNP > Privado > Ninguno."""
    # Detectar columnas disponibles (algunas pueden faltar en años intermedios)
    cols_disp = {k: v for k, v in VAR_AFIL.items() if v in m400.columns}
    if not cols_disp:
        # Devolver vacío
        return pd.DataFrame(columns=MERGE_KEYS + ["subsistema"])

    flags = m400[MERGE_KEYS].copy()
    for nombre, col in cols_disp.items():
        flags[nombre] = (pd.to_numeric(m400[col], errors="coerce") == 1).astype(int)

    # Privado = OR de Privado1/Privado2/Privado3
    priv_cols = [c for c in ("Privado1", "Privado2", "Privado3") if c in flags.columns]
    flags["Privado"] = flags[priv_cols].max(axis=1) if priv_cols else 0
    for c in ("Privado1", "Privado2", "Privado3"):
        if c in flags.columns:
            flags.drop(columns=c, inplace=True)

    # Agregar a nivel hogar: cualquier miembro afiliado → hogar afiliado
    cols_sub = [c for c in SUBSISTEMA_ORDEN if c in flags.columns and c != "Ninguno"]
    if not cols_sub:
        return pd.DataFrame(columns=MERGE_KEYS + ["subsistema"])
    agg = flags.groupby(MERGE_KEYS, as_index=False)[cols_sub].max()

    def asignar(row):
        for s in ("EsSalud", "SIS", "FFAA-PNP", "Privado"):
            if s in row.index and row[s] == 1:
                return s
        return "Ninguno"

    agg["subsistema"] = agg.apply(asignar, axis=1)
    return agg[MERGE_KEYS + ["subsistema"]]


# ============================================================
# INTEGRACION POR AÑO
# ============================================================

def integrate_year(year: int) -> pd.DataFrame:
    """Devuelve DataFrame hogar con columnas estándar para los cálculos."""
    sum_df = load_module(year, "sumaria")
    m100 = load_module(year, 100)
    m400 = load_module(year, 400)

    # Forzar keys de merge como string para evitar mismatches numéricos/string
    for df in (sum_df, m100, m400):
        for k in MERGE_KEYS:
            if k in df.columns:
                df[k] = df[k].astype(str).str.strip()

    oop_col = oop_col_name(year)
    needed_sum = {"GASHOG2D", "MIEPERHO", "FACTOR07", "LINEA", "GRU11HD", oop_col}
    missing = needed_sum - set(sum_df.columns)
    if missing:
        raise RuntimeError(f"Año {year}: Sumaria sin columnas {missing}")

    s = sum_df[list(MERGE_KEYS) + [
        "GASHOG2D", "MIEPERHO", "FACTOR07", "LINEA", "GRU11HD", oop_col
    ]].copy()
    s.rename(columns={
        "GASHOG2D": "gasto_total",
        "MIEPERHO": "miembros",
        "FACTOR07": "factor_hogar",
        "LINEA": "linea_pobreza_pc",
        "GRU11HD": "gasto_alim",
        oop_col: "gasto_oop_salud",
    }, inplace=True)
    # Coerción numérica
    for c in ("gasto_total", "miembros", "factor_hogar", "linea_pobreza_pc",
              "gasto_alim", "gasto_oop_salud"):
        s[c] = pd.to_numeric(s[c], errors="coerce")
    s["gasto_oop_salud"] = s["gasto_oop_salud"].fillna(0.0)
    s["gasto_alim"] = s["gasto_alim"].fillna(0.0)
    s["gasto_no_alimentario"] = (s["gasto_total"] - s["gasto_alim"]).clip(lower=0)
    s["gasto_per_capita"] = s["gasto_total"] / s["miembros"]
    # LINEA en Sumaria es per cápita MENSUAL; anualizar para comparar con
    # gasto_per_capita anual.
    s["linea_pobreza_pc_anual"] = s["linea_pobreza_pc"] * 12
    s["pobre_pre"] = (s["gasto_per_capita"] < s["linea_pobreza_pc_anual"]).astype(int)
    s["peso"] = s["factor_hogar"] * s["miembros"]   # peso poblacional

    # M100 → dominio
    if "DOMINIO" in m100.columns:
        d = m100[MERGE_KEYS + ["DOMINIO"]].copy()
        d["DOMINIO"] = pd.to_numeric(d["DOMINIO"], errors="coerce").astype("Int64")
        d.rename(columns={"DOMINIO": "dominio"}, inplace=True)
        s = s.merge(d, on=MERGE_KEYS, how="left")
    else:
        s["dominio"] = pd.NA

    # M400 → subsistema (solo años de YEARS_AFILIACION)
    if year in YEARS_AFILIACION:
        sub = assign_subsistema_hogar(m400)
        if not sub.empty:
            s = s.merge(sub, on=MERGE_KEYS, how="left")
            s["subsistema"] = s["subsistema"].fillna("Ninguno")
    return s


# ============================================================
# MÉTRICAS
# ============================================================

def w_mean(x: pd.Series, w: pd.Series) -> float:
    mask = w.notna() & x.notna() & np.isfinite(x)
    if mask.sum() == 0 or w[mask].sum() == 0:
        return float("nan")
    return float(np.average(x[mask], weights=w[mask]))


def calc_H(df: pd.DataFrame, threshold: float, base_col: str) -> float:
    ratio = df["gasto_oop_salud"] / df[base_col]
    E = (ratio >= threshold).astype(int)
    return w_mean(E, df["peso"])


def calc_MPG(df: pd.DataFrame, threshold: float, base_col: str) -> float:
    ratio = df["gasto_oop_salud"] / df[base_col]
    overshoot = (ratio - threshold).clip(lower=0)
    return w_mean(overshoot, df["peso"])


def calc_delta_P(df: pd.DataFrame) -> float:
    p_pre = w_mean(df["pobre_pre"].astype(float), df["peso"])
    gasto_post_pc = (df["gasto_total"] - df["gasto_oop_salud"]) / df["miembros"]
    pobre_post = (gasto_post_pc < df["linea_pobreza_pc_anual"]).astype(int)
    p_post = w_mean(pobre_post.astype(float), df["peso"])
    return float(p_post - p_pre)


def calc_CI(df: pd.DataFrame, ranking_col: str, target_col: str) -> float:
    """CI ponderado: 2 cov_w(target, R) / mean_w(target),
    con R rango fraccional acumulado ponderado."""
    sub = df[[ranking_col, target_col, "peso"]].dropna()
    if len(sub) == 0:
        return float("nan")
    sub = sub.sort_values(ranking_col).reset_index(drop=True)
    w = sub["peso"].to_numpy(dtype=float)
    y = sub[target_col].to_numpy(dtype=float)
    cum_w = np.cumsum(w); total_w = cum_w[-1]
    R = (cum_w - 0.5 * w) / total_w
    mean_y = np.average(y, weights=w)
    if mean_y == 0:
        return float("nan")
    mean_R = np.average(R, weights=w)
    cov = np.average((y - mean_y) * (R - mean_R), weights=w)
    return float(2 * cov / mean_y)


def assign_quintile(df: pd.DataFrame, var: str = "gasto_per_capita") -> pd.Series:
    """Asigna quintil 1..5 ponderado por peso poblacional."""
    sub = df[[var, "peso"]].copy()
    sub = sub.sort_values(var, kind="mergesort").reset_index()
    w = sub["peso"].to_numpy(dtype=float)
    cum = np.cumsum(w); total = cum[-1]
    breaks = total * np.array([0.2, 0.4, 0.6, 0.8])
    q = np.searchsorted(breaks, cum, side="left") + 1   # 1..5
    sub["quintil"] = q
    return sub.set_index("index")["quintil"]


# ============================================================
# PIPELINE
# ============================================================

def run() -> dict:
    serie_anual: list[dict] = []
    por_quintil: list[dict] = []
    por_dominio: list[dict] = []
    por_subsistema: list[dict] = []
    ci_oop_ancla: dict | None = None
    procesados: list[int] = []
    fallidos: list[tuple[int, str]] = []
    n_hogares_por_anio: dict[int, int] = {}

    for year in YEARS:
        try:
            df = integrate_year(year)
        except Exception as e:
            fallidos.append((year, str(e)))
            print(f"[FAIL {year}] {e}", file=sys.stderr)
            continue
        # Quintil de gasto pc ponderado
        df["quintil"] = assign_quintile(df)
        procesados.append(year)
        n_hogares_por_anio[year] = int(df["factor_hogar"].sum())

        # ---- Serie anual nacional ----
        row = {"año": year, "n_hogares_expandido": int(df["factor_hogar"].sum())}
        for thr, base in UMBRALES:
            key = f"{int(thr*100)}_{base}"
            row[f"H_{key}"] = calc_H(df, thr, base)
            row[f"MPG_{key}"] = calc_MPG(df, thr, base)
        row["delta_P"] = calc_delta_P(df)
        serie_anual.append(row)

        # ---- Por quintil ----
        for q in range(1, 6):
            df_q = df[df["quintil"] == q]
            if len(df_q) == 0:
                continue
            row_q = {"año": year, "quintil": q,
                     "n_hogares_expandido": int(df_q["factor_hogar"].sum())}
            for thr, base in UMBRALES:
                key = f"{int(thr*100)}_{base}"
                row_q[f"H_{key}"] = calc_H(df_q, thr, base)
                row_q[f"MPG_{key}"] = calc_MPG(df_q, thr, base)
            row_q["delta_P"] = calc_delta_P(df_q)
            por_quintil.append(row_q)

        # ---- Por dominio (8 categorías INEI) ----
        for d, lbl in DOMINIOS_INEI.items():
            df_d = df[df["dominio"] == d]
            if len(df_d) == 0:
                continue
            por_dominio.append({
                "año": year, "dominio": d, "dominio_label": lbl,
                "H_10_gasto_total": calc_H(df_d, 0.10, "gasto_total"),
                "MPG_10_gasto_total": calc_MPG(df_d, 0.10, "gasto_total"),
                "delta_P": calc_delta_P(df_d),
                "n_hogares_expandido": int(df_d["factor_hogar"].sum()),
            })

        # ---- Por subsistema (2015–2024) ----
        if year in YEARS_AFILIACION and "subsistema" in df.columns:
            for s in SUBSISTEMA_ORDEN:
                df_s = df[df["subsistema"] == s]
                if len(df_s) == 0:
                    continue
                por_subsistema.append({
                    "año": year, "subsistema": s,
                    "H_10_gasto_total": calc_H(df_s, 0.10, "gasto_total"),
                    "MPG_10_gasto_total": calc_MPG(df_s, 0.10, "gasto_total"),
                    "delta_P": calc_delta_P(df_s),
                    "n_hogares_expandido": int(df_s["factor_hogar"].sum()),
                })

        # ---- CI OOP año ancla ----
        if year == ANCLA:
            ci_oop_ancla = {
                "año": ANCLA,
                "CI_OOP_ordenado_por_gasto_pc": calc_CI(df, "gasto_per_capita", "gasto_oop_salud"),
                "n_hogares_expandido": int(df["factor_hogar"].sum()),
            }

        print(f"[OK   {year}] hogares={len(df):>6d}  poblacion~{int(df['peso'].sum()):>9d}  "
              f"H10={row['H_10_gasto_total']:.4f}  MPG10={row['MPG_10_gasto_total']:.4f}  "
              f"dP={row['delta_P']:.4f}")

    # Outputs CSV/JSON
    pd.DataFrame(serie_anual).to_csv(OUT_DIR / "caja_9_1_serie_anual.csv", index=False)
    pd.DataFrame(por_quintil).to_csv(OUT_DIR / "caja_9_1_por_quintil.csv", index=False)
    pd.DataFrame(por_dominio).to_csv(OUT_DIR / "caja_9_1_por_dominio.csv", index=False)
    pd.DataFrame(por_subsistema).to_csv(OUT_DIR / "caja_9_1_por_subsistema.csv", index=False)
    with open(OUT_DIR / "caja_9_1_ci_oop_2024.json", "w", encoding="utf-8") as f:
        json.dump(ci_oop_ancla, f, indent=2, ensure_ascii=False)

    return {
        "procesados": procesados, "fallidos": fallidos,
        "serie_anual": serie_anual, "por_quintil": por_quintil,
        "por_dominio": por_dominio, "por_subsistema": por_subsistema,
        "ci_oop_ancla": ci_oop_ancla, "n_hogares_por_anio": n_hogares_por_anio,
    }


# ============================================================
# REPORTE .MD
# ============================================================


def main() -> int:
    print(f"[run] ENAHO_ROOT = {ENAHO_ROOT}")
    print(f"[run] OUT_DIR = {OUT_DIR.resolve()}")
    rep = run()
    print(f"\n[done] procesados={len(rep['procesados'])} fallidos={len(rep['fallidos'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
