#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
cap07_caja_enaho.py
===================

Tabulación ENAHO 2024 de cobertura formal vs. uso efectivo por
subsistema del sistema de salud peruano. Insumo para la Caja 7.1
del Cap. 7 del libro "Economía de la salud".

Estrategia
----------
- Corte transversal único: ENAHO 2024 (último año disponible;
  el Cap. 6 ya cubre la serie 2015-2024 con jerarquía de 9
  categorías y descomposición a 3 brazos contributivos).
- Jerarquía mutuamente excluyente de 6 categorías (top-down),
  distinta a la del Cap. 6 — aquí Sanidades FFAA-PNP es
  prioridad máxima por su carácter institucional exclusivo
  (los uniformados activos no eligen subsistema):
    1. Sanidades FFAA-PNP   → P4194 == 1
    2. EPS                  → P4193 == 1 y P4194 ≠ 1
    3. EsSalud sin EPS      → P4191 == 1 y P4193 ≠ 1 y P4194 ≠ 1
    4. SIS                  → P4195 == 1 y P4191 ≠ 1 y P4193 ≠ 1 y P4194 ≠ 1
    5. Privado puro / Otros → P4192/P4196/P4197/P4198 == 1 y (1-4 ≠ 1)
    6. No afiliado          → todas == 2 o NaN
- Medidas:
    A. Afiliación formal: % de la población total cubierta por
       cada subsistema según la jerarquía (suma = 100%).
    B. Uso efectivo en últimos 12 meses: % de afiliados a cada
       subsistema que recibieron al menos una atención de
       salud, definida como P414$01 (consulta últimas 4 semanas)
       o P414$13 (hospitalización últimos 12 meses). La unión de
       ambas variables es la aproximación más amplia de "atención
       recibida" disponible en ENAHO sin reducirse a un servicio
       específico.
- Ponderación: FACTOR07 (factor de expansión a nivel persona).

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

from config import DATA_DIR, OUT_DIR

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# -----------------------------------------------------------------------
# Configuración
# -----------------------------------------------------------------------

ENAHO_2024 = (
    DATA_DIR / "cap04" / "enaho-raw" / "2024"
    / "966-Modulo04" / "966-Modulo04" / "Enaho01A-2024-400.sav"
)

OUT_CSV = OUT_DIR / "cobertura_subsistemas_2024.csv"

# Variables que cargamos del Módulo 400
M400_VARS = [
    "FACTOR07",
    # Tipo de seguro (8 binarias 1=Sí / 2=No)
    "P4191",  # EsSalud (incluye EPS)
    "P4192",  # Seguro privado
    "P4193",  # EPS
    "P4194",  # Seguro FF.AA./Policiales
    "P4195",  # SIS
    "P4196",  # Seguro Universitario
    "P4197",  # Seguro Escolar Privado
    "P4198",  # Otro
    # Uso efectivo
    "P414$01",  # Consulta últimas 4 semanas (1=Sí, 2=No)
    "P414$13",  # Hospitalización últimos 12 meses (1=Sí, 2=No)
]

# Orden de las 6 categorías en el CSV de salida
ORDEN_SUBSISTEMAS = [
    "Sanidades FFAA-PNP",
    "EPS",
    "EsSalud sin EPS",
    "SIS",
    "Privado puro / Otros",
    "No afiliado",
]


# -----------------------------------------------------------------------
# Funciones
# -----------------------------------------------------------------------

def log(msg: str) -> None:
    print(msg, flush=True)


def asignar_subsistema_cap07(row) -> str:
    """Jerarquía top-down de 6 categorías. Sanidades FFAA-PNP es
    prioridad máxima (carácter institucional exclusivo)."""
    p = {k: row.get(k, np.nan) for k in
         ["P4191", "P4192", "P4193", "P4194", "P4195",
          "P4196", "P4197", "P4198"]}
    eq1 = lambda v: (v == 1) or (v == 1.0)
    if eq1(p["P4194"]):
        return "Sanidades FFAA-PNP"
    if eq1(p["P4193"]):
        return "EPS"
    if eq1(p["P4191"]):
        return "EsSalud sin EPS"
    if eq1(p["P4195"]):
        return "SIS"
    if eq1(p["P4192"]) or eq1(p["P4196"]) or eq1(p["P4197"]) or eq1(p["P4198"]):
        return "Privado puro / Otros"
    return "No afiliado"


