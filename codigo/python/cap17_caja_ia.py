# -*- coding: utf-8 -*-
"""
cap17_caja_ia.py
Caja 17.1 del Cap. 17 — Inteligencia artificial aplicada al SIS y EsSalud
(2026–2030).

Consolida el inventario estructurado de casos de uso de IA en los dos
grandes financiadores-prestadores públicos del Perú (SIS y EsSalud) y la
infraestructura habilitante, los organiza por dimensiones (institución,
palanca de valor, madurez, riesgo de equidad), y exporta el inventario
plano, la matriz de priorización (institución × palanca) y el detalle de
equidad algorítmica.

Cualitativo-estructurador (no de microdatos). Auto-contenido e idempotente:
ejecutar dos veces produce exactamente el mismo output. Poblar el inventario
`CASOS` con nuevos hallazgos tiene bajo costo (añadir un dict).

Horizonte 2026–2030: el inventario mezcla casos ya documentados (EsSalud)
con oportunidades concretas y verificables aún no desplegadas (SIS),
conforme al diseño prospectivo de la caja. Las fuentes de cada caso se
listan en el campo `fuente`/`url` del inventario.

Código de reproducibilidad de «Economía de la Salud».
"""

import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from config import OUT_DIR

CSV_CASOS = OUT_DIR / "cap17_casos_uso_ia.csv"
CSV_MATRIZ = OUT_DIR / "cap17_matriz_priorizacion.csv"
CSV_EQUIDAD = OUT_DIR / "cap17_indicadores_equidad.csv"

# Vocabularios controlados (para consistencia y futura validación):
#   palanca       ∈ {eficiencia, calidad, acceso, gobernanza, habilitante}
#   madurez       ∈ {prospectivo, piloto, escalable, en_desarrollo, vigente}
#   riesgo_equidad∈ {bajo, medio, alto, n/a}

# Inventario estructurado de casos de uso. Cada entrada documenta una
# oportunidad concreta y verificable para 2026–2030.
CASOS = [
    # ---------------- SIS (oportunidades; despliegue temprano) -------------
    {
        "institucion": "SIS",
        "caso_uso": "Detección de fraude y abuso en facturación de prestaciones",
        "palanca": "eficiencia",
        "madurez": "prospectivo",
        "riesgo_equidad": "medio",
        "fuente": "Oportunidad documentada en literatura; SIS como mayor asegurador (≈26.5M afiliados, 72% de la población)",
        "url": "http://portal.susalud.gob.pe/sis/",
    },
    {
        "institucion": "SIS",
        "caso_uso": "Auditoría automatizada de prestaciones (detección de anomalías en patrones de atención)",
        "palanca": "eficiencia",
        "madurez": "prospectivo",
        "riesgo_equidad": "medio",
        "fuente": "Oportunidad; auditoría basada en riesgo, análoga al modelo de supervisión de SUSALUD",
        "url": "http://portal.susalud.gob.pe/sis/",
    },
    {
        "institucion": "SIS",
        "caso_uso": "Predicción de demanda y de gasto a nivel de afiliado e IPRESS",
        "palanca": "eficiencia",
        "madurez": "prospectivo",
        "riesgo_equidad": "medio",
        "fuente": "Oportunidad de analítica predictiva sobre bases de afiliación y prestaciones del SIS",
        "url": "https://www.gob.pe/sis",
    },
    {
        "institucion": "SIS",
        "caso_uso": "Identificación de afiliación indebida / focalización (cruce con padrones)",
        "palanca": "acceso",
        "madurez": "prospectivo",
        "riesgo_equidad": "alto",
        "fuente": "Oportunidad; riesgo de exclusión de elegibles si el algoritmo hereda sesgos de los padrones",
        "url": "https://www.gob.pe/sis",
    },
    # ---------------- EsSalud (casos documentados) -------------------------
    {
        "institucion": "EsSalud",
        "caso_uso": "Optimización de citas y call center con IA (reducción de esperas de 30–60 días)",
        "palanca": "acceso",
        "madurez": "piloto",
        "riesgo_equidad": "bajo",
        "fuente": "Agencia Andina: EsSalud usará IA para acelerar citas y lanza 'EsSalud en Casa'",
        "url": "https://andina.pe/agencia/noticia-seguro-social-salud-utilizara-ia-para-acelerar-citas-y-lanza-programa-essalud-casa-1054831.aspx",
    },
    {
        "institucion": "EsSalud",
        "caso_uso": "Triaje digital con IA en emergencias (4 hospitales, red La Libertad)",
        "palanca": "calidad",
        "madurez": "piloto",
        "riesgo_equidad": "medio",
        "fuente": "EsSalud La Libertad moderniza emergencias con triaje digital basado en IA",
        "url": "https://buenapepa.pe/essalud-la-libertad-moderniza-emergencias-con-sistema-de-triaje-digital-basado-en-inteligencia-artificial/",
    },
    {
        "institucion": "EsSalud",
        "caso_uso": "ESSI (Servicio de Salud Inteligente): integración de información clínica de ≈11M asegurados",
        "palanca": "eficiencia",
        "madurez": "escalable",
        "riesgo_equidad": "medio",
        "fuente": "Conexión ESAN: 'Inteligencia artificial: por una salud más inteligente en el Perú' (ESSI)",
        "url": "https://www.esan.edu.pe/conexion-esan/inteligencia-artificial-por-una-salud-mas-inteligente-en-el-peru",
    },
    {
        "institucion": "EsSalud",
        "caso_uso": "Predicción de reingresos hospitalarios",
        "palanca": "calidad",
        "madurez": "prospectivo",
        "riesgo_equidad": "medio",
        "fuente": "Oportunidad de analítica predictiva sobre historia clínica de EsSalud",
        "url": "https://www.essalud.gob.pe/",
    },
    {
        "institucion": "EsSalud",
        "caso_uso": "Tamizaje asistido por IA en condiciones priorizadas (p. ej. retinopatía, cáncer)",
        "palanca": "calidad",
        "madurez": "prospectivo",
        "riesgo_equidad": "medio",
        "fuente": "Oportunidad de apoyo a la decisión clínica (CDSS), anclada en Rajkomar et al. 2019",
        "url": "https://www.essalud.gob.pe/",
    },
    # ---------------- Infraestructura habilitante y gobernanza -------------
    {
        "institucion": "Transversal",
        "caso_uso": "Interoperabilidad MINSA-HIS e historia clínica electrónica nacional",
        "palanca": "habilitante",
        "madurez": "en_desarrollo",
        "riesgo_equidad": "n/a",
        "fuente": "MINSA-HIS; condición habilitante para cualquier caso de uso de IA",
        "url": "https://www.gob.pe/minsa",
    },
    {
        "institucion": "Transversal",
        "caso_uso": "Integración con RENIEC (identidad única para la historia clínica)",
        "palanca": "habilitante",
        "madurez": "en_desarrollo",
        "riesgo_equidad": "medio",
        "fuente": "Integración de identidad; parcial, condición habilitante de la interoperabilidad",
        "url": "https://www.gob.pe/reniec",
    },
    {
        "institucion": "Transversal",
        "caso_uso": "Marco de gobernanza de IA (Ley 31814, Reglamento 2025, ENIA 2026–2030)",
        "palanca": "gobernanza",
        "madurez": "vigente",
        "riesgo_equidad": "n/a",
        "fuente": "Ley 31814 (2023); Reglamento DS (set. 2025); ENIA 2026–2030; autoridad PCM-SGTD",
        "url": "https://busquedas.elperuano.pe/dispositivo/NL/2192926-1",
    },
]

