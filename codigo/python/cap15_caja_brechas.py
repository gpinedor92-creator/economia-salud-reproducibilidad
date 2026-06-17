"""
cap15_caja_brechas.py
---------------------
Script reproducible de la Caja 15.1 y la sección §15.2.1 del libro
"Economía de la salud: marco analítico y aplicaciones al sistema peruano
y latinoamericano" (Cap. 15).

Cruza tres fuentes para documentar las brechas departamentales del
sistema de salud peruano:

  1. MINSA-SINADEF (defunciones registradas por causas, CIE-10, 2017-2024)
     -> mortalidad amenable estandarizada por edad (<75 años), lista
        armonizada OECD/Eurostat 2019 (etiqueta editorial: "Nolte-McKee
        adaptada a la CIE peruana", decisión D2).
  2. INEI ENDES 2023 microdatos (.sav) -> anemia infantil, desnutrición
     crónica infantil y un trazador materno-infantil (control prenatal),
     prevalencias ponderadas por departamento.
  3. SIAF-MEF (dataset comparativo de gasto, pliego SIS) -> gasto SIS
     devengado por departamento, denominadores per cápita por afiliado
     y por habitante.

Resuelve a nivel de OUTPUTS los marcadores [DATO PENDIENTE 15.A], [15.B],
[15.C] y [15.D] (§15.2.1 y Caja 15.1).

Decisiones de implementación:
  - Gasto SIS: pliego presupuestal 135 ("Seguro Integral de Salud") en el
    SIAF; total devengado (todas las genéricas), atribuido al departamento de
    meta. Se reporta además `sis_pc_habitante_g35` (solo genéricas 3+5) como
    referencia.
  - Cobertura: 25 unidades territoriales (24 departamentos + Provincia
    Constitucional del Callao; Lima unificada), el máximo común a las tres
    fuentes.
  - Población: estructura etaria departamental de la ENDES anclada al Censo
    Nacional 2017 del INEI.
  - Afiliación SIS: proxy desde el campo "tipo de seguro" del SINADEF (la ENDES
    no trae afiliación SIS poblacional).
  - Mortalidad amenable: lista armonizada OECD/Eurostat 2019 (etiqueta editorial
    Nolte-McKee adaptada a la CIE peruana), corte <75 años, estandarización
    directa con la población estándar de la OMS.
  - Deflactor: IPC Lima Metropolitana (INEI), rebase 2024 = 100.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
import io
import csv
import glob
import zipfile
import warnings
from pathlib import Path
from datetime import date

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.simplefilter("ignore", FutureWarning)
warnings.simplefilter("ignore", UserWarning)
warnings.simplefilter("ignore", RuntimeWarning)

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# ============================ RUTAS ============================
from config import DATA_DIR, OUT_DIR

ROOT = Path(__file__).resolve().parents[2]
SINADEF_CSV = DATA_DIR / "cap15" / "sinadef" / "fallecidos_sinadef.csv"
ENDES_DIR = DATA_DIR / "cap15" / "endes2023"
MEF_DIR = DATA_DIR / "mef" / "comparacion_presupuesto_ejecucion_gasto"
OUT_CUADROS = OUT_DIR
OUT_FIGURAS = OUT_DIR

# ============================ CONSTANTES ============================
PLIEGO_SIS = "135"            # pliego presupuestal del SIS
ANIO_INI, ANIO_FIN = 2017, 2023   # ventana SINADEF para promediar tasas
SIS_ANIOS = list(range(2017, 2025))   # 2017-2024 (2012_2016.zip truncado)
EDAD_CORTE_AMENABLE = 75      # < 75 años (decisión D2)

# --- Población estándar WHO World Standard 2000-2025 (Ahmad et al. 2001),
#     por 100 000, grupos quinquenales 0-4 ... 70-74 (<75). ---
WHO_WORLD_STANDARD = {
    (0, 4): 8860, (5, 9): 8690, (10, 14): 8600, (15, 19): 8470,
    (20, 24): 8220, (25, 29): 7930, (30, 34): 7610, (35, 39): 7150,
    (40, 44): 6590, (45, 49): 6040, (50, 54): 5370, (55, 59): 4550,
    (60, 64): 3720, (65, 69): 2960, (70, 74): 2210,
}
AGE_BANDS = list(WHO_WORLD_STANDARD.keys())   # 15 bandas <75

# --- 25 unidades territoriales canónicas. Lima unificada. ---
DEPARTAMENTOS_PERU = [
    "AMAZONAS", "ANCASH", "APURIMAC", "AREQUIPA", "AYACUCHO", "CAJAMARCA",
    "CALLAO", "CUSCO", "HUANCAVELICA", "HUANUCO", "ICA", "JUNIN",
    "LA LIBERTAD", "LAMBAYEQUE", "LIMA", "LORETO", "MADRE DE DIOS",
    "MOQUEGUA", "PASCO", "PIURA", "PUNO", "SAN MARTIN", "TACNA",
    "TUMBES", "UCAYALI",
]

# Mapa código ENDES V024 -> departamento canónico.
ENDES_V024_TO_DEP = {
    1: "AMAZONAS", 2: "ANCASH", 3: "APURIMAC", 4: "AREQUIPA", 5: "AYACUCHO",
    6: "CAJAMARCA", 7: "CALLAO", 8: "CUSCO", 9: "HUANCAVELICA", 10: "HUANUCO",
    11: "ICA", 12: "JUNIN", 13: "LA LIBERTAD", 14: "LAMBAYEQUE", 15: "LIMA",
    16: "LORETO", 17: "MADRE DE DIOS", 18: "MOQUEGUA", 19: "PASCO",
    20: "PIURA", 21: "PUNO", 22: "SAN MARTIN", 23: "TACNA", 24: "TUMBES",
    25: "UCAYALI",
}

# --- Población total departamental, Censo Nacional 2017 (CPV 2017, INEI),
#     población censada. ---
POB_DEP_2017 = {
    "AMAZONAS": 379384, "ANCASH": 1083519, "APURIMAC": 405759,
    "AREQUIPA": 1382730, "AYACUCHO": 616176, "CAJAMARCA": 1341012,
    "CALLAO": 994494, "CUSCO": 1205527, "HUANCAVELICA": 347639,
    "HUANUCO": 721047, "ICA": 850765, "JUNIN": 1246038,
    "LA LIBERTAD": 1778080, "LAMBAYEQUE": 1197260, "LIMA": 9485405,
    "LORETO": 883510, "MADRE DE DIOS": 141070, "MOQUEGUA": 174863,
    "PASCO": 254065, "PIURA": 1856809, "PUNO": 1172697,
    "SAN MARTIN": 813381, "TACNA": 329332, "TUMBES": 224863,
    "UCAYALI": 496459,
}

# --- IPC Lima Metropolitana: índice construido desde la inflación anual
#     promedio INEI (variación % anual). Rebase a 2024 = 100 (D para
#     deflactar gasto SIS a soles constantes de 2024). ---
IPC_INFLACION_ANUAL = {
    2015: 4.40, 2016: 3.23, 2017: 1.36, 2018: 2.19, 2019: 1.90,
    2020: 1.97, 2021: 6.43, 2022: 8.46, 2023: 3.24, 2024: 1.97,
}

# --- Clasificación de los 25 departamentos por región natural
#     predominante (INEI). Lima Metropolitana = costa (D3). ---
REGION_NATURAL = {
    "TUMBES": "Costa", "PIURA": "Costa", "LAMBAYEQUE": "Costa",
    "LA LIBERTAD": "Costa", "ANCASH": "Costa", "LIMA": "Costa",
    "ICA": "Costa", "AREQUIPA": "Costa", "MOQUEGUA": "Costa",
    "TACNA": "Costa", "CALLAO": "Costa",
    "CAJAMARCA": "Sierra", "HUANUCO": "Sierra", "PASCO": "Sierra",
    "JUNIN": "Sierra", "HUANCAVELICA": "Sierra", "AYACUCHO": "Sierra",
    "APURIMAC": "Sierra", "CUSCO": "Sierra", "PUNO": "Sierra",
    "AMAZONAS": "Selva", "SAN MARTIN": "Selva", "LORETO": "Selva",
    "UCAYALI": "Selva", "MADRE DE DIOS": "Selva",
}


def build_ipc_index_2024_base():
    """Índice IPC con 2024 = 100, a partir de la inflación anual."""
    # nivel[t] = nivel[t-1] * (1 + infl[t]/100), nivel arbitrario en 2015
    niveles = {}
    nivel = 100.0
    for y in range(2015, 2025):
        nivel = nivel * (1 + IPC_INFLACION_ANUAL[y] / 100.0)
        niveles[y] = nivel
    base = niveles[2024]
    return {y: niveles[y] / base * 100.0 for y in niveles}


IPC_2024 = build_ipc_index_2024_base()


# ===================================================================
#  LISTA DE MORTALIDAD AMENABLE — OECD/Eurostat 2019 (armonizada)
#  Estructura: lista de (categoria, [rangos CIE-10 de 3 caracteres]).
#  Criterio conservador (inclusivo) ante ambigüedad.
#  Cardiopatía isquémica I20-I25 al 100% (cambio OECD/Eurostat
#  2019 respecto de Nolte-McKee 2003 que aplicaba 50%). Cáncer de mama
#  C50 solo mujeres (se filtra en el cálculo).
# ===================================================================
def _expand(prefix_letter, lo, hi):
    """Expande un rango tipo I20-I25 a ['I20','I21',...,'I25']."""
    return [f"{prefix_letter}{n:02d}" for n in range(lo, hi + 1)]


AMENABLE_GROUPS = [
    ("Infecciosas intestinales", _expand("A", 0, 9)),
    ("Tuberculosis", _expand("A", 15, 19) + ["B90"]),
    ("Otras infecciosas (tétanos, septicemia, meningitis selecta)",
        ["A35", "A39"] + _expand("A", 40, 41)),
    ("Hepatitis viral", _expand("B", 15, 19)),
    ("VIH/SIDA", _expand("B", 20, 24)),
    ("Tumor maligno colon-recto", _expand("C", 18, 21)),
    ("Melanoma de piel", ["C43"]),
    ("Tumor maligno mama (mujeres)", ["C50"]),
    ("Tumor maligno cuello uterino", ["C53"]),
    ("Tumor maligno cuerpo uterino", _expand("C", 54, 55)),
    ("Tumor maligno testículo", ["C62"]),
    ("Tumor maligno tiroides", ["C73"]),
    ("Enfermedad de Hodgkin", ["C81"]),
    ("Leucemia", _expand("C", 91, 95)),
    ("Enfermedades de la sangre", _expand("D", 50, 89)),
    ("Diabetes y endocrinas", _expand("E", 10, 16) + _expand("E", 40, 64) + ["E89"]),
    ("Epilepsia", _expand("G", 40, 41)),
    ("Cardiopatía reumática", _expand("I", 0, 9)),
    ("Enfermedad hipertensiva", _expand("I", 10, 13) + ["I15"]),
    ("Cardiopatía isquémica (100%, OECD/Eurostat 2019)", _expand("I", 20, 25)),
    ("Enfermedad cerebrovascular", _expand("I", 60, 69)),
    ("Influenza y neumonía", _expand("J", 9, 18)),
    ("EPOC y asma", _expand("J", 40, 47)),
    ("Úlcera péptica", _expand("K", 25, 28)),
    ("Apendicitis", _expand("K", 35, 38)),
    ("Hernia abdominal", _expand("K", 40, 46)),
    ("Colelitiasis y colecistitis", _expand("K", 80, 81)),
    ("Nefritis y nefrosis", _expand("N", 0, 7) + _expand("N", 17, 19) + _expand("N", 25, 27)),
    ("Hiperplasia prostática", ["N40"]),
    ("Maternas (embarazo, parto, puerperio)", _expand("O", 0, 99)),
    ("Perinatales", _expand("P", 0, 96)),
    ("Anomalías congénitas cardíacas", _expand("Q", 20, 28)),
    ("Efectos adversos de atención médica", _expand("Y", 40, 84)),
]

# Conjunto plano de códigos de 3 caracteres amenables.
AMENABLE_CODES = set()
for _cat, _codes in AMENABLE_GROUPS:
    AMENABLE_CODES.update(_codes)
# Códigos amenables solo en mujeres (cáncer de mama).
AMENABLE_SOLO_MUJER = {"C50"}


# ===================================================================
#  UTILIDADES
# ===================================================================
def age_to_band(age):
    """Devuelve la tupla de banda quinquenal o None si >=75 o inválida."""
    if age is None or (isinstance(age, float) and np.isnan(age)):
        return None
    a = int(age)
    if a < 0 or a >= EDAD_CORTE_AMENABLE:
        return None
    lo = (a // 5) * 5
    return (lo, lo + 4)


# ===================================================================
#  CARGA: SINADEF
# ===================================================================
def load_sinadef():
    """
    Lee fallecidos_sinadef.csv con parser robusto que reconstruye
    registros partidos por saltos de línea embebidos en los campos de
    texto libre de causa. El archivo es pipe-delimitado, sin comillas
    consistentes, latin-1. Estrategia: acumular líneas hasta completar el
    número exacto de columnas de la cabecera (32). Este parser recupera
    ~99.99% de los registros (los <30 descartados tienen más campos que
    la cabecera por pipes espurios en texto libre).

    Devuelve DataFrame con [anio, edad_anios, sexo, departamento,
    cie3] filtrado a PAIS==PERU, departamento en el canon de 25 y
    edad < 75.
    """
    COL_SEG = 1   # "TIPO SEGURO"
    COL_SEXO, COL_EDAD, COL_TEDAD = 2, 3, 4
    COL_PAIS, COL_DEP, COL_ANIO = 9, 10, 14
    COL_CIE_A = 21  # "CAUSA A (CIE-X)" (0-indexado)

    recs = []
    n_rec = n_merge = n_bad = 0
    with open(SINADEF_CSV, encoding="latin-1") as fh:
        header = fh.readline().rstrip("\n").split("|")
        ncol = len(header)
        buf = ""
        for line in fh:
            buf = line if not buf else buf[:-1] + line
            fields = buf.rstrip("\n").split("|")
            if len(fields) < ncol:
                n_merge += 1
                continue
            if len(fields) > ncol:
                n_bad += 1
                buf = ""
                continue
            n_rec += 1
            pais = fields[COL_PAIS].strip().strip('"').strip()
            dep = fields[COL_DEP].strip().strip('"').strip()
            anio = fields[COL_ANIO].strip()
            if pais == "PERU" and dep in DEPARTAMENTOS_PERU and anio.isdigit():
                # edad en años
                edad_raw = fields[COL_EDAD].strip()
                tedad = fields[COL_TEDAD].strip().upper()
                try:
                    edad_val = int(float(edad_raw))
                except ValueError:
                    edad_val = None
                if tedad.startswith("AÑO") or tedad.startswith("ANO"):
                    edad_anios = edad_val
                elif tedad in ("", "SIN REGISTRO"):
                    edad_anios = None
                else:  # MESES, DIAS, HORAS, MINUTOS, SEGUNDOS -> < 1 año
                    edad_anios = 0
                cie = fields[COL_CIE_A].strip().strip('"').strip().upper()
                cie3 = cie[:3] if len(cie) >= 3 and cie not in ("SIN REGISTRO",) else None
                seguro = fields[COL_SEG].strip().strip('"').strip().upper()
                recs.append((int(anio), edad_anios,
                             fields[COL_SEXO].strip().strip('"').strip(),
                             dep, cie3, seguro))
            buf = ""
    df = pd.DataFrame(recs, columns=["anio", "edad_anios", "sexo",
                                     "departamento", "cie3", "tipo_seguro"])
    df.attrs["n_rec"] = n_rec
    df.attrs["n_merge"] = n_merge
    df.attrs["n_bad"] = n_bad
    return df


# ===================================================================
#  CARGA: ENDES
# ===================================================================
def _read_sav(name, cols=None):
    import pyreadstat
    df, _ = pyreadstat.read_sav(str(ENDES_DIR / name), usecols=cols)
    return df


def load_endes_dept_weight():
    """REC0111: CASEID -> (departamento, peso V005). Llave para los
    archivos de niños (REC44) y maternidad (REC91)."""
    w = _read_sav("REC0111_2023.sav", ["CASEID", "V024", "V005"])
    w["departamento"] = w["V024"].map(ENDES_V024_TO_DEP)
    w = w.rename(columns={"V005": "peso"})
    return w[["CASEID", "departamento", "peso"]]


def load_endes_anemia(dept_w):
    """REC44: anemia infantil (HW57) en niños 6-35 meses, ponderada por
    departamento. Anémico = HW57 en {1 grave, 2 moderado, 3 leve}; sano =
    4. Se excluyen no medidos (HW57 nulo o >=5)."""
    c = _read_sav("REC44_2023.sav", ["CASEID", "HW1", "HW57"])
    c = c.merge(dept_w, on="CASEID", how="left")
    c = c[(c["HW1"] >= 6) & (c["HW1"] <= 35)]
    c = c[c["HW57"].isin([1, 2, 3, 4])]
    c["anemico"] = c["HW57"].isin([1, 2, 3]).astype(float)
    return c[["departamento", "peso", "anemico"]].dropna(subset=["departamento"])


def load_endes_desnutricion(dept_w):
    """REC44: desnutrición crónica (talla/edad HW70 < -200, escala en
    centésimas de DE) en niños < 60 meses, ponderada. Se excluyen z-scores
    inválidos (HW70 >= 9996, códigos de no medición)."""
    c = _read_sav("REC44_2023.sav", ["CASEID", "HW1", "HW70"])
    c = c.merge(dept_w, on="CASEID", how="left")
    c = c[(c["HW1"] >= 0) & (c["HW1"] < 60)]
    c = c[(c["HW70"].notna()) & (c["HW70"].abs() < 9000)]
    c["desnutrido"] = (c["HW70"] < -200).astype(float)
    return c[["departamento", "peso", "desnutrido"]].dropna(subset=["departamento"])


def load_endes_parto(dept_w):
    """REC41 (recode de nacimientos): trazador materno-infantil = parto
    institucional (M15 = establecimiento de salud: códigos 21-42; domicilio
    /partera = 11-12; otro = 96). Ponderado por V005 (vía CASEID->REC0111).
    Reemplaza al control prenatal S229Y, que en REC91 solo tenía 896 casos
    válidos (submuestra inservible para estimación departamental).
    Fuente: Módulo 1633, encuesta 910."""
    FACILITY = {21, 22, 23, 24, 25, 26, 27, 31, 32, 41, 42}
    b = _read_sav("REC41_2023.sav", ["CASEID", "M15"])
    b = b.merge(dept_w, on="CASEID", how="left").dropna(subset=["departamento"])
    b = b[b["M15"].notna() & (b["M15"] < 96)]   # excluye "Otro" (96) y nulos
    b["parto_inst"] = b["M15"].isin(FACILITY).astype(float)
    return b[["departamento", "peso", "parto_inst"]]


def compute_sis_affiliation_share(df_sinadef):
    """Proxy reproducible de la penetración del SIS por departamento, a
    partir del campo TIPO SEGURO de SINADEF: participación de defunciones
    aseguradas por el SIS sobre las defunciones con seguro conocido
    (se excluye 'IGNORADO'). ENDES 2023 no trae afiliación SIS poblacional
    (S229B1 está 100% vacío), por lo que se usa esta aproximación
    (sesgada hacia la estructura de la población fallecida, documentada)."""
    d = df_sinadef[df_sinadef["tipo_seguro"] != "IGNORADO"].copy()
    d = d[d["tipo_seguro"] != ""]
    d["es_sis"] = (d["tipo_seguro"] == "SIS").astype(int)
    g = d.groupby("departamento")["es_sis"].mean() * 100.0
    return g.round(1)


# ===================================================================
#  CARGA: SIAF-MEF (pliego SIS = 135)
# ===================================================================
def load_siaf_sis():
    """
    Escanea los tres zips comparativo_gastos_*.zip (2012-2016, 2017-2021,
    2022-2026) en chunks, filtra PLIEGO==135 (SIS) y agrega DEVENGADO por
    (año, DEPARTAMENTO_META). El dataset es WIDE por año (DEVENGADO_AAAA).
    Devuelve dos DataFrames long [anio, departamento, devengado]:
    total (todas las genéricas) y subconjunto genéricas 3+5.
    """
    # NOTA: comparativo_gastos_2012_2016.zip está TRUNCADO (sin
    # End-of-central-directory; descarga incompleta) -> se omite. Se pierden
    # 2015-2016; el trienio 2022-2024 (cifra de la Caja) y 2017-2021 quedan
    # intactos. Serie efectiva: 2017-2024.
    zips = {
        zpath: anios for zpath, anios in [
            (MEF_DIR / "comparativo_gastos_2017_2021.zip", [2017, 2018, 2019, 2020, 2021]),
            (MEF_DIR / "comparativo_gastos_2022_2026.zip", [2022, 2023, 2024]),
        ]
    }
    rows_total, rows_35 = [], []
    leidos = []
    for zpath, anios in zips.items():
        dev_cols = [f"DEVENGADO_{y}" for y in anios]
        usecols = ["PLIEGO", "DEPARTAMENTO_META_NOMBRE", "GENERICA"] + dev_cols
        z = zipfile.ZipFile(zpath)
        name = z.namelist()[0]
        leidos.append(f"{zpath.name}::{name}")
        with z.open(name) as f:
            txt = io.TextIOWrapper(f, encoding="latin-1")
            for chunk in pd.read_csv(txt, usecols=usecols, dtype=str,
                                     chunksize=500_000, low_memory=False):
                sub = chunk[chunk["PLIEGO"] == PLIEGO_SIS]
                if not len(sub):
                    continue
                for c in dev_cols:
                    sub[c] = pd.to_numeric(sub[c], errors="coerce").fillna(0.0)
                sub35 = sub[sub["GENERICA"].isin(["3", "5"])]
                for y, c in zip(anios, dev_cols):
                    g = sub.groupby("DEPARTAMENTO_META_NOMBRE")[c].sum()
                    for dep, val in g.items():
                        rows_total.append((y, dep, val))
                    g35 = sub35.groupby("DEPARTAMENTO_META_NOMBRE")[c].sum()
                    for dep, val in g35.items():
                        rows_35.append((y, dep, val))

    def _consolidate(rows):
        df = pd.DataFrame(rows, columns=["anio", "dep_raw", "devengado"])
        df["departamento"] = df["dep_raw"].apply(_norm_dep_mef)
        df = df.dropna(subset=["departamento"])
        return df.groupby(["anio", "departamento"], as_index=False)["devengado"].sum()

    return _consolidate(rows_total), _consolidate(rows_35), leidos


def _norm_dep_mef(s):
    """Normaliza el nombre de departamento del MEF al canon de 25.
    'PROVINCIA CONSTITUCIONAL DEL CALLAO'->'CALLAO'; descarta EXTERIOR."""
    if not isinstance(s, str):
        return None
    s = s.strip().upper()
    if "CALLAO" in s:
        return "CALLAO"
    if s in DEPARTAMENTOS_PERU:
        return s
    return None  # EXTERIOR u otros


# ===================================================================
#  CÁLCULO
# ===================================================================
def compute_population_by_dept_age():
    """Estructura etaria departamental desde RECH1 (HV105) ponderada por
    HV005 (vía HHID->RECH0), anclada a POB_DEP_2017.
    Devuelve dict {(dep, band): poblacion}."""
    r1 = _read_sav("RECH1_2023.sav", ["HHID", "HV105"])
    r0 = _read_sav("RECH0_2023.sav", ["HHID", "HV024", "HV005"])
    r0["departamento"] = r0["HV024"].map(ENDES_V024_TO_DEP)
    m = r1.merge(r0[["HHID", "departamento", "HV005"]], on="HHID", how="left")
    m = m.dropna(subset=["departamento", "HV105"])
    m["band"] = m["HV105"].apply(age_to_band)  # None si >=75
    # peso por dep y banda
    pop = {}
    for dep in DEPARTAMENTOS_PERU:
        sub = m[m["departamento"] == dep]
        total_w = sub["HV005"].sum()
        if total_w <= 0:
            continue
        for band in AGE_BANDS:
            band_w = sub[sub["band"].apply(lambda b, bb=band: b == bb)]["HV005"].sum()
            share = band_w / total_w  # participación sobre TODA la población (incl. 75+)
            pop[(dep, band)] = POB_DEP_2017[dep] * share
    return pop


def compute_amenable_mortality(df_sinadef, pop_dept_age):
    """Tasa de mortalidad amenable estandarizada por edad (<75) por
    departamento, método directo con WHO World Standard. Promedia las
    defunciones 2017-2023 (7 años) para estabilizar departamentos
    pequeños. Cáncer de mama (C50) solo mujeres."""
    d = df_sinadef[(df_sinadef["anio"] >= ANIO_INI) & (df_sinadef["anio"] <= ANIO_FIN)].copy()
    d = d[d["edad_anios"].notna()]
    d["band"] = d["edad_anios"].apply(age_to_band)
    d = d[d["band"].notna()]
    es_mujer = d["sexo"].str.upper().str.startswith("FEM")
    # amenable: código en lista; si es C50, solo mujeres
    is_amen = d["cie3"].isin(AMENABLE_CODES)
    is_c50 = d["cie3"].isin(AMENABLE_SOLO_MUJER)
    d["amenable"] = (is_amen & (~is_c50 | es_mujer)).astype(int)
    n_years = ANIO_FIN - ANIO_INI + 1
    sum_w = sum(WHO_WORLD_STANDARD.values())

    out = []
    for dep in DEPARTAMENTOS_PERU:
        dd = d[d["departamento"] == dep]
        asr_amen = asr_total = 0.0
        for band in AGE_BANDS:
            pop = pop_dept_age.get((dep, band), 0.0)
            if pop <= 0:
                continue
            db = dd[dd["band"] == band]
            deaths_amen = db["amenable"].sum() / n_years
            deaths_total = len(db) / n_years
            rate_amen = deaths_amen / pop * 100000.0
            rate_total = deaths_total / pop * 100000.0
            w = WHO_WORLD_STANDARD[band]
            asr_amen += rate_amen * w
            asr_total += rate_total * w
        asr_amen /= sum_w
        asr_total /= sum_w
        asr_noamen = asr_total - asr_amen
        out.append({
            "departamento": dep,
            "mort_amenable_estand": round(asr_amen, 1),
            "mort_total_estand": round(asr_total, 1),
            "mort_no_amenable_estand": round(asr_noamen, 1),
            "ratio_amenable_total": round(asr_amen / asr_total, 3) if asr_total else np.nan,
        })
    return pd.DataFrame(out)


def _wmean(df, val, w):
    ww = df[w].sum()
    return float((df[val] * df[w]).sum() / ww) if ww else np.nan


def compute_endes_indicators(anemia, desnut, parto, sis_share):
    """Prevalencias ponderadas por departamento. La afiliación SIS proviene
    del proxy SINADEF (sis_share: Series indexada por departamento)."""
    rows = []
    for dep in DEPARTAMENTOS_PERU:
        rows.append({
            "departamento": dep,
            "anemia_inf_pct": round(100 * _wmean(anemia[anemia.departamento == dep], "anemico", "peso"), 1),
            "desnutricion_pct": round(100 * _wmean(desnut[desnut.departamento == dep], "desnutrido", "peso"), 1),
            "parto_inst_pct": round(100 * _wmean(parto[parto.departamento == dep], "parto_inst", "peso"), 1),
            "afil_sis_pct": float(sis_share.get(dep, np.nan)),
        })
    return pd.DataFrame(rows)


def compute_sis_per_capita(sis_total, sis_35, endes_ind, pop_total):
    """Gasto SIS per cápita por habitante y por afiliado (proxy), en soles
    constantes 2024, promedio del último trienio 2022-2024 (Caja 15.1)."""
    tri = [2022, 2023, 2024]

    def _defl(df):
        df = df.copy()
        df["dev_real"] = df.apply(lambda r: r["devengado"] / IPC_2024[r["anio"]] * 100.0
                                  if r["anio"] in IPC_2024 else np.nan, axis=1)
        return df

    st = _defl(sis_total[sis_total.anio.isin(tri)])
    s35 = _defl(sis_35[sis_35.anio.isin(tri)])
    g_total = st.groupby("departamento")["dev_real"].mean()      # promedio trienio
    g_35 = s35.groupby("departamento")["dev_real"].mean()
    afil_pct = endes_ind.set_index("departamento")["afil_sis_pct"]

    rows = []
    for dep in DEPARTAMENTOS_PERU:
        hab = POB_DEP_2017[dep]
        afil = hab * (afil_pct.get(dep, np.nan) / 100.0)
        dev = g_total.get(dep, np.nan)
        dev35 = g_35.get(dep, np.nan)
        rows.append({
            "departamento": dep,
            "sis_devengado_real_trienio": round(dev / 1e6, 1) if pd.notna(dev) else np.nan,
            "sis_pc_habitante": round(dev / hab, 1) if pd.notna(dev) else np.nan,
            "sis_pc_afiliado": round(dev / afil, 1) if pd.notna(dev) and afil else np.nan,
            "sis_pc_habitante_g35": round(dev35 / hab, 1) if pd.notna(dev35) else np.nan,
        })
    return pd.DataFrame(rows)


def synthesize_brechas(amen, endes_ind, sis_pc):
    """Une las tres dimensiones, clasifica región natural, construye un
    indicador sintético de brecha estructural (promedio de rangos
    normalizados de mortalidad amenable, anemia y desnutrición; 0=mejor,
    100=peor) y el cociente resultado-por-sol."""
    df = amen.merge(endes_ind, on="departamento").merge(sis_pc, on="departamento")
    df["region_natural"] = df["departamento"].map(REGION_NATURAL)

    def _rank_norm(s):
        r = s.rank(method="average")
        return (r - 1) / (len(r) - 1) * 100.0

    df["brecha_estructural"] = (
        _rank_norm(df["mort_amenable_estand"])
        + _rank_norm(df["anemia_inf_pct"])
        + _rank_norm(df["desnutricion_pct"])
    ) / 3.0
    df["brecha_estructural"] = df["brecha_estructural"].round(1)
    # resultado por sol: gasto SIS pc habitante / brecha (mayor = mejor
    # rendimiento aparente). Se evita /0.
    df["sis_pc_por_brecha"] = (df["sis_pc_habitante"] /
                               df["brecha_estructural"].replace(0, np.nan)).round(2)
    return df


# ===================================================================
#  FIGURAS
# ===================================================================
def _set_style():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Computer Modern Roman", "Times New Roman"],
        "font.size": 10,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "black",
        "axes.labelcolor": "black",
        "xtick.color": "black",
        "ytick.color": "black",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 300,
    })


def fig_15_1(df):
    """Ranking departamental de mortalidad amenable, marcando el peso del
    financiamiento subsidiado (afiliación SIS) con la escala de grises."""
    _set_style()
    d = df.sort_values("mort_amenable_estand", ascending=True)
    fig, ax = plt.subplots(figsize=(6.5, 7.2))
    norm = plt.Normalize(d["afil_sis_pct"].min(), d["afil_sis_pct"].max())
    grays = [str(0.85 - 0.65 * norm(v)) for v in d["afil_sis_pct"]]
    ax.barh(d["departamento"], d["mort_amenable_estand"], color=grays,
            edgecolor="black", linewidth=0.5)
    ax.set_xlabel("Mortalidad amenable estandarizada por edad\n(por 100 000 hab. < 75 años, prom. 2017-2023)")
    ax.set_ylabel("")
    ax.set_title("Figura 15.1. Mortalidad amenable por departamento\n(tono más oscuro = mayor afiliación SIS)",
                 fontsize=10, loc="left")
    ax.tick_params(axis="y", length=0)
    fig.tight_layout()
    png = OUT_FIGURAS / "cap15_fig_15_1_amenable_ranking.png"
    pdf = OUT_FIGURAS / "cap15_fig_15_1_amenable_ranking.pdf"
    fig.savefig(png, dpi=300, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    return png, pdf


def fig_15_2(df):
    """Scatter: gasto SIS per cápita (habitante) × indicador sintético de
    brecha estructural, con etiqueta departamental y marca de región."""
    _set_style()
    fig, ax = plt.subplots(figsize=(6.8, 5.6))
    markers = {"Costa": "o", "Sierra": "s", "Selva": "^"}
    grays = {"Costa": "0.15", "Sierra": "0.45", "Selva": "0.7"}
    for reg in ["Costa", "Sierra", "Selva"]:
        s = df[df["region_natural"] == reg]
        ax.scatter(s["sis_pc_habitante"], s["brecha_estructural"],
                   marker=markers[reg], c=grays[reg], edgecolor="black",
                   linewidth=0.5, s=46, label=reg, zorder=3)
    for _, r in df.iterrows():
        ax.annotate(r["departamento"].title(),
                    (r["sis_pc_habitante"], r["brecha_estructural"]),
                    fontsize=6.0, xytext=(3, 2), textcoords="offset points",
                    color="0.25")
    ax.set_xlabel("Gasto SIS per cápita por habitante (S/ constantes 2024, prom. 2022-2024)")
    ax.set_ylabel("Índice de brecha estructural (0 = mejor, 100 = peor)")
    ax.set_title("Figura 15.2. Gasto SIS per cápita y brecha de resultados sanitarios",
                 fontsize=10, loc="left")
    ax.legend(frameon=False, title="Región natural", fontsize=8, title_fontsize=8)
    fig.tight_layout()
    png = OUT_FIGURAS / "cap15_fig_15_2_gasto_resultado.png"
    pdf = OUT_FIGURAS / "cap15_fig_15_2_gasto_resultado.pdf"
    fig.savefig(png, dpi=300, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    return png, pdf


# ===================================================================
#  MAIN
# ===================================================================
def main():
    OUT_CUADROS.mkdir(parents=True, exist_ok=True)
    OUT_FIGURAS.mkdir(parents=True, exist_ok=True)
    print("=" * 60)
    print("Cap. 15 — Caja 15.1 brechas departamentales")
    print("=" * 60)

    print("[1/7] Cargando SINADEF (parser robusto)...", flush=True)
    sina = load_sinadef()
    print(f"    registros reconstruidos: {sina.attrs['n_rec']:,} | "
          f"continuaciones unidas: {sina.attrs['n_merge']:,} | "
          f"descartados>ncol: {sina.attrs['n_bad']}")
    print(f"    defunciones Perú (25 dptos): {len(sina):,}")

    print("[2/7] Cargando ENDES (dept/peso, anemia, desnutrición, materno)...", flush=True)
    dept_w = load_endes_dept_weight()
    anemia = load_endes_anemia(dept_w)
    desnut = load_endes_desnutricion(dept_w)
    parto = load_endes_parto(dept_w)
    print(f"    niños anemia 6-35m: {len(anemia):,} | desnutrición <60m: {len(desnut):,} | "
          f"nacimientos parto inst.: {len(parto):,}")
    sis_share = compute_sis_affiliation_share(sina)

    print("[3/7] Estructura poblacional dept×edad (ENDES anclada a Censo 2017)...", flush=True)
    pop_da = compute_population_by_dept_age()

    print("[4/7] Escaneando SIAF-MEF (pliego 135, 3 zips)... [puede tardar]", flush=True)
    sis_total, sis_35, mef_leidos = load_siaf_sis()
    print(f"    archivos MEF leídos: {mef_leidos}")
    print(f"    cobertura años SIS: {sorted(sis_total.anio.unique())}")

    print("[5/7] Cálculos (amenable, prevalencias, SIS per cápita)...", flush=True)
    amen = compute_amenable_mortality(sina, pop_da)
    endes_ind = compute_endes_indicators(anemia, desnut, parto, sis_share)
    sis_pc = compute_sis_per_capita(sis_total, sis_35, endes_ind, POB_DEP_2017)
    tabla = synthesize_brechas(amen, endes_ind, sis_pc)

    print("[6/7] VERIFICACIONES NUMÉRICAS (B.5)...", flush=True)
    checks = {}
    # nacional ponderado anemia / desnutrición
    nat_anemia = 100 * _wmean(anemia, "anemico", "peso")
    nat_desnut = 100 * _wmean(desnut, "desnutrido", "peso")
    # nacional amenable: agregando todos los dptos con población nacional
    pop_nac = {}
    for (dep, band), v in pop_da.items():
        pop_nac[band] = pop_nac.get(band, 0.0) + v
    dn = sina[(sina.anio >= ANIO_INI) & (sina.anio <= ANIO_FIN) & sina.edad_anios.notna()].copy()
    dn["band"] = dn["edad_anios"].apply(age_to_band)
    dn = dn[dn["band"].notna()]
    es_m = dn["sexo"].str.upper().str.startswith("FEM")
    dn["amenable"] = (dn["cie3"].isin(AMENABLE_CODES) &
                      (~dn["cie3"].isin(AMENABLE_SOLO_MUJER) | es_m)).astype(int)
    n_years = ANIO_FIN - ANIO_INI + 1
    sum_w = sum(WHO_WORLD_STANDARD.values())
    asr_nac = 0.0
    for band in AGE_BANDS:
        pop = pop_nac.get(band, 0.0)
        if pop <= 0:
            continue
        da = dn[dn["band"] == band]["amenable"].sum() / n_years
        asr_nac += (da / pop * 100000.0) * WHO_WORLD_STANDARD[band]
    asr_nac /= sum_w

    n_dep = tabla["departamento"].nunique()
    sis_years = sorted(sis_total.anio.unique())
    cov_ok = all(y in sis_years for y in range(2017, 2024))

    def _chk(name, cond, val):
        checks[name] = (bool(cond), val)
        print(f"    VERIFICACION: {name} = {val} -> {'OK' if cond else 'FALLA'}")

    _chk("anemia_nacional_pct", 35 <= nat_anemia <= 50, round(nat_anemia, 1))
    _chk("desnutricion_nacional_pct", 8 <= nat_desnut <= 15, round(nat_desnut, 1))
    _chk("amenable_nacional_estand_por100k", 100 <= asr_nac <= 400, round(asr_nac, 1))
    _chk("cobertura_SIS_2017_2023", cov_ok, f"{min(sis_years)}-{max(sis_years)}")
    _chk("n_departamentos", n_dep == 25, n_dep)

    print("[7/7] Exportando outputs...", flush=True)
    cols = ["departamento", "region_natural", "mort_amenable_estand",
            "mort_no_amenable_estand", "ratio_amenable_total",
            "anemia_inf_pct", "desnutricion_pct", "parto_inst_pct",
            "afil_sis_pct", "sis_devengado_real_trienio",
            "sis_pc_habitante", "sis_pc_afiliado", "sis_pc_habitante_g35",
            "brecha_estructural", "sis_pc_por_brecha"]
    tabla_out = tabla[cols].sort_values("departamento").reset_index(drop=True)
    csv_path = OUT_CUADROS / "cap15_cuadro_brechas.csv"
    tabla_out.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"    CSV: {csv_path} ({csv_path.stat().st_size/1024:.1f} KB, {len(tabla_out)} filas)")

    p1, d1 = fig_15_1(tabla)
    p2, d2 = fig_15_2(tabla)
    for p in (p1, d1, p2, d2):
        print(f"    FIG: {p.name} ({p.stat().st_size/1024:.1f} KB)")

    all_ok = all(ok for ok, _ in checks.values())
    print("=" * 60)
    print("RESULTADO:", "TODAS LAS VERIFICACIONES OK" if all_ok else "HAY FALLAS — revisar")
    print("=" * 60)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
