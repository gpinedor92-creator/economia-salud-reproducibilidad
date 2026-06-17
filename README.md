# Economía de la Salud — Repositorio de reproducibilidad

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.20735114.svg)](https://doi.org/10.5281/zenodo.20735114)

Código abierto y materiales suplementarios del libro **«Economía de la Salud —
Marco analítico y aplicaciones al sistema peruano y latinoamericano»** (Pinedo
Reátegui, Valdez Barrueta y Ruiz Avellaneda, 2026).

Este repositorio reúne los **scripts en Python** que reproducen las cajas, las
figuras y los análisis cuantitativos del libro a partir de los microdatos
originales, más los **materiales suplementarios** (anexo de resultados y tabla
canónica). Su propósito es que cualquier lector, investigador o agencia pueda
**verificar, modificar y adaptar** los cálculos —la condición de reproducibilidad
que el libro defiende como exigencia metodológica.

> **DOI (Zenodo):** [10.5281/zenodo.20735114](https://doi.org/10.5281/zenodo.20735114)

## Estructura

```
codigo/python/     # 23 scripts de reproducibilidad (uno o varios por capítulo)
datos/             # insumos que provee el lector + descargas auto-cacheadas (ver datos/LEEME.md)
resultados/        # salidas generadas por los scripts (figuras, tablas, anexos)
suplementos/       # materiales curados: anexo Caja 13.1 + tabla canónica del Cap. 15
requirements.txt   # dependencias de Python (+ piso de versión)
LICENSE            # MIT (código)
LICENSE-DATOS.md   # CC-BY-4.0 (datos, suplementos y documentación)
README.md
```

### `codigo/python/` — qué produce cada script

| Script | Produce |
|---|---|
| `cap02_caja_endes.py` | Caja 2.1: desnutrición crónica infantil por educación de la madre (ENDES 2023) |
| `cap02_fig_2_1_isocuantas.py` | Figura 2.1: isocuantas de la función de producción de salud (conceptual) |
| `cap02_fig_2_2_mec.py` | Figura 2.2: curva MEC del capital salud (conceptual) |
| `cap03_fig_3_1_lemons.py` | Figura 3.1: mercado de *lemons* de Akerlof (conceptual) |
| `cap03_fig_3_2_pigouv.py` | Figura 3.2: externalidad positiva y subsidio pigouviano (conceptual) |
| `cap04_caja_enaho.py` | Caja 4.1: afiliación, gasto OOP y uso por subsistema (ENAHO 2015–2024) |
| `cap04_fig_4_1_andersen.py` | Figura 4.1: marco conductual de Andersen (conceptual) |
| `cap04_fig_4_2_rand_coaseguro.py` | Figura 4.2: gasto vs. coaseguro, RAND HIE (conceptual) |
| `cap04_fig_4_3_deducible_dinamico.py` | Figura 4.3: demanda dinámica con deducible (conceptual) |
| `cap06_caja_susalud_enaho.py` | Caja 6.1: composición, no asegurados y gasto catastrófico por subsistema (ENAHO 2015–2024) |
| `cap07_caja_enaho.py` | Caja 7.1: cobertura formal vs. uso efectivo por subsistema (ENAHO 2024) |
| `cap07_fig_7_1_panel_comparado.py` | Figura 7.1: panel comparado de seis sistemas de salud (datos transcritos) |
| `cap08_caja_cuentas.py` | Caja 8.1: indicadores de gasto y cobertura en salud (API Banco Mundial / OMS) |
| `cap09_caja_catastrofico.py` | Caja 9.1: gasto catastrófico y empobrecedor, Wagstaff–O'Donnell (ENAHO 2004–2024) |
| `cap09_ajl_kakwani.py` | §9.4 del libro: descomposición Aronson–Johnson–Lambert y Kakwani por fuente (ENAHO 2023) |
| `cap09_ci_hi_utilizacion.py` | §9.5 del libro: índices de concentración (CI) e inequidad horizontal (HI) de utilización (ENAHO 2024) |
| `cap10_caja_umbral.py` | Caja 10.1: PIB per cápita y umbrales 1×/3× (API Banco Mundial) |
| `cap11_caja_vph.py` | Caja 11.1: modelo de Markov de tamizaje cervical PAP vs. HPV-DNA (pedagógico) |
| `cap13_caja_gasto_oop.py` | Caja 13.1: modelo de dos partes del gasto OOP (ENAHO 2023) |
| `cap14_caja_sis_did.py` | Caja 14.1: efecto del SIS sobre el uso de servicios por diferencias en diferencias (ENAHO 2004–2018) |
| `cap15_caja_brechas.py` | Caja 15.1: brechas departamentales — mortalidad amenable y gasto SIS (SINADEF + ENDES + SIAF) |
| `cap16_caja_costos.py` | Caja 16.1: indicadores peruanos de la pandemia COVID-19 (SINADEF + MEF + BCRP + OWID) |
| `cap17_caja_ia.py` | Caja 17.1: inventario de casos de uso de IA en SIS y EsSalud (estructurado) |

### `suplementos/`

- `anexo_resultados_caja_13_1.md` — tablas completas de la Caja 13.1 del Cap. 13
  (gasto OOP por quintil, descriptivos, coeficientes del modelo de dos partes con
  errores estándar robustos agrupados, valores p, efectos marginales y efectos
  multiplicativos, y comparación de especificaciones).
- `cap15_cuadro_brechas.csv` — tabla canónica del Cap. 15: 25 departamentos × 15
  columnas (mortalidad amenable estandarizada, indicadores ENDES, gasto SIS per
  cápita, brecha estructural).

## Requisitos

- **Python 3.10 o superior.** El piso lo fija el uso de uniones de tipo PEP 604
  (`X | Y`) evaluadas en runtime (cap04); no se usan características de Python 3.11+.
- Instalación de dependencias:

```bash
pip install -r requirements.txt
```

## Datos

Los microdatos **no se incluyen** en este repositorio: se descargan de sus
fuentes oficiales y se colocan bajo `datos/` con la estructura descrita en
[`datos/LEEME.md`](datos/LEEME.md). Algunos scripts (cap08, cap10) obtienen
indicadores agregados directamente de APIs públicas.

| Fuente | Usada por | Portal oficial |
|---|---|---|
| ENAHO (INEI) — módulos 400, 100, Sumaria | cap04, cap06, cap07, cap09, cap13, cap14 | https://proyectos.inei.gob.pe/microdatos/ |
| ENDES (INEI) | cap02, cap15 | https://proyectos.inei.gob.pe/microdatos/ |
| SINADEF — defunciones (MINSA) | cap15, cap16 | https://www.datosabiertos.gob.pe/dataset/información-de-fallecidos-del-sistema-informático-nacional-de-defunciones-sinadef-ministerio |
| SIAF — ejecución de gasto (MEF) | cap15, cap16 | https://www.mef.gob.pe/es/seguimiento-de-la-ejecucion-presupuestal-consulta-amigable (aplicativo en https://apps5.mineco.gob.pe/transparencia/Navegador/default.aspx) |
| Banco Mundial — WDI | cap08, cap10 | https://data.worldbank.org/ (API `api.worldbank.org/v2`) |
| OMS — GHO / GHED | cap08 | https://www.who.int/data/gho · https://apps.who.int/nha/database |
| BCRP — estadísticas / Memoria Anual | cap16 | https://estadisticas.bcrp.gob.pe/ |
| Our World in Data — COVID-19 | cap16 | https://github.com/owid/covid-19-data |
| OECD Health Statistics | cap07 (transcrito) | https://www.oecd.org/en/data/datasets/oecd-health-statistics.html (datos en el OECD Data Explorer, https://data-explorer.oecd.org) |
| INEI — Censo 2017, IPC | cap15, cap16 (constantes) | https://www.inei.gob.pe/ |

> *Nota (SINADEF):* al cierre de esta edición, el portal de SINADEF muestra la información de
> defunciones generales temporalmente deshabilitada por el cierre del SINADEF. Como el portal ya no
> permite la descarga, el *snapshot* usado en el análisis (general de defunciones, 2017–2024;
> descargado el 2026-05-24) se ha depositado en Zenodo con fines de preservación, bajo licencia
> ODC-BY y atribución a MINSA-SINADEF: https://doi.org/10.5281/zenodo.20735474 . El lector lo coloca
> en `datos/cap15/sinadef/`; el repositorio no descarga SINADEF en vivo.

## Cómo ejecutar

Desde la raíz del repositorio:

```bash
# Figura conceptual (no requiere datos):
python codigo/python/cap02_fig_2_1_isocuantas.py

# Caja con microdatos (requiere los .sav de ENAHO en datos/):
python codigo/python/cap13_caja_gasto_oop.py

# Caja con descarga vía API (no requiere descarga manual):
python codigo/python/cap10_caja_umbral.py
```

Las figuras conceptuales no necesitan datos. Las cajas con microdatos requieren
los archivos correspondientes bajo `datos/`. Los scripts cap08 y cap10 descargan
sus indicadores de APIs públicas. Todas las salidas (figuras, tablas y anexos) se
escriben en `resultados/`.

## Cita y DOI

> Pinedo Reátegui, G., Valdez Barrueta, E. F. y Ruiz Avellaneda, P. M. (2026).
> *Economía de la Salud — Marco analítico y aplicaciones al sistema peruano y
> latinoamericano* [código y materiales de reproducibilidad].
> DOI: https://doi.org/10.5281/zenodo.20735114

## Licencia

- **Código** (`codigo/`): licencia **MIT** (ver [`LICENSE`](LICENSE)).
- **Datos** (estructura y `LEEME`), **suplementos** y **documentación**: licencia
  **CC BY 4.0** (ver [`LICENSE-DATOS.md`](LICENSE-DATOS.md)).
- Los **microdatos de terceros** no se redistribuyen y conservan la licencia de su
  fuente oficial (ver la sección **Datos** y `datos/LEEME.md`).
