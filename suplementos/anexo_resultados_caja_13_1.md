# Anexo de resultados — Caja 13.1: gasto de bolsillo en salud, modelo de dos partes (ENAHO 2023)

Fuente: ENAHO 2023, Instituto Nacional de Estadística e Informática del Perú. Año de referencia: 2023.
N hogares en la muestra: 33,886.

Este anexo reúne las cuatro piezas de evidencia (DATO 13.A–D) de la Caja 13.1 del Cap. 13.

## DATO 13.A — Gasto OOP anual del hogar, nacional y por quintil

| Quintil de gasto total | N hogares | Media S/. | Mediana S/. | % con gasto > 0 |
|---|---:|---:|---:|---:|
| Q1 (más pobre) | 7,919 | 250.5 | 40.0 | 66.2 |
| Q2 | 7,044 | 593.2 | 180.0 | 80.1 |
| Q3 | 6,508 | 1,002.5 | 406.0 | 87.2 |
| Q4 | 6,224 | 1,736.7 | 807.0 | 90.2 |
| Q5 (más rico) | 6,191 | 4,072.3 | 2,248.8 | 95.8 |
| Nacional | 33,886 | 1,531.3 | 366.0 | 83.9 |

*Nota: media y % ponderados por factor de expansión del hogar (FACTOR07). Quintiles de gasto total del hogar (GASHOG2D) ponderados por FACTOR07.*

## DATO 13.B — Distribución de variables explicativas

| Variable | N | Media / % | DE / — |
|---|---:|---:|---:|
| Edad del jefe del hogar (años) | 33,886 | 52.7 | 15.7 |
| Tamaño del hogar (miembros) | 33,886 | 3.3 | 1.7 |
| Gasto OOP anual del hogar (S/.) | 33,886 | 1,531.3 | 3,035.2 |
| Región natural — costa | 33,886 | 54.9% | — |
| Región natural — sierra | 33,886 | 33.3% | — |
| Región natural — selva | 33,886 | 11.9% | — |
| Área rural | 33,886 | 20.8% | — |
| Hogar con adulto mayor (≥60) | 33,886 | 39.4% | — |
| Hogar con menor de 5 años | 33,886 | 18.0% | — |
| Aseguramiento del jefe — SIS | 33,886 | 57.1% | — |
| Aseguramiento del jefe — EsSalud | 33,886 | 28.0% | — |
| Aseguramiento del jefe — otro | 33,886 | 2.7% | — |
| Aseguramiento del jefe — sin seguro | 33,886 | 12.2% | — |
| Hogar con enfermedad crónica | 33,886 | 79.5% | — |

*Continuas: media ponderada (FACTOR07) y desviación estándar ponderada. Categóricas: porcentaje ponderado de hogares.*

## DATO 13.C — Coeficientes del modelo de dos partes

### Parte 1: probit sobre P(gasto OOP > 0) — N = 33,886

| Regresor | Coef. | SE clúster | p-valor | Efecto marginal promedio |
|---|---:|---:|---:|---:|
| Constante | -0.0137 | 0.0522 | 0.7927 | — |
| Edad del jefe del hogar (años) | -0.0054 | 0.0009 | 0.0000 | -0.0013 |
| Tamaño del hogar (miembros) | 0.0521 | 0.0074 | 0.0000 | 0.0120 |
| Región sierra (base: costa) | 0.1614 | 0.0268 | 0.0000 | 0.0373 |
| Región selva (base: costa) | 0.1368 | 0.0295 | 0.0000 | 0.0316 |
| Área rural (base: urbano) | -0.1540 | 0.0255 | 0.0000 | -0.0356 |
| Hogar con adulto mayor (≥60) | 0.0647 | 0.0274 | 0.0182 | 0.0150 |
| Hogar con menor de 5 años | 0.0538 | 0.0274 | 0.0491 | 0.0124 |
| Jefe afiliado a EsSalud (base: SIS) | -0.0970 | 0.0243 | 0.0001 | -0.0224 |
| Jefe con otro seguro (base: SIS) | -0.2626 | 0.0651 | 0.0001 | -0.0607 |
| Jefe sin seguro (base: SIS) | -0.0386 | 0.0283 | 0.1733 | -0.0089 |
| Hogar con enfermedad crónica | 0.4191 | 0.0219 | 0.0000 | 0.0969 |
| Decil de gasto total del hogar (1..10) | 0.1543 | 0.0047 | 0.0000 | 0.0357 |

### Parte 2: GLM gamma-log sobre gasto OOP positivo — N = 27,738

| Regresor | Coef. | SE clúster | p-valor | Efecto multiplicativo exp(β) |
|---|---:|---:|---:|---:|
| Constante | 4.8707 | 0.0485 | 0.0000 | 130.4065 |
| Edad del jefe del hogar (años) | 0.0033 | 0.0008 | 0.0001 | 1.0033 |
| Tamaño del hogar (miembros) | -0.0659 | 0.0062 | 0.0000 | 0.9362 |
| Región sierra (base: costa) | 0.0966 | 0.0226 | 0.0000 | 1.1014 |
| Región selva (base: costa) | -0.0728 | 0.0247 | 0.0032 | 0.9298 |
| Área rural (base: urbano) | 0.0924 | 0.0246 | 0.0002 | 1.0968 |
| Hogar con adulto mayor (≥60) | 0.1542 | 0.0254 | 0.0000 | 1.1667 |
| Hogar con menor de 5 años | 0.0883 | 0.0240 | 0.0002 | 1.0923 |
| Jefe afiliado a EsSalud (base: SIS) | 0.0124 | 0.0204 | 0.5433 | 1.0125 |
| Jefe con otro seguro (base: SIS) | 0.1215 | 0.0560 | 0.0301 | 1.1292 |
| Jefe sin seguro (base: SIS) | 0.0840 | 0.0268 | 0.0017 | 1.0877 |
| Hogar con enfermedad crónica | 0.3849 | 0.0254 | 0.0000 | 1.4695 |
| Decil de gasto total del hogar (1..10) | 0.3174 | 0.0040 | 0.0000 | 1.3736 |

