"""
cap02_caja_endes.py
Replicación de las cinco cifras de la Caja 2.1 del Cap. 2 con
microdatos de la Encuesta Demográfica y de Salud Familiar (ENDES)
2023, INEI:

  1. Prevalencia nacional de desnutrición crónica infantil
     (talla/edad < -2 SD, OMS 2006), niños <5 años, ponderada.
  2. Prevalencia por nivel educativo de la madre.
  3. Prevalencia por área de residencia (urbana / rural).
  4. Brecha en pp entre madres sin nivel y con educación superior.
  5. Brecha en pp entre área urbana y rural.

El script:
  - Descarga los módulos ENDES 2023 desde el portal INEI (si la
    red lo permite). Si la descarga falla (bloqueo de red,
    cambio de URL, etc.) genera los archivos de salida con
    marcadores [DATO PENDIENTE] explicando el motivo y deja al
    usuario ejecutar el script localmente.
  - Calcula las cinco cifras ponderadas por factor de expansión.
  - Valida contra el informe técnico INEI ENDES 2023 (cifra
    nacional ≈ 11% según patrón OMS).

Convenciones de formato (estilo INEI/MEF):
  - Decimales con punto.
  - Miles con coma.
  - Porcentajes con un decimal (10.4%).

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import io
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
from config import DATA_DIR, OUT_DIR
OUTDIR = OUT_DIR
DATA_CACHE = DATA_DIR / "endes2023"

TIMEOUT = 30  # segundos por intento

# -----------------------------------------------------------------------------
# 1. URLs candidatas para los módulos ENDES 2023
# -----------------------------------------------------------------------------
# El sistema INEI publica microdatos en:
#   http://iinei.inei.gob.pe/iinei/srienaho/Descarga/SPSS/<encuesta>-<modulo>.zip
# El código de encuesta para ENDES 2023 es 906 (verificar al ejecutar).
# Módulos relevantes:
#   74  Cuestionario de Salud (incluye antropometría infantil)
#   65  Cuestionario individual (mujer en edad fértil)
#   66  Cuestionario del hogar
#
# Fuentes de respaldo:
#   - https://proyectos.inei.gob.pe/microdatos/  (portal de consulta)
#   - https://www.datosabiertos.gob.pe/         (datos abiertos)

ENCUESTA_CODE = "906"  # ENDES 2023; verificar contra portal si cambia.
URLS_CANDIDATAS = {
    "salud_ninios": [
        f"http://iinei.inei.gob.pe/iinei/srienaho/Descarga/SPSS/{ENCUESTA_CODE}-Modulo74.zip",
    ],
    "individual_mujer": [
        f"http://iinei.inei.gob.pe/iinei/srienaho/Descarga/SPSS/{ENCUESTA_CODE}-Modulo65.zip",
    ],
    "hogar": [
        f"http://iinei.inei.gob.pe/iinei/srienaho/Descarga/SPSS/{ENCUESTA_CODE}-Modulo66.zip",
    ],
}

# Cifra oficial nacional de desnutrición crónica infantil (<5 años, patrón OMS),
# año completo 2023: 11.5%. Fuente: INEI, ENDES 2023 (informe anual, marzo 2024;
# nota de prensa N.º 040-2024). Referencia de validación; tolerancia |Δ| < 1 pp
# (manual de estilo §14.4). El valor que el script computa desde REC44 (~11.2%) es
# cálculo propio y debe quedar dentro de esa tolerancia respecto del oficial.
CIFRA_NACIONAL_OFICIAL_PCT = 11.5   # oficial INEI, ENDES 2023 (año completo)


@dataclass
class ResultadoCaja:
    """Estructura de los cinco resultados a reportar."""
    nacional_pct: float | None = None
    por_educacion: dict[str, float] = field(default_factory=dict)
    por_area: dict[str, float] = field(default_factory=dict)
    brecha_educacion_pp: float | None = None
    brecha_area_pp: float | None = None
    fuente: str = "ENDES 2023, INEI (microdatos)"
    n_total: int | None = None
    n_efectiva: float | None = None  # suma de pesos
    nota: str = ""


# -----------------------------------------------------------------------------
# 2. Descarga
# -----------------------------------------------------------------------------
def descargar_modulo(label: str, urls: list[str]):
    """Busca primero archivos .sav locales en DATA_CACHE,
    luego .zip cacheado, luego intenta descarga remota.
    Devuelve:
      - Path al .sav si existe descomprimido en caché.
      - bytes del .zip si descarga remota o caché .zip es exitosa.
      - None si todo falla."""
    DATA_CACHE.mkdir(parents=True, exist_ok=True)

    # Patrones de nombre de archivo .sav por módulo, según convención INEI
    # ENDES:
    #   REC44   antropometría infantil (HW70 talla/edad, HWIDX, CASEID)
    #   REC0111 datos individuales de la madre (V005, V025, V106, V149)
    patrones_sav = {
        "salud_ninios": ["rec44"],
        "individual_mujer": ["rec0111"],
        "hogar": ["rech"],
    }
    for patron in patrones_sav.get(label, []):
        for sav_path in DATA_CACHE.glob("*.sav"):
            if patron.lower() in sav_path.name.lower():
                print(f"[cache] {label}: usando .sav local {sav_path.name}")
                return sav_path

    cache_file = DATA_CACHE / f"{label}.zip"
    if cache_file.exists():
        print(f"[cache] {label}: usando {cache_file.name}")
        return cache_file.read_bytes()

    for url in urls:
        print(f"[try]   {label}: GET {url}")
        try:
            r = requests.get(url, timeout=TIMEOUT, stream=True)
            if r.status_code == 200:
                content = r.content
                cache_file.write_bytes(content)
                print(f"[ok]    {label}: descargado {len(content)/1024:.0f} KB")
                return content
            print(f"[http {r.status_code}] {label}: {url}")
        except requests.RequestException as e:
            print(f"[err]   {label}: {type(e).__name__}: {e}")
    return None


# -----------------------------------------------------------------------------
# 3. Parsing y cálculo
# -----------------------------------------------------------------------------
def cargar_sav_de_zip(zip_bytes: bytes, sav_pattern: str | None = None) -> pd.DataFrame:
    """Extrae el primer .SAV (o .sav) del zip y lo parsea con
    pyreadstat."""
    import pyreadstat   # import local (dependencia opcional)

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        candidatos = [n for n in zf.namelist() if n.lower().endswith(".sav")]
        if not candidatos:
            raise FileNotFoundError("Ningún .sav en el zip.")
        if sav_pattern:
            candidatos = [n for n in candidatos if sav_pattern.lower() in n.lower()] or candidatos
        target = candidatos[0]
        with zf.open(target) as f:
            tmp = DATA_CACHE / Path(target).name
            tmp.write_bytes(f.read())
        df, _meta = pyreadstat.read_sav(str(tmp))
        return df


def enlazar_antropometria_madre(
    df_antro: pd.DataFrame, df_madre: pd.DataFrame
) -> pd.DataFrame:
    """REC44 (un registro por niño con HWIDX) ⨝ REC0111 (un registro
    por mujer) sobre CASEID. Devuelve un DataFrame con las
    columnas de antropometría más V005, V025, V106/V149.
    """
    cols_madre_keep = ["CASEID"]
    for c in ("V005", "V025", "V106", "V149", "AWFACTT"):
        if c in df_madre.columns:
            cols_madre_keep.append(c)

    # Filtrar a niños con medición válida (HWIDX no nulo).
    df_a = df_antro.copy()
    if "HWIDX" in df_a.columns:
        df_a = df_a[df_a["HWIDX"].notna()]

    merged = df_a.merge(
        df_madre[cols_madre_keep],
        on="CASEID",
        how="left",
        validate="m:1",
    )
    return merged


def calcular_caja(df_ninos: pd.DataFrame) -> ResultadoCaja:
    """Calcula las cinco cifras a partir del dataset de niños <5
    con variables estandarizadas DHS:
      HW70  z-score talla/edad (×100)  → DCI = HW70 < -200
      V005  factor de expansión (÷ 1e6)
      V025  área 1=urbana, 2=rural
      V106 / V149  educación de la madre (categorías DHS).
    Adapta los nombres si la versión INEI difiere.
    """
    res = ResultadoCaja()
    df = df_ninos.copy()

    # Renombres si los nombres difieren entre versiones SPSS.
    cols = {c.lower(): c for c in df.columns}
    def col(*candidatos):
        for c in candidatos:
            if c.lower() in cols:
                return cols[c.lower()]
        return None

    c_hw70 = col("HW70", "HC70")
    c_v005 = col("V005")
    c_v025 = col("V025", "HV025")
    c_v106 = col("V106", "V149", "V133")
    if not all([c_hw70, c_v005, c_v025, c_v106]):
        raise KeyError(
            f"Columnas DHS faltantes (HW70/V005/V025/V106). "
            f"Encontradas: {sorted(df.columns)[:30]}…"
        )

    df = df[df[c_hw70].notna() & (df[c_hw70] < 9000)]
    df["dci"] = (df[c_hw70] < -200).astype(float)
    df["w"] = df[c_v005].astype(float) / 1e6

    # Codificación INEI: V025 1=Urbana 2=Rural
    df["area"] = df[c_v025].map({1: "Urbana", 2: "Rural"}).fillna("Otro")
    # V106: 0=Sin nivel 1=Primaria 2=Secundaria 3=Superior
    df["educ"] = df[c_v106].map({
        0: "Sin nivel", 1: "Primaria", 2: "Secundaria", 3: "Superior"
    }).fillna("No especificado")

    def w_mean(group):
        return float(np.average(group["dci"], weights=group["w"]) * 100)

    res.nacional_pct = w_mean(df)
    res.por_educacion = {k: w_mean(g) for k, g in df.groupby("educ")
                         if k in ("Sin nivel", "Primaria", "Secundaria", "Superior")}
    res.por_area = {k: w_mean(g) for k, g in df.groupby("area")
                    if k in ("Urbana", "Rural")}

    if "Sin nivel" in res.por_educacion and "Superior" in res.por_educacion:
        res.brecha_educacion_pp = res.por_educacion["Sin nivel"] - res.por_educacion["Superior"]
    if "Urbana" in res.por_area and "Rural" in res.por_area:
        res.brecha_area_pp = res.por_area["Rural"] - res.por_area["Urbana"]

    res.n_total = int(len(df))
    res.n_efectiva = float(df["w"].sum())
    return res


# -----------------------------------------------------------------------------
# 4. Salidas (tabla MD + CSV)
# -----------------------------------------------------------------------------
def escribir_outputs(res: ResultadoCaja, modo: str, mensaje_descarga: str = "") -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    md_path = OUTDIR / "caja_endes_tabla.md"
    csv_path = OUTDIR / "caja_endes_datos.csv"

    fmt = lambda x: f"{x:.1f}" if isinstance(x, (float, int)) and x is not None else "n.d."

    md = []
    md.append("# Caja 2.1 — Tabla resumen ENDES 2023")
    md.append("")
    md.append("Desnutrición crónica infantil (talla para la edad < -2 SD, "
              "OMS 2006) en niños menores de 5 años, ponderada por factor "
              "de expansión muestral.")
    md.append("")
    md.append(f"**Fuente:** {res.fuente}.  ")
    if res.n_total:
        md.append(f"**Tamaño de muestra:** n = {res.n_total:,} niños · "
                  f"población expandida ≈ {res.n_efectiva:,.0f}.  ")
    md.append(f"**Modo de generación:** {modo}.  ")
    _cal = res.nacional_pct
    if isinstance(_cal, (int, float)):
        _d = abs(_cal - CIFRA_NACIONAL_OFICIAL_PCT)
        _tol = "dentro de tolerancia" if _d < 1.0 else "FUERA de tolerancia"
        _delta_txt = f"Δ = {_d:.1f} pp ({_tol}, umbral 1 pp)"
    else:
        _delta_txt = "Δ = n.d. (sin cálculo en esta corrida)"
    md.append(f"**Validación.** Desnutrición crónica nacional — calculada (ENDES 2023, "
              f"cálculo propio sobre REC44): {fmt(_cal)}% · referencia oficial INEI "
              f"(ENDES 2023, año completo): {CIFRA_NACIONAL_OFICIAL_PCT:.1f}% · {_delta_txt}.")
    if mensaje_descarga:
        md.append("")
        md.append(f"> {mensaje_descarga}")
    md.append("")
    md.append("## Prevalencia nacional")
    md.append("")
    md.append(f"- **{fmt(res.nacional_pct)}%**")
    md.append("")
    md.append("## Por nivel educativo de la madre")
    md.append("")
    md.append("| Nivel | Prevalencia (%) |")
    md.append("|---|---:|")
    for nivel in ["Sin nivel", "Primaria", "Secundaria", "Superior"]:
        v = res.por_educacion.get(nivel)
        md.append(f"| {nivel} | {fmt(v)} |")
    md.append("")
    md.append("## Por área de residencia")
    md.append("")
    md.append("| Área | Prevalencia (%) |")
    md.append("|---|---:|")
    for area in ["Urbana", "Rural"]:
        v = res.por_area.get(area)
        md.append(f"| {area} | {fmt(v)} |")
    md.append("")
    md.append("## Brechas (puntos porcentuales)")
    md.append("")
    md.append(f"- Sin nivel − Superior: **{fmt(res.brecha_educacion_pp)} pp**")
    md.append(f"- Rural − Urbana: **{fmt(res.brecha_area_pp)} pp**")
    md.append("")
    md.append(f"_Generado por `codigo/python/cap02_caja_endes.py` (repositorio de reproducibilidad)._")
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    rows = [
        ("nacional", "Total", res.nacional_pct),
        *[("educacion", k, v) for k, v in res.por_educacion.items()],
        *[("area", k, v) for k, v in res.por_area.items()],
        ("brecha", "sin_nivel - superior (pp)", res.brecha_educacion_pp),
        ("brecha", "rural - urbana (pp)", res.brecha_area_pp),
    ]
    df_csv = pd.DataFrame(rows, columns=["dimension", "categoria", "valor_pct"])
    df_csv.to_csv(csv_path, index=False, float_format="%.2f")

    print(f"[OK] {md_path.relative_to(ROOT)}")
    print(f"[OK] {csv_path.relative_to(ROOT)}")


# -----------------------------------------------------------------------------
# 5. Driver
# -----------------------------------------------------------------------------
def main() -> int:
    print("=== Cap. 2 — Caja 2.1 ENDES 2023 ===")

    zip_salud = descargar_modulo("salud_ninios", URLS_CANDIDATAS["salud_ninios"])
    if zip_salud is None:
        msg = (
            "**n.d. (descarga ENDES 2023 no completada).** El host "
            "`iinei.inei.gob.pe` no fue alcanzable desde el entorno de "
            "ejecución. URLs probadas: "
            + "; ".join(URLS_CANDIDATAS["salud_ninios"])
            + ". Acción: ejecutar este script localmente con acceso al "
            "portal INEI, o descargar manualmente los módulos del Sistema "
            "INEI (https://proyectos.inei.gob.pe/microdatos/) y dejarlos "
            "en `datos/endes2023/`. El script usa la caché de `datos/` "
            "si existe."
        )
        print(f"[FALLBACK] {msg}")
        escribir_outputs(ResultadoCaja(nota=msg),
                         modo="datos no disponibles (descarga ENDES no completada)",
                         mensaje_descarga=msg)
        return 1

    # El módulo de antropometría infantil (REC44) no contiene las
    # covariables de la madre. Hay que enlazarlo con REC0111 por CASEID.
    fuente_mujer = descargar_modulo(
        "individual_mujer", URLS_CANDIDATAS["individual_mujer"]
    )

    try:
        import pyreadstat

        def _load(src):
            if isinstance(src, Path):
                df, _meta = pyreadstat.read_sav(str(src))
                return df
            return cargar_sav_de_zip(src)

        df_antro = _load(zip_salud)
        if fuente_mujer is None:
            raise RuntimeError(
                "No se pudo cargar REC0111 (datos de la madre). "
                "Sin él no hay covariables V025/V106/V005 para el cálculo."
            )
        df_madre = _load(fuente_mujer)

        df_ninos = enlazar_antropometria_madre(df_antro, df_madre)
        res = calcular_caja(df_ninos)
    except Exception as e:
        msg = (
            f"**[ERROR de procesamiento — {type(e).__name__}].** {e}. "
            f"Verificar que el módulo descargado contiene el archivo "
            f"REC0111 con las variables HW70, V005, V025, V106 / V149."
        )
        print(f"[ERROR] {msg}")
        escribir_outputs(ResultadoCaja(nota=msg),
                         modo="datos no disponibles (lectura ENDES no completada)",
                         mensaje_descarga=msg)
        return 2

    print("\n=== Resultados ===")
    print(f"Nacional (desnutrición crónica): calculado {res.nacional_pct:.1f}% · "
          f"oficial INEI ENDES 2023 {CIFRA_NACIONAL_OFICIAL_PCT:.1f}%")
    print(f"Por educación: {res.por_educacion}")
    print(f"Por área: {res.por_area}")
    print(f"Brecha educativa: {res.brecha_educacion_pp:.1f} pp")
    print(f"Brecha urbano-rural: {res.brecha_area_pp:.1f} pp")
    diff_oficial = abs((res.nacional_pct or 0) - CIFRA_NACIONAL_OFICIAL_PCT)
    if diff_oficial > 1.0:
        print(f"[WARN] Diferencia con cifra oficial: {diff_oficial:.1f} pp "
              f"(>1 pp). Revisar especificación.")

    escribir_outputs(res, modo="microdatos ENDES 2023")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
