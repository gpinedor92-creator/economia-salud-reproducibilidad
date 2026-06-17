# Carpeta `datos/`

Los microdatos **no se redistribuyen** en este repositorio. Esta carpeta queda
vacía a propósito: el lector descarga cada conjunto de su fuente oficial y lo
coloca aquí con la estructura que esperan los scripts de `codigo/python/`.

> Los scripts leen sus **entradas** desde `datos/` (esta carpeta) y escriben sus
> **salidas** en `resultados/` (figuras, tablas y anexos generados). **Ninguna
> salida se escribe en `datos/`.** La raíz se resuelve sola; opcionalmente puede
> fijarse con la variable de entorno `LIBRO_ECONSALUD_ROOT`.

## Dos tipos de subcarpeta

Dentro de `datos/` conviven dos orígenes; conviene distinguirlos:

- **Provistas por el lector** (microdatos a nivel de hogar/persona: hay que
  descargarlos de la fuente oficial y colocarlos a mano):
  `cap04/enaho-raw/`, la parte ENDES de `endes2023/` y de `cap15/endes2023/`,
  `cap15/sinadef/` y `mef/…`.
- **Auto-pobladas por descarga/caché** (las crea el propio script al ejecutarse,
  trayendo datos de una API/portal; **no requieren acción manual**):
  `endes2023/` recibe además el `.zip` de ENDES y los `.sav` que `cap02_caja_endes`
  descarga y extrae; `cap08/` recibe `cap08_wb_raw.csv`, el volcado crudo de las
  APIs del Banco Mundial (WDI) y la OMS (GHO) que baja `cap08_caja_cuentas`. Son
  **caché** (insumo descargado), por eso viven en `datos/` y no en `resultados/`.

## Estructura esperada (qué va en qué subcarpeta)

```
datos/
  cap04/enaho-raw/<AÑO>/...     # ENAHO: módulos 400 (Salud), 100 (Vivienda) y Sumaria, en .sav   [lector]
                                 #   usado por cap04, cap06, cap07, cap09, cap13, cap14
  endes2023/...                  # ENDES 2023 (.sav)  — usado por cap02_caja_endes            [lector + caché]
                                 #   cap02 también cachea aquí el .zip descargado y los .sav extraídos
  cap08/...                      # cap08_wb_raw.csv — volcado crudo WB (WDI) + OMS (GHO)        [auto / caché]
  cap15/
    sinadef/fallecidos_sinadef.csv   # SINADEF (defunciones CIE-10)  — usado por cap15 y cap16   [lector]
    endes2023/*.sav                  # ENDES 2023 (REC0111, REC44, REC41, RECH0, RECH1) — cap15  [lector]
  mef/
    comparacion_presupuesto_ejecucion_gasto/...  # SIAF-MEF, ejecución de gasto (pliego 135 SIS) — cap15   [lector]
    ejecucion_gasto_covid19/...                  # SIAF-MEF, ejecución COVID-19 — cap16                     [lector]
```

> Nota de nomenclatura `mef/`: las subcarpetas espejan las carpetas originales del
> MEF en minúscula y sin espacios — `comparacion_presupuesto_ejecucion_gasto`
> (antes `01_Comparacion_Presupuesto_Ejecucion_Gasto`) y `ejecucion_gasto_covid19`
> (antes `03_Ejecucion_Gasto_COVID19`). Coloca dentro los `.zip`/`.csv` tal como
> se descargan del portal del MEF.

> **Nota (SINADEF):** al cierre de esta edición, el portal público de SINADEF muestra la
> información de defunciones generales temporalmente deshabilitada por el cierre del SINADEF.
> El análisis usa el *snapshot* local que coloca el lector en `cap15/sinadef/`; el repositorio no
> descarga SINADEF en vivo. Consultar el enlace del `README.md` para su disponibilidad.

## Descargas automáticas (no requieren acción manual)

Algunos scripts obtienen indicadores agregados de APIs públicas y **no** necesitan
que el lector coloque archivos:

- `cap08_caja_cuentas.py` — Banco Mundial (WDI) y OMS (GHO). Cachea el volcado crudo
  en `datos/cap08/cap08_wb_raw.csv` y escribe la síntesis (`cap08_sintesis.csv`) en
  `resultados/`.
- `cap10_caja_umbral.py` — Banco Mundial (WDI). **No** cachea en `datos/`: vuelve a
  consultar la API en cada corrida y escribe su serie (`pib_pc_peru_2015_2024.csv`) y
  la caja (`_caja_10_1_pib_pc.md`) en `resultados/`.

Las fuentes oficiales de cada conjunto y sus portales se listan en el `README.md`
(sección **Datos**). Los microdatos a nivel de hogar/persona **no** se incluyen ni
se redistribuyen aquí.
