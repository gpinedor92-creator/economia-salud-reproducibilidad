"""
cap08_caja_cuentas.py — Cap. 8

Descarga del World Bank WDI API REST (que republica GHED + SCI) los
indicadores requeridos por la Caja 8.1 del Cap. 8 y por los datos
de §8.2.2, §8.3.5, §8.5.2. Produce dos CSVs:
- cap08_wb_raw.csv (long format: country, year, indicator, value)
- cap08_sintesis.csv (resumen por indicador y entidad, último año)

Indicadores:
- SH.XPD.CHEX.GD.ZS  Current health expenditure (% of GDP)
- SH.XPD.CHEX.PC.CD  CHE per capita, current US$
- SH.XPD.CHEX.PP.CD  CHE per capita, PPP (current international $)
- SH.XPD.OOPC.CH.ZS  Out-of-pocket expenditure (% of CHE)
- SH.UHC.SRVS.CV.XD  UHC service coverage index
- SH.XPD.GHED.GD.ZS  Domestic general government health expenditure
                     (% of GDP)

Entidades:
- PER  Perú
- LCN  Latin America & Caribbean (todos)
- OED  OECD members

Código de reproducibilidad de «Economía de la Salud».
"""

import csv
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from config import DATA_DIR, OUT_DIR

CACHE_DIR = DATA_DIR / "cap08"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

INDICATORS = {
    "SH.XPD.CHEX.GD.ZS": "CHE_pct_GDP",
    "SH.XPD.CHEX.PC.CD": "CHE_pc_USD",
    "SH.XPD.CHEX.PP.CD": "CHE_pc_PPP",
    "SH.XPD.OOPC.CH.ZS": "OOP_pct_CHE",
    "SH.XPD.GHED.GD.ZS": "GHED_pct_GDP",
}

ENTITIES = ["PER", "LCN", "OED"]

YEAR_RANGE = "2000:2023"

BASE_URL = "https://api.worldbank.org/v2/country/{country}/indicator/{ind}"

# SCI viene de WHO GHO directamente porque el WB WDI descontinuó
# SH.UHC.SRVS.CV.XD ("The indicator was not found. It may have
# been deleted or archived"). WHO GHO publica el indicador como
# UHC_INDEX_REPORTED, con dimensiones COUNTRY y agregados regionales
# WB_LAC, WB_HI, AMR, GLOBAL.
GHO_URL_SCI = "https://ghoapi.azureedge.net/api/UHC_INDEX_REPORTED"
GHO_ENTITY_MAP = {
    "PER": "PER",
    "LCN": "WB_LAC",  # Latin America & Caribbean (WB classification)
    "OED": "WB_HI",   # High income (WB classification, proxy de OECD)
}


def fetch_wb_indicator(country: str, indicator: str, retries: int = 3, sleep_s: float = 1.5):
    """Fetch a single (country, indicator) series from WB WDI API.

    Returns a list of (year, value) tuples, sorted ascending. Missing
    values are skipped. Returns empty list on persistent failure."""
    url = (
        BASE_URL.format(country=country, ind=indicator)
        + f"?format=json&date={YEAR_RANGE}&per_page=200"
    )
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            if not isinstance(payload, list) or len(payload) < 2:
                raise ValueError(f"Respuesta inesperada de WB API para {country} {indicator}")
            rows = payload[1] or []
            out = []
            for row in rows:
                year = int(row.get("date"))
                val = row.get("value")
                if val is not None:
                    out.append((year, float(val)))
            out.sort(key=lambda t: t[0])
            return out
        except (urllib.error.URLError, json.JSONDecodeError, ValueError, TimeoutError) as e:
            last_err = e
            print(f"  Intento {attempt}/{retries} falló para {country}/{indicator}: {e}", file=sys.stderr)
            time.sleep(sleep_s * attempt)
    print(f"  ABANDONADO {country}/{indicator}: {last_err}", file=sys.stderr)
    return []