def cargar_m400(path: Path) -> pd.DataFrame:
    """Carga el Módulo 400 ENAHO 2024 con las columnas necesarias."""
    log(f"  · cargando {path.name}")
    df, _ = pyreadstat.read_sav(str(path), usecols=M400_VARS)
    df["FACTOR07"] = pd.to_numeric(df["FACTOR07"], errors="coerce").fillna(0)
    return df


def tabular_cobertura(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula afiliación formal y uso efectivo ponderados por FACTOR07."""
    df = df.copy()
    df["subsistema"] = df.apply(asignar_subsistema_cap07, axis=1)

    # Uso efectivo = consulta 4 sem (P414$01 == 1) OR hospitalización
    # 12 meses (P414$13 == 1). Codificación SPSS: 1=Sí, 2=No.
    consulta = df["P414$01"] == 1
    hosp = df["P414$13"] == 1
    df["uso_efectivo"] = (consulta | hosp).astype(int)

    w_total = df["FACTOR07"].sum()
    log(f"  · FACTOR07 suma total: {w_total:,.0f} personas")

    rows = []
    for sub in ORDEN_SUBSISTEMAS:
        g = df[df["subsistema"] == sub]
        w = g["FACTOR07"]
        pob = w.sum()
        afil_pct = pob / w_total * 100
        # Uso efectivo: % de afiliados al subsistema con atención.
        # Para "No afiliado" se calcula igual (es informativo: parte
        # de los no afiliados también accedió a servicios).
        if pob > 0:
            uso_pct = (w * g["uso_efectivo"]).sum() / pob * 100
        else:
            uso_pct = np.nan
        rows.append({
            "subsistema": sub,
            "afiliacion_pct": round(afil_pct, 2),
            "uso_efectivo_pct": round(uso_pct, 2),
            "poblacion_estimada": int(round(pob)),
        })

    # Fila total
    uso_total_pct = (df["FACTOR07"] * df["uso_efectivo"]).sum() / w_total * 100
    rows.append({
        "subsistema": "TOTAL",
        "afiliacion_pct": round(sum(r["afiliacion_pct"] for r in rows), 2),
        "uso_efectivo_pct": round(uso_total_pct, 2),
        "poblacion_estimada": int(round(w_total)),
    })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------
# Validaciones de plausibilidad
# -----------------------------------------------------------------------

def validar(tabla: pd.DataFrame) -> list[str]:
    """Validaciones blandas (warnings, no abortan)."""
    warns: list[str] = []
    no_total = tabla[tabla["subsistema"] != "TOTAL"]
    suma_afil = no_total["afiliacion_pct"].sum()
    if not (99.5 <= suma_afil <= 100.5):
        warns.append(f"Suma afiliacion_pct = {suma_afil:.2f} fuera de [99.5, 100.5]")

    def get(sub):
        r = tabla[tabla["subsistema"] == sub]
        return r["afiliacion_pct"].iloc[0] if len(r) else None

    sis = get("SIS")
    no_af = get("No afiliado")
    sff = get("Sanidades FFAA-PNP")
    if sis is None or not (50 <= sis <= 70):
        warns.append(f"SIS = {sis}% fuera de [50,70]% (esperado dominante)")
    if no_af is None or not (3 <= no_af <= 15):
        warns.append(f"No afiliado = {no_af}% fuera de [3,15]%")
    if sff is None or not (0.5 <= sff <= 3.5):
        warns.append(f"Sanidades FFAA-PNP = {sff}% fuera de [0.5,3.5]%")

    for _, r in tabla.iterrows():
        if r["subsistema"] != "No afiliado" and r["subsistema"] != "TOTAL":
            uso = r["uso_efectivo_pct"]
            if pd.notna(uso) and not (20 <= uso <= 75):
                warns.append(
                    f"uso_efectivo_pct en {r['subsistema']} = {uso}% "
                    f"fuera de [20,75]%"
                )
    return warns


# -----------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------

def main() -> int:
    log(f"Cap. 7 — Cobertura subsistemas ENAHO 2024 → {OUT_CSV}")
    df = cargar_m400(ENAHO_2024)
    log(f"  · Filas cargadas: {len(df):,}")
    tabla = tabular_cobertura(df)
    tabla.to_csv(OUT_CSV, index=False, encoding="utf-8")
    log(f"\n=== Tabla generada ({tabla.shape[0]} filas) ===")
    log(tabla.to_string(index=False))

    warns = validar(tabla)
    if warns:
        log("\n=== Validaciones de plausibilidad: ALERTAS ===")
        for w in warns:
            log(f"  · {w}")
    else:
        log("\n=== Validaciones de plausibilidad: OK ===")

    log("\nFin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
