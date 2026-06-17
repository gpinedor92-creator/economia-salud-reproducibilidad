"""
cap10_caja_umbral.py
Caja 10.1 — PIB per capita Peru 2015-2024.

Proposito
---------
Generar la serie del PIB per capita peruano 2015-2024 en USD corrientes
y en USD a paridad de poder adquisitivo (PPP), junto con los umbrales
operativos 1x y 3x PIB pc segun la regla WHO-CHOICE (regla que la
revision de Bertram et al. 2016 ya no recomienda; la cifra se reporta
como insumo descriptivo, no como recomendacion normativa). La serie
alimenta la Caja 10.1 del Cap. 10 del libro "Economia de la Salud".

Fuentes
-------
World Bank Development Indicators (WDI) via REST API publica:
  https://api.worldbank.org/v2/country/PER/indicator/<INDICATOR>?date=2015:2024&format=json

Indicadores:
  - NY.GDP.PCAP.CD       PIB per capita, USD corrientes.
  - NY.GDP.PCAP.PP.CD    PIB per capita, USD PPP corrientes.

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

# Constantes ----------------------------------------------------------

from config import OUT_DIR
OUT_CSV = OUT_DIR / "pib_pc_peru_2015_2024.csv"
OUT_MD = OUT_DIR / "_caja_10_1_pib_pc.md"

COUNTRY = "PER"
START = 2015
END = 2024

INDICATORS = {
    "NY.GDP.PCAP.CD": "PIB pc USD corrientes",
    "NY.GDP.PCAP.PP.CD": "PIB pc USD PPP corrientes",
}

WDI_URL_TEMPLATE = (
    "https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"
    "?date={start}:{end}&format=json&per_page=100"
)


# WDI fetcher ---------------------------------------------------------

def fetch_wdi(
    indicator: str,
    country: str = COUNTRY,
    start: int = START,
    end: int = END,
    timeout: int = 60,
    retries: int = 2,
) -> dict[int, float | None]:
    """Consulta la WDI API de World Bank y retorna {year: value}.

    Retorna un dict con todas las claves en ``range(start, end+1)``,
    con valor ``None`` para anos no reportados. La WDI puede tener
    valores None para los anos mas recientes si el dato aun no se
    ha publicado.

    Hace hasta ``retries`` reintentos en caso de timeout de red
    (la WDI api ocasionalmente tarda mas de 30s en responder).

    Lanza ``RuntimeError`` con prefijo ``B1_API_FAIL`` ante cualquier
    error de red o de formato de respuesta tras agotar reintentos.
    """
    url = WDI_URL_TEMPLATE.format(
        country=country, indicator=indicator, start=start, end=end
    )
    raw: bytes | None = None
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "claude-code-cap10/1.0 (econ-salud-libro)"
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            last_exc = exc
            print(
                f"  intento {attempt + 1}/{retries + 1} fallo: {exc}",
                file=sys.stderr,
            )
    if raw is None:
        raise RuntimeError(
            f"B1_API_FAIL fetch {indicator}: {last_exc}"
        ) from last_exc

    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"B1_API_FAIL json {indicator}: {exc}"
        ) from exc

    if not isinstance(payload, list) or len(payload) < 2:
        raise RuntimeError(
            f"B1_API_FAIL payload {indicator}: estructura inesperada"
        )

    meta, rows = payload[0], payload[1]
    if not isinstance(rows, list):
        raise RuntimeError(
            f"B1_API_FAIL payload {indicator}: filas no son lista"
        )

    out: dict[int, float | None] = {y: None for y in range(start, end + 1)}
    for row in rows:
        if not isinstance(row, dict):
            continue
        date_str = row.get("date")
        value = row.get("value")
        try:
            year = int(date_str)
        except (TypeError, ValueError):
            continue
        if start <= year <= end:
            out[year] = float(value) if value is not None else None
    return out


# Renderers -----------------------------------------------------------

def fmt_usd(value: float | None) -> str:
    """Formato moneda USD con separadores de miles y 0 decimales."""
    if value is None:
        return "—"
    return f"{value:,.0f}"


def render_md(
    series_usd: dict[int, float | None],
    series_ppp: dict[int, float | None],
    last_year_with_data: int,
) -> str:
    """Construye el markdown de la Caja 10.1 con tabla y cifras."""
    today = date.today().isoformat()

    # Promedios del lustro 2020-2024 y de todo el rango 2015-2024,
    # ignorando None.
    def _avg(series: dict[int, float | None], years: list[int]) -> float | None:
        vals = [series[y] for y in years if series.get(y) is not None]
        return sum(vals) / len(vals) if vals else None

    full_years = list(range(START, END + 1))
    lustro_years = list(range(2020, 2025))

    avg_usd_full = _avg(series_usd, full_years)
    avg_usd_lustro = _avg(series_usd, lustro_years)
    avg_ppp_full = _avg(series_ppp, full_years)
    avg_ppp_lustro = _avg(series_ppp, lustro_years)

    last_usd = series_usd.get(last_year_with_data)
    last_ppp = series_ppp.get(last_year_with_data)
    umbral_1x = last_usd
    umbral_3x = (last_usd * 3) if last_usd is not None else None

    lines: list[str] = []
    lines.append(
        "# Caja 10.1 — Insumo cuantitativo: PIB per capita Peru 2015-2024"
    )
    lines.append("")
    lines.append(
        "_Generado por_ `codigo/python/cap10_caja_umbral.py` "
        "_(repositorio de reproducibilidad)_."
    )
    lines.append("")
    lines.append(
        "Serie del PIB per cápita peruano (Caja 10.1) para evaluar los "
        "umbrales operativos 1x-3x PIB pc de la regla WHO-CHOICE."
    )
    lines.append("")

    # Tabla
    lines.append("## Tabla de la serie")
    lines.append("")
    lines.append(
        "| Anio | PIB pc USD corrientes | PIB pc USD PPP | "
        "Umbral 1x PIB pc (USD) | Umbral 3x PIB pc (USD) |"
    )
    lines.append(
        "|------|-----------------------|-----------------|"
        "------------------------|------------------------|"
    )
    for year in full_years:
        v_usd = series_usd.get(year)
        v_ppp = series_ppp.get(year)
        u1 = v_usd
        u3 = (v_usd * 3) if v_usd is not None else None
        lines.append(
            f"| {year} | {fmt_usd(v_usd)} | {fmt_usd(v_ppp)} | "
            f"{fmt_usd(u1)} | {fmt_usd(u3)} |"
        )
    lines.append("")

    # Resumen
    lines.append("## Resumen analitico")
    lines.append("")
    lines.append(
        f"- **Ultimo anio con dato no nulo (USD corrientes):** "
        f"{last_year_with_data} -> {fmt_usd(last_usd)} USD."
    )
    lines.append(
        f"- **Ultimo anio con dato no nulo (USD PPP):** "
        f"{last_year_with_data} -> {fmt_usd(last_ppp)} USD PPP."
    )
    lines.append(
        f"- **Promedio 2015-2024 (USD corrientes):** "
        f"{fmt_usd(avg_usd_full)} USD."
    )
    lines.append(
        f"- **Promedio 2020-2024 (USD corrientes):** "
        f"{fmt_usd(avg_usd_lustro)} USD."
    )
    lines.append(
        f"- **Promedio 2015-2024 (USD PPP):** "
        f"{fmt_usd(avg_ppp_full)} USD PPP."
    )
    lines.append(
        f"- **Promedio 2020-2024 (USD PPP):** "
        f"{fmt_usd(avg_ppp_lustro)} USD PPP."
    )
    lines.append(
        f"- **Umbral nominal 1x PIB pc, {last_year_with_data}:** "
        f"{fmt_usd(umbral_1x)} USD por AVAC ganado."
    )
    lines.append(
        f"- **Umbral nominal 3x PIB pc, {last_year_with_data}:** "
        f"{fmt_usd(umbral_3x)} USD por AVAC ganado."
    )
    lines.append("")

    # Fuente APA
    lines.append("## Fuente")
    lines.append("")
    lines.append(
        f"World Bank. ({date.today().year}). *World Development "
        "Indicators*: GDP per capita (current US$), Peru, "
        "indicador NY.GDP.PCAP.CD; GDP per capita, PPP (current "
        "international $), indicador NY.GDP.PCAP.PP.CD. "
        "Washington, D.C.: World Bank. Recuperado de "
        "https://databank.worldbank.org/source/world-development-indicators "
        f"(consulta automatizada via API REST publica el {today})."
    )
    lines.append("")

    # Limitaciones
    lines.append("## Limitaciones y notas")
    lines.append("")
    lines.append(
        "1. **USD corrientes vs. PPP.** La cifra USD corrientes refleja "
        "el tipo de cambio nominal del anio. La cifra PPP corrige por "
        "diferencias en el poder adquisitivo entre paises y es la "
        "metrica preferida para comparaciones internacionales del "
        "estandar de vida. Para la regla WHO-CHOICE original (Commission "
        "on Macroeconomics and Health 2001), la cifra en USD corrientes "
        "es la utilizada en los textos canonicos."
    )
    lines.append("")
    lines.append(
        "2. **Vigencia del dato.** WDI publica con rezago: anos muy "
        "recientes pueden aparecer como `—` en la tabla si no han sido "
        "reportados aun por el Banco Mundial. La cifra del ultimo anio "
        "con dato debe interpretarse como la mejor estimacion disponible "
        "al momento de generar este artefacto."
    )
    lines.append("")
    lines.append(
        "3. **Lectura normativa.** La regla 1x-3x PIB pc fue retirada como "
        "recomendacion operativa por la OMS tras la revision de Bertram "
        "et al. (2016, Bull WHO 94(12):925-930, DOI 10.2471/BLT.15.164418). "
        "Las cifras 1x y 3x se reportan aqui como insumo descriptivo "
        "del Cap. 10 §10.5 y de la Caja 10.1, no como recomendacion "
        "normativa. La discusion critica vive en el manuscrito; este "
        "artefacto solo provee el dato."
    )
    lines.append("")
    lines.append(
        "4. **Limitación documentada.** Fallback a la serie BCRP "
        "(https://estadisticas.bcrp.gob.pe, BCRP 04978: \"PBI per "
        "capita\") no implementado en esta version del script: requiere "
        "acceso autenticado o export manual de SUNAT/BCRP no "
        "automatizable desde una API REST publica. Si WDI fallara, "
        "el script aborta con codigo `B1_API_FAIL`."
    )
    lines.append("")
    return "\n".join(lines)


# Main ----------------------------------------------------------------

def main() -> int:
    """Ejecuta consulta WDI y genera CSV + MD."""
    print(f"cap10_caja_umbral.py - Caja 10.1 PIB pc Peru {START}-{END}")
    print(f"  CSV out: {OUT_CSV}")
    print(f"  MD  out: {OUT_MD}")
    print()

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)

    # Consultar WDI
    series: dict[str, dict[int, float | None]] = {}
    for indicator, label in INDICATORS.items():
        print(f"Consultando WDI {indicator} ({label})...")
        try:
            series[indicator] = fetch_wdi(indicator)
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        n_nulls = sum(1 for v in series[indicator].values() if v is None)
        print(
            f"  OK; {END - START + 1} anos solicitados, "
            f"{n_nulls} con valor None."
        )

    series_usd = series["NY.GDP.PCAP.CD"]
    series_ppp = series["NY.GDP.PCAP.PP.CD"]

    # Ultimo anio con dato no nulo en USD corrientes
    last_year_with_data = max(
        (y for y in series_usd if series_usd[y] is not None),
        default=END,
    )
    print()
    print(f"Ultimo anio con dato no nulo (USD corrientes): {last_year_with_data}")

    # Escribir CSV
    with OUT_CSV.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["year", "gdp_pc_usd", "gdp_pc_usd_ppp",
             "umbral_1x_usd", "umbral_3x_usd"]
        )
        for year in range(START, END + 1):
            v_usd = series_usd.get(year)
            v_ppp = series_ppp.get(year)
            u1 = v_usd if v_usd is not None else ""
            u3 = (v_usd * 3) if v_usd is not None else ""
            writer.writerow(
                [year,
                 v_usd if v_usd is not None else "",
                 v_ppp if v_ppp is not None else "",
                 u1, u3]
            )
    print(f"CSV escrito: {OUT_CSV} ({OUT_CSV.stat().st_size} bytes)")

    # Escribir MD
    md_text = render_md(series_usd, series_ppp, last_year_with_data)
    OUT_MD.write_text(md_text, encoding="utf-8")
    print(f"MD escrito : {OUT_MD} ({OUT_MD.stat().st_size} bytes)")

    # Quick-look stdout
    print()
    print("--- Quick-look (USD corrientes) ---")
    for year in range(START, END + 1):
        v = series_usd.get(year)
        s = f"{v:,.2f}" if v is not None else "None"
        print(f"  {year}: {s}")
    print()
    print("--- Quick-look (USD PPP) ---")
    for year in range(START, END + 1):
        v = series_ppp.get(year)
        s = f"{v:,.2f}" if v is not None else "None"
        print(f"  {year}: {s}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