*Errores estándar agrupados por conglomerado (unidad primaria de muestreo de la ENAHO; 5,359 clústeres). El efecto marginal promedio del probit es el cambio en la probabilidad de gasto positivo; exp(β) en la parte 2 es el efecto multiplicativo sobre la magnitud condicional del gasto.*

## DATO 13.D — Comparación de especificaciones

| Especificación | N efectivo | AIC | BIC | RMSE (escala S/.) |
|---|---:|---:|---:|---:|
| Two-part (probit + GLM gamma-log) | 33,886 | 476,562.1 | 476,778.7 | 2,492.4 |
| MCO log(gasto+1) con smearing | 33,886 | 155,821.1 | 155,930.7 | 3,564.7 |
| GLM gamma-log una parte (gasto>0) | 27,738 | 448,384.3 | 448,491.2 | 2,703.6 |

*Especificación preferida según el criterio comparable (RMSE en escala de S/.): **Two-part (probit + GLM gamma-log)** (RMSE = 2,492.4). AIC/BIC NO son directamente comparables entre las tres especificaciones porque la variable de respuesta difiere (nivel en S/. para gamma; log(gasto+1) para MCO) y el two-part suma las verosimilitudes de dos submodelos; se reportan por completitud, pero la comparación sustantiva se hace con el RMSE en la escala original.*

## Notas técnicas

- **Construcción del gasto OOP (variable dependiente).** Se usa `GRU51HD` del archivo `Sumaria-2023.sav` (gasto anual del hogar en el grupo 5 del esquema de gasto del INEI: cuidado y conservación de la salud), expresado en S/. de 2023. Es la misma medida de gasto OOP en salud que la Caja 9.1 del Cap. 9 (`cap09_caja_catastrofico.py`), lo que garantiza consistencia inter-capítulo. `GRU51HD` ya incorpora la agregación de componentes (consultas, medicamentos, hospitalización, exámenes, etc.) y la anualización que el INEI aplica a partir del Módulo 400; se adoptó en lugar de re-derivarla a mano de las ~940 columnas del Módulo 400 para no producir dos cifras nacionales de OOP discrepantes dentro del mismo libro.
- **Variable de gasto positivo.** `gasto_oop_positivo` = I(gasto_oop_anual_hogar > 0). Los nulos de `GRU51HD` se tratan como gasto cero.
- **Definición del decil/quintil de gasto.** Sobre el gasto total del hogar `GASHOG2D` (no per cápita), ponderado por `FACTOR07`. (Alternativa estándar de bienestar: gasto per cápita con peso poblacional FACTOR07×MIEPERHO; no adoptada aquí.)
- **Aseguramiento del jefe.** Tomado del Módulo 400 para la persona con `P203 == 1` (jefe). Jerarquía para afiliación múltiple: EsSalud > SIS > otro (FFAA/privado/universitario/escolar/otro) > sin seguro. Base de regresión: SIS.
- **Región natural.** Derivada de `DOMINIO`: costa = {1,2,3,8} (Costa Norte/Centro/Sur + Lima Metropolitana, por convención INEI); sierra = {4,5,6}; selva = {7}.
- **Área rural.** `ESTRATO ∈ {6,7,8}` (convención INEI: estratos 1–5 urbano, 6–8 rural).
- **Edad del jefe, adulto mayor, menor de 5, crónico.** Derivados del Módulo 400 (P208A edad, P203 parentesco, P401 enfermedad crónica). No se requirió el Módulo 200: el Módulo 400 contiene el roster demográfico (P203, P207, P208A, P209) y las variables de aseguramiento (P4191–P4198) y crónico (P401).
- **Errores estándar.** Agrupados por conglomerado (`CONGLOME`, unidad primaria de muestreo de la ENAHO; 5,359 clústeres). Se prefirió el conglomerado sobre el dominio de muestreo (8 dominios) por defensibilidad técnica de la inferencia: con pocos clústeres los SE cluster-robustos se sesgan a la baja (Cameron, Gelbach y Miller 2008); con cientos de conglomerados la aproximación asintótica del estimador cluster-robusto es fiable.
- **Estimación de las regresiones.** Sin ponderar (los factores de expansión se usan en descriptivos y quintiles, no en la estimación de coeficientes), con SE cluster-robustos por conglomerado.
- **Smearing de Duan.** Factor = media de exp(residuos) del MCO sobre log(gasto+1) = 5.5587; usado para retransformar a la escala de S/.
- **Semilla aleatoria.** `np.random.seed(20260524)` (flujo determinístico; la semilla se fija por convención de reproducibilidad).

*Generado por `codigo/python/cap13_caja_gasto_oop.py` (repositorio de reproducibilidad).*