# Indicadores de equidad algorítmica propuestos (DATO 17.D):
# 5 dimensiones × 3 indicadores = 15. Anclados en Obermeyer et al. (2019)
# y OMS (2021), sin requerir microdatos peruanos.
DIMENSIONES_EQUIDAD = ["territorio", "lengua", "ruralidad", "formalidad_laboral", "genero"]
INDICADORES_EQUIDAD = [
    "Paridad de tasa de verdaderos positivos (igual sensibilidad entre subgrupos)",
    "Paridad de tasa de falsos positivos (igual especificidad entre subgrupos)",
    "Calibración por subgrupo (igual valor predictivo a igual score)",
]

FIELDNAMES = ["institucion", "caso_uso", "palanca", "madurez", "riesgo_equidad", "fuente", "url"]


def _sort_key(c):
    """Orden determinista: institución, palanca, caso_uso."""
    return (c["institucion"], c["palanca"], c["caso_uso"])


def exportar_casos(casos):
    casos_ord = sorted(casos, key=_sort_key)
    with open(CSV_CASOS, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES)
        w.writeheader()
        for c in casos_ord:
            w.writerow(c)
    return casos_ord


def exportar_matriz(casos):
    """Matriz institución × palanca: conteo de casos y madurez modal."""
    instituciones = sorted({c["institucion"] for c in casos})
    palancas = sorted({c["palanca"] for c in casos})
    conteo = defaultdict(int)
    madureces = defaultdict(list)
    for c in casos:
        conteo[(c["institucion"], c["palanca"])] += 1
        madureces[(c["institucion"], c["palanca"])].append(c["madurez"])

    with open(CSV_MATRIZ, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["institucion", "palanca", "n_casos", "madurez_predominante"])
        for inst in instituciones:
            for pal in palancas:
                n = conteo[(inst, pal)]
                if n == 0:
                    continue
                modal = Counter(madureces[(inst, pal)]).most_common(1)[0][0]
                w.writerow([inst, pal, n, modal])
    return instituciones, palancas, conteo


def exportar_equidad():
    """Indicadores de equidad algoritmica propuestos (dimension x indicador).

    Cinco dimensiones de vigilancia del sesgo (territorio, lengua, ruralidad,
    formalidad laboral y genero) por tres indicadores de equidad, anclados en
    Obermeyer et al. (2019) y la OMS (2021).
    """
    with open(CSV_EQUIDAD, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["dimension", "indicador"])
        for dim in DIMENSIONES_EQUIDAD:
            for ind in INDICADORES_EQUIDAD:
                w.writerow([dim, ind])


def main():
    casos_ord = exportar_casos(CASOS)
    instituciones, palancas, conteo = exportar_matriz(CASOS)
    exportar_equidad()

    by_inst = Counter(c["institucion"] for c in CASOS)
    by_pal = Counter(c["palanca"] for c in CASOS)
    print("Caja 17.1 — IA aplicada al SIS y EsSalud (2026–2030)")
    print(f"  Casos inventariados : {len(CASOS)}")
    print(f"  Por institución     : " + ", ".join(f"{k}={v}" for k, v in sorted(by_inst.items())))
    print(f"  Por palanca         : " + ", ".join(f"{k}={v}" for k, v in sorted(by_pal.items())))
    print(f"  Indicadores equidad : {len(DIMENSIONES_EQUIDAD)} dim × {len(INDICADORES_EQUIDAD)} ind = "
          f"{len(DIMENSIONES_EQUIDAD) * len(INDICADORES_EQUIDAD)}")
    print("  Outputs:")
    print(f"    - {CSV_CASOS}")
    print(f"    - {CSV_MATRIZ}")
    print(f"    - {CSV_EQUIDAD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