def fetch_who_gho_sci(retries: int = 3, sleep_s: float = 1.5):
    """Fetch UHC SCI (UHC_INDEX_REPORTED) from WHO GHO API.

    Returns dict {spatial_dim: [(year, value), ...]} con todas las
    entidades publicadas (países y agregados). Caller filtra las
    entidades que necesita vía GHO_ENTITY_MAP."""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(GHO_URL_SCI, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            rows = payload.get("value", [])
            if not rows:
                raise ValueError("WHO GHO payload sin filas para UHC_INDEX_REPORTED")
            out: dict = {}
            for r in rows:
                sd = r.get("SpatialDim")
                yr = r.get("TimeDim")
                val = r.get("NumericValue")
                if sd is None or yr is None or val is None:
                    continue
                out.setdefault(sd, []).append((int(yr), float(val)))
            for sd in out:
                out[sd].sort(key=lambda t: t[0])
            return out
        except (urllib.error.URLError, json.JSONDecodeError, ValueError, TimeoutError) as e:
            last_err = e
            print(f"  Intento {attempt}/{retries} WHO GHO SCI falló: {e}", file=sys.stderr)
            time.sleep(sleep_s * attempt)
    print(f"  ABANDONADO WHO GHO SCI: {last_err}", file=sys.stderr)
    return {}


def main():
    raw_rows = []  # (country, year, indicator_code, indicator_short, value)
    print(f"Descargando {len(INDICATORS)} indicadores × {len(ENTITIES)} entidades del WB WDI API...")
    for country in ENTITIES:
        for ind_code, ind_short in INDICATORS.items():
            print(f"  {country} / {ind_code} ({ind_short})")
            series = fetch_wb_indicator(country, ind_code)
            for year, val in series:
                raw_rows.append((country, year, ind_code, ind_short, val))

    print(f"\nDescargando UHC_INDEX_REPORTED desde WHO GHO API...")
    gho_data = fetch_who_gho_sci()
    for wb_code, gho_code in GHO_ENTITY_MAP.items():
        series = gho_data.get(gho_code, [])
        print(f"  {wb_code} <- WHO GHO {gho_code}: {len(series)} valores")
        for year, val in series:
            raw_rows.append((wb_code, year, "WHO_UHC_INDEX_REPORTED", "SCI", val))

    raw_path = CACHE_DIR / "cap08_wb_raw.csv"
    with raw_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["country", "year", "indicator_code", "indicator", "value"])
        for r in raw_rows:
            w.writerow(r)
    print(f"\nEscrito: {raw_path} ({len(raw_rows)} filas)")

    # Tabla síntesis: último año disponible por (country, indicator)
    sintesis = {}
    for country, year, ind_code, ind_short, val in raw_rows:
        key = (country, ind_short)
        if key not in sintesis or sintesis[key][0] < year:
            sintesis[key] = (year, val)

    sint_path = OUT_DIR / "cap08_sintesis.csv"
    with sint_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["country", "indicator", "year", "value"])
        for (country, ind_short), (year, val) in sorted(sintesis.items()):
            w.writerow([country, ind_short, year, val])
    print(f"Escrito: {sint_path} ({len(sintesis)} filas)")

    # Resumen a stdout para los datos clave
    print("\n=== RESUMEN DATOS CLAVE ===")
    for country in ENTITIES:
        print(f"\n[{country}]")
        for ind_short in ["CHE_pct_GDP", "CHE_pc_PPP", "OOP_pct_CHE", "SCI", "GHED_pct_GDP"]:
            key = (country, ind_short)
            if key in sintesis:
                year, val = sintesis[key]
                print(f"  {ind_short} ({year}): {val:.2f}")
            else:
                print(f"  {ind_short}: SIN DATOS")

    # Serie OOP Perú completa (para DATO_OOP)
    print("\n=== SERIE OOP PERÚ (% CHE) ===")
    oop_peru = [(y, v) for c, y, ic, isn, v in raw_rows if c == "PER" and isn == "OOP_pct_CHE"]
    oop_peru.sort()
    for year, val in oop_peru:
        print(f"  {year}: {val:.2f}")

    # Serie SCI Perú (para DATO_SCI)
    print("\n=== SERIE SCI PERÚ ===")
    sci_peru = [(y, v) for c, y, ic, isn, v in raw_rows if c == "PER" and isn == "SCI"]
    sci_peru.sort()
    for year, val in sci_peru:
        print(f"  {year}: {val:.2f}")


if __name__ == "__main__":
    main()
