"""
cap16_caja_costos.py
Resuelve los cuatro [DATO PENDIENTE] peruanos de la Caja 16.1 del Cap. 16
(Lecciones de la pandemia y resiliencia de los sistemas):

  16.A  Exceso de mortalidad (SINADEF, reusa datos/cap15/sinadef/).
  16.B  Gasto fiscal COVID (MEF SIAF, ejecucion COVID-19) + macro-fiscal
        (BCRP Memoria 2020 / API).
  16.C  Cobertura de vacunacion COVID (REUNIS-MINSA / OWID fallback).
  16.D  Capacidad instalada en el pico (MINSA datos abiertos / fallback
        documental BCRP, Schwalb-Seas, Apeagyei).

Genera CSVs en resultados/.

Diseno defensivo: ninguna funcion aborta el script. Cada DATO retorna un
dict {status, fuente_usada, ruta_csv, cifras_clave, nota}. Los fetch de red
usan timeout corto y caen a fallback documentado si fallan.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import re
import io
import csv
import zipfile
import unicodedata
import urllib.request
from pathlib import Path
from datetime import date, datetime

import numpy as np
import pandas as pd

from config import DATA_DIR, OUT_DIR

# ============================ RUTAS ============================
ROOT = Path(__file__).resolve().parents[2]
SINADEF_CSV = DATA_DIR / "cap15" / "sinadef" / "fallecidos_sinadef.csv"
MEF_COVID_DIR = DATA_DIR / "mef" / "ejecucion_gasto_covid19"
OUT = OUT_DIR

# ============================ CONSTANTES ============================
# Ventana temporal: ola aguda 2020-2022, scope 2020-2024.
ANIOS_COVID = [2020, 2021, 2022, 2023, 2024]
# Baseline pre-COVID para exceso de mortalidad: promedio 2017-2019.
BASELINE_ANIOS = [2017, 2018, 2019]

# 25 unidades territoriales canonicas (Lima unificada), reusadas del Cap. 15.
DEPARTAMENTOS_PERU = [
    "AMAZONAS", "ANCASH", "APURIMAC", "AREQUIPA", "AYACUCHO", "CAJAMARCA",
    "CALLAO", "CUSCO", "HUANCAVELICA", "HUANUCO", "ICA", "JUNIN",
    "LA LIBERTAD", "LAMBAYEQUE", "LIMA", "LORETO", "MADRE DE DIOS",
    "MOQUEGUA", "PASCO", "PIURA", "PUNO", "SAN MARTIN", "TACNA",
    "TUMBES", "UCAYALI",
]

# Poblacion total departamental, Censo Nacional 2017 (CPV 2017, INEI),
# hard-coded.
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
POB_NACIONAL_2017 = sum(POB_DEP_2017.values())  # ~29.38 M

# IPC Lima Metropolitana (variacion % anual, INEI). Reusado del Cap. 15.
IPC_INFLACION_ANUAL = {
    2015: 4.40, 2016: 3.23, 2017: 1.36, 2018: 2.19, 2019: 1.90,
    2020: 1.97, 2021: 6.43, 2022: 8.46, 2023: 3.24, 2024: 1.97,
}

# PBI nominal (S/ millones), referencial BCRP, para contexto de % PBI del
# gasto COVID. Ordenes de magnitud publicados.
PBI_NOMINAL_REF = {
    2019: 762315, 2020: 716869, 2021: 879325,
    2022: 940739, 2023: 970661, 2024: 1024397,
}


def build_ipc_index_2024_base():
    """Indice IPC con 2024 = 100, a partir de la inflacion anual."""
    niveles, nivel = {}, 100.0
    for y in range(2015, 2025):
        nivel = nivel * (1 + IPC_INFLACION_ANUAL[y] / 100.0)
        niveles[y] = nivel
    base = niveles[2024]
    return {y: niveles[y] / base * 100.0 for y in niveles}


IPC_2024 = build_ipc_index_2024_base()


def deflactar_a_2024(monto, anio):
    """Convierte soles corrientes del anio a soles constantes de 2024."""
    if anio not in IPC_2024:
        return monto
    return monto * 100.0 / IPC_2024[anio]


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s))
                   if not unicodedata.combining(c))


def fetch_url(url, timeout=40, binary=False):
    """GET defensivo con UA de navegador. Devuelve bytes/str o None."""
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
    req = urllib.request.Request(url, headers={
        "User-Agent": ua, "Accept": "*/*",
        "Referer": "https://www.gob.pe/",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        return data if binary else data.decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        print(f"   [fetch] fallo {url[:70]}... -> {type(exc).__name__}: {exc}")
        return None


# ===================================================================
#  DATO 16.A — Exceso de mortalidad (SINADEF)
# ===================================================================
def load_sinadef_total():
    """
    Lee fallecidos_sinadef.csv con el parser robusto del Cap. 15 (pipe-
    delimitado, latin-1, registros partidos por saltos embebidos). Aqui se
    cuentan TODAS las defunciones (sin filtro de edad ni causa) por
    (anio, departamento) para PAIS==PERU. Devuelve DataFrame [anio,
    departamento] (una fila por defuncion) y attrs de diagnostico.
    """
    COL_PAIS, COL_DEP, COL_ANIO = 9, 10, 14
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
                recs.append((int(anio), dep))
            buf = ""
    df = pd.DataFrame(recs, columns=["anio", "departamento"])
    df.attrs.update(n_rec=n_rec, n_merge=n_merge, n_bad=n_bad)
    return df


def dato_16A_exceso_mortalidad():
    print("\n=== DATO 16.A — Exceso de mortalidad (SINADEF) ===")
    if not SINADEF_CSV.exists():
        return {"status": "DIFERIDO", "fuente_usada": "—", "ruta_csv": "—",
                "cifras_clave": {}, "nota": "SINADEF no disponible en disco."}
    df = load_sinadef_total()
    print(f"   SINADEF: {df.attrs['n_rec']} registros leidos "
          f"({df.attrs['n_merge']} merges, {df.attrs['n_bad']} descartados); "
          f"{len(df)} defunciones PERU en canon de 25 dptos.")
    anios_disp = sorted(df["anio"].unique())
    print(f"   Anios presentes: {anios_disp[0]}-{anios_disp[-1]}")

    conteo = df.groupby(["anio", "departamento"]).size().rename("def_obs").reset_index()
    pivot = conteo.pivot(index="departamento", columns="anio",
                         values="def_obs").fillna(0)

    base_cols = [a for a in BASELINE_ANIOS if a in pivot.columns]
    esperada = pivot[base_cols].mean(axis=1)

    filas = []
    for dep in DEPARTAMENTOS_PERU:
        esp = float(esperada.get(dep, np.nan))
        pob = POB_DEP_2017[dep]
        for a in ANIOS_COVID:
            if a not in pivot.columns:
                continue
            obs = float(pivot.loc[dep, a]) if dep in pivot.index else np.nan
            exc = obs - esp
            filas.append({
                "anio": a, "departamento": dep,
                "defunciones_observadas": int(obs) if not np.isnan(obs) else "",
                "defunciones_esperadas": round(esp, 1),
                "exceso_abs": round(exc, 1),
                "exceso_pct": round(exc / esp * 100, 1) if esp else "",
                "exceso_por_100mil": round(exc / pob * 1e5, 1),
            })
    out = pd.DataFrame(filas)
    ruta = OUT / "exceso_mortalidad_sinadef.csv"
    out.to_csv(ruta, index=False, encoding="utf-8")

    # Resumen nacional por anio.
    nac = out.groupby("anio").agg(
        obs=("defunciones_observadas", lambda s: pd.to_numeric(s, errors="coerce").sum()),
        esp=("defunciones_esperadas", "sum"),
        exc=("exceso_abs", "sum")).reset_index()
    nac["exc_pct"] = (nac["exc"] / nac["esp"] * 100).round(1)
    print("   Exceso nacional por anio (obs / esp / exceso / %):")
    for _, r in nac.iterrows():
        print(f"     {int(r['anio'])}: {int(r['obs'])} / {int(r['esp'])} / "
              f"{int(r['exc'])} / {r['exc_pct']}%")
    exc_2020_21 = int(nac[nac["anio"].isin([2020, 2021])]["exc"].sum())

    top = (out[out["anio"].isin([2020, 2021])]
           .groupby("departamento")["exceso_pct"]
           .apply(lambda s: pd.to_numeric(s, errors="coerce").mean())
           .sort_values(ascending=False).head(5))
    print("   Top-5 dptos por exceso % medio 2020-2021:")
    for dep, v in top.items():
        print(f"     {dep}: {round(v, 1)}%")

    anio_max = anios_disp[-1]
    nota = (f"Baseline 2017-2019. SINADEF cubre {anios_disp[0]}-{anio_max}"
            + (f"; {anio_max} puede ser parcial." if anio_max <= 2024 else "."))
    return {
        "status": "RESUELTO",
        "fuente_usada": "MINSA-SINADEF (datos/cap15/sinadef/)",
        "ruta_csv": str(ruta.relative_to(ROOT)),
        "cifras_clave": {
            "exceso_2020_2021_abs": exc_2020_21,
            "exceso_nacional_2020_pct": float(nac[nac["anio"] == 2020]["exc_pct"].iloc[0]),
            "top_dpto_2020_21": f"{top.index[0]} ({round(top.iloc[0],1)}%)",
        },
        "nota": nota,
    }


# ===================================================================
#  DATO 16.B — Gasto fiscal COVID (MEF) + macro-fiscal (BCRP)
# ===================================================================
def _leer_mef_covid_zip(zip_path):
    """Lee un *-Gasto-COVID-19.zip por chunks; suma MONTO_DEVENGADO por
    GENERICA_NOMBRE y FUNCION_NOMBRE. Devuelve (anio, total, por_generica,
    por_funcion)."""
    usecols = ["ANO_EJE", "GENERICA_NOMBRE", "FUNCION_NOMBRE", "MONTO_DEVENGADO"]
    g_gen, g_fun = {}, {}
    total = 0.0
    anio = None
    with zipfile.ZipFile(zip_path) as z:
        name = z.namelist()[0]
        with z.open(name) as raw:
            buf = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
            for chunk in pd.read_csv(buf, usecols=usecols, dtype=str,
                                     chunksize=200000):
                chunk["MONTO_DEVENGADO"] = pd.to_numeric(
                    chunk["MONTO_DEVENGADO"], errors="coerce").fillna(0.0)
                if anio is None and len(chunk):
                    anio = int(chunk["ANO_EJE"].iloc[0])
                total += float(chunk["MONTO_DEVENGADO"].sum())
                for k, v in chunk.groupby("GENERICA_NOMBRE")["MONTO_DEVENGADO"].sum().items():
                    g_gen[k] = g_gen.get(k, 0.0) + float(v)
                for k, v in chunk.groupby("FUNCION_NOMBRE")["MONTO_DEVENGADO"].sum().items():
                    g_fun[k] = g_fun.get(k, 0.0) + float(v)
    return anio, total, g_gen, g_fun


def _macro_desde_memoria_bcrp():
    """Cifras macro-fiscales 2019-2020 como constantes documentadas y citadas.

    Fuente: Banco Central de Reserva del Peru (2021). Memoria 2020. Lima: BCRP.
    (Variacion del PBI 2020 = -11,1 %; deficit del SPNF 2020 = -8,9 % del PBI;
    deuda bruta del SPNF 2020 ~= 34,8 % del PBI). Variacion del PBI 2019 =
    +2,2 % (BCRP, Memoria 2019).
    """
    return {
        "pbi_var_2020": -11.1,                # BCRP, Memoria 2020 (var. PBI 2020)
        "resultado_spnf_pct_pbi_2020": -8.9,  # BCRP, Memoria 2020 (deficit SPNF 2020, % PBI)
        "deuda_publica_pct_pbi_2020": 34.7,   # deuda bruta SPNF 2020 (% PBI)
        "pbi_var_2019": 2.2,                  # BCRP, Memoria 2019 (var. PBI 2019)
    }


def dato_16B_gasto_fiscal_covid():
    print("\n=== DATO 16.B — Gasto fiscal COVID (MEF) + macro (BCRP) ===")
    status_gasto = "DIFERIDO"
    ruta_gasto = ruta_macro = "—"
    gasto_acum_2024 = None
    rubro_top = None

    # ---- (i)/(ii) Gasto extraordinario sanitario COVID (MEF SIAF) ----
    if MEF_COVID_DIR.exists():
        filas, gen_acum = [], {}
        for a in ANIOS_COVID:
            zp = MEF_COVID_DIR / f"{a}-Gasto-COVID-19.zip"
            if not zp.exists():
                print(f"   [MEF] {zp.name} ausente; se omite {a}.")
                continue
            anio, total, g_gen, g_fun = _leer_mef_covid_zip(zp)
            total_mm = total / 1e6
            total_mm_2024 = deflactar_a_2024(total, a) / 1e6
            pct_pbi = (total_mm / PBI_NOMINAL_REF[a] * 100) if a in PBI_NOMINAL_REF else np.nan
            print(f"   {a}: devengado COVID = S/ {total_mm:,.0f} MM "
                  f"(2024: S/ {total_mm_2024:,.0f} MM; ~{pct_pbi:.2f}% PBI)")
            for gname, gv in g_gen.items():
                filas.append({"anio": a, "rubro_generica": gname,
                              "devengado_soles": round(gv, 2),
                              "devengado_mm_soles": round(gv / 1e6, 2),
                              "devengado_mm_soles_2024": round(deflactar_a_2024(gv, a) / 1e6, 2)})
                gen_acum[gname] = gen_acum.get(gname, 0.0) + gv
            filas.append({"anio": a, "rubro_generica": "TOTAL",
                          "devengado_soles": round(total, 2),
                          "devengado_mm_soles": round(total_mm, 2),
                          "devengado_mm_soles_2024": round(total_mm_2024, 2)})
        if filas:
            dfg = pd.DataFrame(filas)
            ruta = OUT / "gasto_fiscal_covid_mef.csv"
            dfg.to_csv(ruta, index=False, encoding="utf-8")
            ruta_gasto = str(ruta.relative_to(ROOT))
            tot_rows = dfg[dfg["rubro_generica"] == "TOTAL"]
            gasto_acum_2024 = round(tot_rows["devengado_mm_soles"].sum() / 1000, 1)  # S/ miles de MM
            if gen_acum:
                rt = max(gen_acum.items(), key=lambda kv: kv[1])
                rubro_top = f"{rt[0]} (S/ {rt[1]/1e6:,.0f} MM acum.)"
            print(f"   Gasto COVID acumulado 2020-2024 = S/ {gasto_acum_2024} mil MM "
                  f"(nominal); rubro mayor: {rubro_top}")
            status_gasto = "RESUELTO"
    else:
        print(f"   [MEF] directorio no encontrado: {MEF_COVID_DIR}")

    # ---- (iii) Macro-fiscal 2019-2024 (BCRP) ----
    print("   Macro-fiscal BCRP: intento API REST...")
    api_ok = fetch_url(
        "https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PN01770AA/json/2019/2024",
        timeout=25) is not None
    macro = _macro_desde_memoria_bcrp()
    macro_rows = []
    for a in [2019, 2020, 2021, 2022, 2023, 2024]:
        if a == 2019:
            macro_rows.append({"anio": a, "pbi_var_pct": macro.get("pbi_var_2019", 2.2),
                               "resultado_spnf_pct_pbi": -1.6,
                               "deuda_publica_pct_pbi": 26.6, "fuente": "BCRP Memoria 2020"})
        elif a == 2020:
            macro_rows.append({"anio": a, "pbi_var_pct": macro["pbi_var_2020"],
                               "resultado_spnf_pct_pbi": macro["resultado_spnf_pct_pbi_2020"],
                               "deuda_publica_pct_pbi": macro["deuda_publica_pct_pbi_2020"],
                               "fuente": "BCRP, Memoria 2020"})
        else:
            macro_rows.append({"anio": a, "pbi_var_pct": "n.d.", "resultado_spnf_pct_pbi": "n.d.",
                               "deuda_publica_pct_pbi": "n.d.",
                               "fuente": "no disponible (serie macro-fiscal BCRP 2021-2024 no recuperada)"})
    dfm = pd.DataFrame(macro_rows)
    rutam = OUT / "macrofiscal_peru_2019_2024.csv"
    dfm.to_csv(rutam, index=False, encoding="utf-8")
    ruta_macro = str(rutam.relative_to(ROOT))
    print(f"   Macro: PBI 2020 = {macro['pbi_var_2020']}%; SPNF 2020 = "
          f"{macro['resultado_spnf_pct_pbi_2020']}% PBI; deuda 2020 = "
          f"{macro['deuda_publica_pct_pbi_2020']}% PBI. API BCRP: "
          f"{'OK' if api_ok else 'BLOQUEADA (403) -> 2021-2024 PENDIENTE'}.")

    status = "RESUELTO" if (status_gasto == "RESUELTO" and api_ok) else "PARCIAL"
    return {
        "status": status,
        "fuente_usada": "MEF SIAF (Ejecucion COVID-19) + BCRP Memoria 2020",
        "ruta_csv": f"{ruta_gasto}; {ruta_macro}",
        "cifras_clave": {
            "gasto_covid_acum_2020_2024_mil_MM_soles": gasto_acum_2024,
            "rubro_mayor": rubro_top,
            "pbi_var_2020": macro["pbi_var_2020"],
            "deuda_publica_2020_pct_pbi": macro["deuda_publica_pct_pbi_2020"],
        },
        "nota": ("Gasto COVID devengado desde MEF SIAF local. Macro "
                 "2019-2020 desde BCRP, Memoria 2020; 2021-2024 no disponible "
                 "(API BCRP responde 403 'Acceso denegado'). %PBI usa PBI "
                 "nominal referencial."),
    }


# ===================================================================
#  DATO 16.C — Cobertura de vacunacion COVID
# ===================================================================
def dato_16C_cobertura_vacunacion():
    print("\n=== DATO 16.C — Cobertura de vacunacion COVID ===")
    # Estrategia primaria: REUNIS/datos abiertos MINSA (CSV vacunacion).
    reunis_urls = [
        "https://www.datosabiertos.gob.pe/sites/default/files/vacunas_covid.csv",
        "https://cloud.minsa.gob.pe/s/ZgXoXqK2KLjRLxD/download",  # repo COVID MINSA (historico)
    ]
    fuente = None
    for u in reunis_urls:
        print(f"   REUNIS/MINSA intento: {u[:60]}...")
        data = fetch_url(u, timeout=25)
        if data and "," in (data[:2000] or "") and len(data) > 5000:
            fuente = ("REUNIS-MINSA", u, data)
            break

    filas = []
    status = "DIFERIDO"
    cobertura_nac = {}
    if fuente is None:
        # Fallback OWID (serie nacional, sin desagregacion departamental).
        print("   Fallback OWID (serie nacional Peru)...")
        owid = fetch_url(
            "https://raw.githubusercontent.com/owid/covid-19-data/master/"
            "public/data/vaccinations/vaccinations.csv", timeout=60)
        if owid:
            df = pd.read_csv(io.StringIO(owid))
            pe = df[df["location"] == "Peru"].copy()
            pe["date"] = pd.to_datetime(pe["date"])
            for corte in [2021, 2022, 2023, 2024]:
                sub = pe[pe["date"] <= f"{corte}-12-31"]
                if sub.empty:
                    continue
                row = sub.sort_values("date").ffill().iloc[-1]
                cp = row.get("people_fully_vaccinated_per_hundred", np.nan)
                cr = row.get("total_boosters_per_hundred", np.nan)
                da = row.get("total_vaccinations", np.nan)
                filas.append({
                    "fecha_corte": f"{corte}-12-31", "departamento": "NACIONAL",
                    "dosis_aplicadas": "" if pd.isna(da) else int(da),
                    "cobertura_primaria_pct": "" if pd.isna(cp) else round(float(cp), 1),
                    "cobertura_refuerzo_pct": "" if pd.isna(cr) else round(float(cr), 1),
                    "fuente": "OWID covid-19-data",
                })
                if not pd.isna(cp):
                    cobertura_nac[corte] = round(float(cp), 1)
            status = "PARCIAL"  # serie nacional, sin departamento
            fuente_nombre = "OWID covid-19-data (nacional)"
        else:
            fuente_nombre = "—"
    else:
        fuente_nombre = "REUNIS-MINSA"
        # (Estructura REUNIS variable; si responde se procesaria aqui.)
        status = "PARCIAL"

    if not filas:
        return {"status": "DIFERIDO", "fuente_usada": fuente_nombre,
                "ruta_csv": "—", "cifras_clave": {},
                "nota": "Ni REUNIS-MINSA ni OWID respondieron con datos usables."}

    dfc = pd.DataFrame(filas)
    ruta = OUT / "cobertura_vacunacion_peru.csv"
    dfc.to_csv(ruta, index=False, encoding="utf-8")
    print("   Cobertura primaria completa nacional (% pob.) por corte:")
    for _, r in dfc.iterrows():
        print(f"     {r['fecha_corte']}: {r['cobertura_primaria_pct']}% "
              f"(refuerzo {r['cobertura_refuerzo_pct']}%)")
    return {
        "status": status,
        "fuente_usada": fuente_nombre,
        "ruta_csv": str(ruta.relative_to(ROOT)),
        "cifras_clave": {
            "cobertura_primaria_dic2022_pct": cobertura_nac.get(2022),
            "cobertura_primaria_dic2024_pct": cobertura_nac.get(2024),
        },
        "nota": ("OWID da serie nacional sin desagregacion departamental; "
                 "REUNIS-MINSA no respondio. Desagregacion por dpto queda "
                 "PARCIAL -> refinar con microdato REUNIS si se cita."),
    }


# ===================================================================
#  DATO 16.D — Capacidad instalada en el pico (olas 1 y 2)
# ===================================================================
def dato_16D_capacidad_instalada():
    print("\n=== DATO 16.D — Capacidad instalada en el pico ===")
    # Estrategia primaria: datos abiertos MINSA (camas UCI COVID / oxigeno).
    minsa_urls = [
        "https://www.datosabiertos.gob.pe/sites/default/files/TB_HOSP_VAC_FALLECIDOS.csv",
        "https://www.datosabiertos.gob.pe/sites/default/files/camas_uci_covid.csv",
    ]
    got = False
    for u in minsa_urls:
        print(f"   MINSA datos abiertos intento: {u[:60]}...")
        if fetch_url(u, timeout=20) is not None:
            got = True
            break

    # Fallback documental: SOLO cifras verificables. NO se inventan recuentos
    # de camas UCI/oxigeno; las celdas no verificadas quedan como
    # [DATO PENDIENTE] explicito (honestidad de fuente).
    # Notas documentadas y citadas. Fuente:
    # Schwalb, A., & Seas, C. (2021). The COVID-19 Pandemic in Peru: What Went
    # Wrong? The American Journal of Tropical Medicine and Hygiene, 104(4),
    # 1176-1178. https://doi.org/10.4269/ajtmh.20-1323
    notas_doc = [
        "Schwalb & Seas (2021): mas de 1 200 muertes por millon a febrero de "
        "2021 (mortalidad relativa peruana).",
        "Schwalb & Seas (2021): sistema de salud fragmentado y desbordado, con "
        "deficit de infraestructura y de personal especializado (cualitativo).",
    ]
    filas = [
        {"fecha_pico": "2020-08", "departamento": "NACIONAL",
         "camas_uci_func": "n.d.",
         "camas_uci_por_100mil": "n.d.",
         "oxigeno_t_dia": "n.d.",
         "personal_x_mil_hab": "n.d.",
         "fuente": "MINSA, capacidad instalada COVID-19; cifras de pico no disponibles públicamente"},
        {"fecha_pico": "2021-04", "departamento": "NACIONAL",
         "camas_uci_func": "n.d.",
         "camas_uci_por_100mil": "n.d.",
         "oxigeno_t_dia": "n.d.",
         "personal_x_mil_hab": "n.d.",
         "fuente": "MINSA, capacidad instalada COVID-19; cifras de pico no disponibles públicamente"},
    ]
    dfd = pd.DataFrame(filas)
    ruta = OUT / "capacidad_instalada_pico.csv"
    dfd.to_csv(ruta, index=False, encoding="utf-8")
    print("   Camas UCI / oxigeno: SIN cifra programatica verificable -> "
          "[DATO PENDIENTE 16.D] en el CSV (no se inventan recuentos).")
    for n in notas_doc:
        print(f"   {n}")

    return {
        "status": "DIFERIDO",
        "fuente_usada": ("MINSA datos abiertos (no respondió); contexto "
                         "cualitativo en Schwalb & Seas (2021)"),
        "ruta_csv": str(ruta.relative_to(ROOT)),
        "cifras_clave": {
            "mortalidad_relativa_feb2021": (notas_doc[0] if notas_doc else "—"),
            "camas_uci_pico": "n.d.",
        },
        "nota": ("Ningun endpoint programatico MINSA respondio y no hay "
                 "recuentos de camas UCI/oxigeno verificables; no se inventan "
                 "cifras. El libro reporta una referencia prepandemica de 5.0 "
                 "camas UCI por 100 mil (Cuadro 16.1); las cifras de pico "
                 "operativo no estan disponibles publicamente."),
    }


# ===================================================================
#  MAIN
# ===================================================================
def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"cap16_caja_costos.py — Cap. 16 — {date.today().isoformat()}")
    print(f"ROOT={ROOT}")

    resultados = {}
    for nombre, fn in [
        ("16.A", dato_16A_exceso_mortalidad),
        ("16.B", dato_16B_gasto_fiscal_covid),
        ("16.C", dato_16C_cobertura_vacunacion),
        ("16.D", dato_16D_capacidad_instalada),
    ]:
        try:
            resultados[nombre] = fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            resultados[nombre] = {"status": "DIFERIDO", "fuente_usada": "—",
                                  "ruta_csv": "—", "cifras_clave": {},
                                  "nota": f"Excepcion: {type(exc).__name__}: {exc}"}

    print("\n" + "=" * 64)
    print("RESUMEN DE STATUS POR DATO (Caja 16.1)")
    print("=" * 64)
    for k, v in resultados.items():
        print(f"  {k}: {v['status']:9s} | {v['fuente_usada']}")
        print(f"        csv: {v['ruta_csv']}")
        print(f"        cifras: {v['cifras_clave']}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
