"""
cap11_caja_vph.py
Caja 11.1 — Modelo costo-utilidad de un programa de tamizaje molecular de
VPH en el Perú (Cap. 11 "Modelado de decisiones").

Propósito
---------
Implementar el modelo de Markov de siete estados, ciclo anual y horizonte
de vida descrito en la Caja 11.1 del libro "Economía de la Salud". El
modelo compara dos estrategias de tamizaje
cervical en una cohorte de mujeres peruanas de 30 a 64 años:

    - PAP convencional cada 3 años (status quo operativo).
    - HPV-DNA cada 5 años (intervención).

Sobre el modelo se calculan: el par central (costo, AVAC) de cada
estrategia, el RCEI incremental, el análisis de sensibilidad
determinístico (DSA con tornado), el análisis de sensibilidad
probabilístico (PSA con 10 000 iteraciones), la curva de aceptabilidad de
costo-efectividad (CEAC) y el valor esperado de información perfecta
(EVPI) per cápita y poblacional.

Fuente de parámetros
--------------------
Cuadro 11.2. Los valores centrales, las distribuciones para PSA y las
fuentes se declaran en ese cuadro. Las reglas operativas de transición
son una simplificación pedagógica documentada en cada bloque de
``matriz_transicion_anual``.

Nota pedagógica (importante)
----------------------------
Este script es pedagógico: ilustra cómo el aparato técnico del Cap. 11 se
opera sobre una pregunta de política pública peruana. Las cifras son
estilizadas y NO constituyen una recomendación de adopción de política.
La recomendación normativa de adopción del tamizaje molecular pertenece
al Cap. 12 (Evaluación de Tecnologías Sanitarias en Latinoamérica).

Código de reproducibilidad de «Economía de la Salud».
"""

from __future__ import annotations

import sys
import time

import numpy as np

# Salida en UTF-8 aun cuando la consola de Windows use cp1252 por defecto.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# ---------------------------------------------------------------------------
# Constantes del modelo
# ---------------------------------------------------------------------------

# Índices de los siete estados de salud (mutuamente excluyentes).
SANO_NO_TAM = 0      # Sano, no tamizado vigente.
SANO_TAM_NEG = 1     # Sano, tamizado VPH-negativo vigente.
VPH_POS = 2          # VPH-positivo sin lesión.
NIC_I = 3            # NIC I (lesión de bajo grado).
NIC_II_III = 4       # NIC II/III (lesión de alto grado, agrupado).
CANCER = 5           # Cáncer invasivo (estadíos I-IV agregados).
MUERTO = 6           # Muerto (absorbente; cáncer + todas las demás causas).
N_ESTADOS = 7

# Horizonte y edades.
EDAD_INICIO = 30
EDAD_FIN_TAMIZAJE = 64    # Tamizaje activo entre 30 y 64 años.
EDAD_FIN_HORIZONTE = 80   # Horizonte de vida hasta los 80 años o muerte.
T_CICLOS = EDAD_FIN_HORIZONTE - EDAD_INICIO            # 50 ciclos anuales.
T_TAMIZAJE = EDAD_FIN_TAMIZAJE + 1 - EDAD_INICIO       # 35 ciclos con tamizaje.

# Parámetros operativos fijos.
DESCUENTO = 0.03                 # Tasa de descuento anual (costos y AVAC).
LAMBDA_PERU = 32_440.0           # Umbral peruano vigente (S/. por AVAC, Cap. 10 §10.5).
N_ELEGIBLE = 7_000_000           # Mujeres 30-64 en Perú (INEI 2025, Cuadro 11.2 nota 5).
HORIZONTE_DECISION = 10          # Años de vigencia de la decisión para EVPI poblacional.
MORT_BASAL = 0.005               # Mortalidad anual por todas las causas (estilizada, banda 30-64).

# Probabilidad anual de tamizaje efectivo por estrategia (1 / intervalo).
P_TAMIZAJE = {"pap": 1.0 / 3.0, "hpvdna": 1.0 / 5.0}

# Coeficientes de variación para PSA cuando no hay IC reportado.
CV_BETA_DEFECTO = 0.10           # Parámetros de probabilidad/utilidad acotados en [0, 1].
CV_GAMMA = 0.20                  # Parámetros de costo.


# ---------------------------------------------------------------------------
# Bloque 1: parámetros del Cuadro 11.2
# ---------------------------------------------------------------------------

def parametros_cuadro_11_2() -> dict[str, dict]:
    """Devuelve los parámetros del Cuadro 11.2 con su especificación de PSA.

    Cada entrada es un dict con:
      - ``valor``: valor central (determinístico).
      - ``tipo``: 'beta', 'gamma' o 'constante'.
      - ``ic``: tupla (low, high) con el IC 95% o rango plausible, si aplica.
      - ``cv``: coeficiente de variación a usar si no hay IC.

    Las distribuciones Beta se parametrizan por método de momentos a partir
    del valor central y la desviación implícita por el IC (sd = (hi-lo)/3.92)
    o, en su defecto, por un CV. Las Gamma de costos usan CV = 0.20.
    """
    p: dict[str, dict] = {}

    # --- Probabilidades de transición y desempeño de pruebas (Beta) ---
    p["prev_vph"] = {"valor": 0.15, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}
    p["sens_hpv"] = {"valor": 0.90, "tipo": "beta", "ic": (0.88, 0.93), "cv": None}
    p["spec_hpv"] = {"valor": 0.882, "tipo": "beta", "ic": (0.862, 0.901), "cv": None}
    p["sens_pap"] = {"valor": 0.55, "tipo": "beta", "ic": (0.44, 0.78), "cv": None}
    p["spec_pap"] = {"valor": 0.94, "tipo": "beta", "ic": (0.91, 0.96), "cv": None}
    p["prog_nic1_nic23"] = {"valor": 0.10, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}
    p["prog_nic23_cancer"] = {"valor": 0.10, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}

    # --- Costos unitarios (Gamma) ---
    p["c_pap"] = {"valor": 12.0, "tipo": "gamma", "ic": None, "cv": CV_GAMMA}
    p["c_hpv"] = {"valor": 85.33, "tipo": "gamma", "ic": None, "cv": CV_GAMMA}
    p["c_colpo"] = {"valor": 62.58, "tipo": "gamma", "ic": None, "cv": CV_GAMMA}
    p["c_leep"] = {"valor": 170.59, "tipo": "gamma", "ic": None, "cv": CV_GAMMA}
    p["c_cancer"] = {"valor": 20_000.0, "tipo": "gamma", "ic": None, "cv": CV_GAMMA}

    # --- Utilidades EQ-5D (Beta) ---
    p["u_sano"] = {"valor": 0.92, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}
    p["u_vph_nic1"] = {"valor": 0.90, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}
    p["u_nic23"] = {"valor": 0.88, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}
    p["u_cancer"] = {"valor": 0.72, "tipo": "beta", "ic": None, "cv": CV_BETA_DEFECTO}

    return p


def valores_centrales(params: dict[str, dict]) -> dict[str, float]:
    """Extrae el vector de valores centrales (determinístico) del Cuadro 11.2."""
    return {k: v["valor"] for k, v in params.items()}


# ---------------------------------------------------------------------------
# Bloque 2: muestreo de distribuciones para PSA
# ---------------------------------------------------------------------------

def _sd_desde_spec(spec: dict) -> float:
    """Desviación estándar implícita por el IC reportado o por el CV."""
    media = spec["valor"]
    if spec["ic"] is not None:
        lo, hi = spec["ic"]
        return (hi - lo) / 3.92  # IC 95% normal: hi - lo = 2 * 1.96 * sd.
    return abs(media) * spec["cv"]


def _beta_mom(media: float, sd: float) -> tuple[float, float]:
    """Parámetros (alfa, beta) de una Beta por método de momentos.

    Acota la varianza para que sea admisible en una Beta (var < m(1-m)).
    """
    media = min(max(media, 1e-6), 1 - 1e-6)
    var_max = media * (1 - media)
    var = min(sd * sd, 0.95 * var_max)
    factor = media * (1 - media) / var - 1.0
    alfa = media * factor
    beta = (1 - media) * factor
    return max(alfa, 1e-6), max(beta, 1e-6)


def _gamma_mom(media: float, sd: float) -> tuple[float, float]:
    """Parámetros (forma, escala) de una Gamma por método de momentos."""
    var = sd * sd
    forma = media * media / var
    escala = var / media
    return forma, escala


def muestrear_parametros(params: dict[str, dict], rng: np.random.Generator) -> dict[str, float]:
    """Muestrea una realización de cada parámetro de su distribución de PSA."""
    muestra: dict[str, float] = {}
    for nombre, spec in params.items():
        media = spec["valor"]
        sd = _sd_desde_spec(spec)
        if spec["tipo"] == "beta":
            alfa, beta = _beta_mom(media, sd)
            muestra[nombre] = float(rng.beta(alfa, beta))
        elif spec["tipo"] == "gamma":
            forma, escala = _gamma_mom(media, sd)
            muestra[nombre] = float(rng.gamma(forma, escala))
        else:  # constante
            muestra[nombre] = media
    return muestra


# ---------------------------------------------------------------------------
# Bloque 3: matriz de transición y costos/utilidades por estado
# ---------------------------------------------------------------------------

def _normalizar_filas(P: np.ndarray) -> np.ndarray:
    """Recorta negativos y renormaliza cada fila para que sume exactamente 1."""
    P = np.clip(P, 0.0, None)
    sumas = P.sum(axis=1, keepdims=True)
    sumas[sumas == 0] = 1.0
    return P / sumas


def matriz_transicion_anual(v: dict[str, float], estrategia: str, tamiza: bool) -> np.ndarray:
    """Construye la matriz de transición anual 7x7.

    Parameters
    ----------
    v : dict
        Valores (centrales o muestreados) de los parámetros del Cuadro 11.2.
    estrategia : {'pap', 'hpvdna'}
        Estrategia de tamizaje (determina intervalo y desempeño de la prueba).
    tamiza : bool
        True si el ciclo está dentro de la edad de tamizaje (30-64); False en
        caso contrario (tras los 64 no hay tamizaje y p_s = 0).

    Reglas operativas (simplificación pedagógica documentada)
    ---------------------------------------------------------
    p_s   : probabilidad anual de tamizaje efectivo (1/3 PAP, 1/5 HPV-DNA; 0
            fuera de la banda de edad).
    sens  : sensibilidad de la prueba; spec : especificidad.
    s     : probabilidad de sobrevivir el ciclo (1 - mortalidad basal).
    p_det : p_s * sens = probabilidad de detección de lesión en el ciclo,
            aplicada SOLO a los estados 2, 3 y 4 (el cáncer invasivo no se
            detecta por tamizaje sino por presentación clínica).

    - Estado 0 (Sano no tamizado): adquiere VPH con prob ``prev_vph``
      (usada como incidencia anual, simplificación); si no, con prob p_s pasa
      a tamizado-negativo vigente (1), o permanece en 0.
    - Estado 1 (Sano tamizado negativo): la cobertura caduca tras 1 ciclo
      (vuelve a 0); puede adquirir VPH (-> 2).
    - Estado 2 (VPH+ sin lesión): si se detecta -> tratado/seguido (1);
      si no, regresión espontánea ~50% (-> 0) o progresión complementaria
      (-> 3), consistente con Moscicki et al. (2012).
    - Estado 3 (NIC I): si se detecta -> 1; si no, progresa a NIC II/III con
      tasa 0.10, regresa a VPH+ con 0.20, o permanece (estilizado).
    - Estado 4 (NIC II/III): si se detecta -> tratado (LEEP/conización) -> 1;
      si no, progresa a cáncer con tasa 0.10, regresa modestamente a NIC I
      (0.10), o permanece.
    - Estado 5 (Cáncer invasivo): mortalidad agregada estilizada 0.20/año
      (refleja Goldie et al. 2005); sin tamizaje ni regresión.
    - Estado 6 (Muerto): absorbente.
    """
    if estrategia not in ("pap", "hpvdna"):
        raise ValueError(f"estrategia desconocida: {estrategia!r}")

    p_s = P_TAMIZAJE[estrategia] if tamiza else 0.0
    sens = v["sens_hpv"] if estrategia == "hpvdna" else v["sens_pap"]
    a = v["prev_vph"]                # Incidencia anual de VPH (proxy).
    s = 1.0 - MORT_BASAL             # Probabilidad de sobrevivir el ciclo.
    p_det = p_s * sens               # Detección efectiva por tamizaje.

    # Tasas de historia natural (estilizadas, Cuadro 11.2 + nota 2).
    reg_vph = 0.50                   # Regresión VPH+ -> sano.
    prog_nic1 = v["prog_nic1_nic23"] # NIC I -> NIC II/III.
    reg_nic1 = 0.20                  # NIC I -> VPH+ (regresión modesta).
    prog_nic23 = v["prog_nic23_cancer"]  # NIC II/III -> cáncer.
    reg_nic23 = 0.10                 # NIC II/III -> NIC I (regresión modesta).
    mort_cancer = 0.20               # Mortalidad anual agregada en cáncer.

    P = np.zeros((N_ESTADOS, N_ESTADOS))

    # Estado 0: Sano no tamizado.
    P[0, MUERTO] = MORT_BASAL
    P[0, VPH_POS] = s * a
    P[0, SANO_TAM_NEG] = s * (1 - a) * p_s
    P[0, SANO_NO_TAM] = s * (1 - a) * (1 - p_s)

    # Estado 1: Sano tamizado negativo vigente (cobertura dura 1 ciclo).
    P[1, MUERTO] = MORT_BASAL
    P[1, VPH_POS] = s * a
    P[1, SANO_NO_TAM] = s * (1 - a)

    # Estado 2: VPH+ sin lesión.
    P[2, MUERTO] = MORT_BASAL
    P[2, SANO_TAM_NEG] = s * p_det
    P[2, SANO_NO_TAM] = s * (1 - p_det) * reg_vph
    P[2, NIC_I] = s * (1 - p_det) * (1 - reg_vph)

    # Estado 3: NIC I.
    P[3, MUERTO] = MORT_BASAL
    P[3, SANO_TAM_NEG] = s * p_det
    resto3 = s * (1 - p_det)
    P[3, NIC_II_III] = resto3 * prog_nic1
    P[3, VPH_POS] = resto3 * reg_nic1
    P[3, NIC_I] = resto3 * (1 - prog_nic1 - reg_nic1)

    # Estado 4: NIC II/III.
    P[4, MUERTO] = MORT_BASAL
    P[4, SANO_TAM_NEG] = s * p_det
    resto4 = s * (1 - p_det)
    P[4, CANCER] = resto4 * prog_nic23
    P[4, NIC_I] = resto4 * reg_nic23
    P[4, NIC_II_III] = resto4 * (1 - prog_nic23 - reg_nic23)

    # Estado 5: Cáncer invasivo.
    P[5, MUERTO] = 1.0 - (1.0 - mort_cancer) * (1.0 - MORT_BASAL)
    P[5, CANCER] = 1.0 - P[5, MUERTO]

    # Estado 6: Muerto (absorbente).
    P[6, MUERTO] = 1.0

    return _normalizar_filas(P)


def costos_por_estado(v: dict[str, float], estrategia: str, tamiza: bool) -> np.ndarray:
    """Costo esperado acumulado por ciclo en cada estado (perspectiva pública).

    Incluye: costo de la prueba de tamizaje (estados vivos elegibles), costo de
    colposcopía/triage y tratamiento al detectar lesión (estados 2, 3 y 4) y
    costo anual de atención del cáncer invasivo (estado 5).
    """
    p_s = P_TAMIZAJE[estrategia] if tamiza else 0.0
    sens = v["sens_hpv"] if estrategia == "hpvdna" else v["sens_pap"]
    c_test = v["c_hpv"] if estrategia == "hpvdna" else v["c_pap"]
    p_det = p_s * sens

    c = np.zeros(N_ESTADOS)
    c_tamizaje = p_s * c_test  # Costo esperado de la prueba en el ciclo.

    # Estados vivos elegibles a tamizaje incurren el costo de la prueba.
    for estado in (SANO_NO_TAM, SANO_TAM_NEG, VPH_POS, NIC_I, NIC_II_III):
        c[estado] += c_tamizaje

    # Manejo al detectar: colposcopía en 2/3/4; LEEP adicional en NIC II/III.
    c[VPH_POS] += p_det * v["c_colpo"]
    c[NIC_I] += p_det * v["c_colpo"]
    c[NIC_II_III] += p_det * (v["c_colpo"] + v["c_leep"])

    # Atención anual del cáncer invasivo.
    c[CANCER] += v["c_cancer"]

    return c


def utilidades_por_estado(v: dict[str, float]) -> np.ndarray:
    """Utilidad EQ-5D por ciclo en cada estado (AVAC por año en el estado)."""
    u = np.zeros(N_ESTADOS)
    u[SANO_NO_TAM] = v["u_sano"]
    u[SANO_TAM_NEG] = v["u_sano"]
    u[VPH_POS] = v["u_vph_nic1"]
    u[NIC_I] = v["u_vph_nic1"]
    u[NIC_II_III] = v["u_nic23"]
    u[CANCER] = v["u_cancer"]
    u[MUERTO] = 0.0
    return u


# ---------------------------------------------------------------------------
# Bloque 4: simulación de la cohorte
# ---------------------------------------------------------------------------

def simular_cohorte(
    v: dict[str, float],
    estrategia: str,
    d: float = DESCUENTO,
    mid_cycle: bool = True,
) -> tuple[float, float]:
    """Simula la cohorte y devuelve (costo, AVAC) descontados por persona.

    Itera la traza ``s[t+1] = s[t] @ P`` sobre ``T_CICLOS`` ciclos, conmutando
    entre la matriz con tamizaje (edad 30-64) y sin tamizaje (>64). Acumula
    costos y AVAC con corrección de medio ciclo (promedio de la membresía al
    inicio y al final de cada ciclo) y descuento a tasa ``d``.
    """
    # Matrices y vectores de pago para los dos regímenes de edad.
    P_on = matriz_transicion_anual(v, estrategia, tamiza=True)
    P_off = matriz_transicion_anual(v, estrategia, tamiza=False)
    c_on = costos_por_estado(v, estrategia, tamiza=True)
    c_off = costos_por_estado(v, estrategia, tamiza=False)
    u_vec = utilidades_por_estado(v)

    estado = np.zeros(N_ESTADOS)
    estado[SANO_NO_TAM] = 1.0

    costo_total = 0.0
    avac_total = 0.0
    for t in range(T_CICLOS):
        tamiza = t < T_TAMIZAJE
        P = P_on if tamiza else P_off
        c_vec = c_on if tamiza else c_off

        nuevo = estado @ P
        # Corrección de medio ciclo: membresía promedio durante el ciclo.
        membresia = 0.5 * (estado + nuevo) if mid_cycle else estado

        factor = 1.0 / (1.0 + d) ** t
        costo_total += factor * float(membresia @ c_vec)
        avac_total += factor * float(membresia @ u_vec)
        estado = nuevo

    return costo_total, avac_total


# ---------------------------------------------------------------------------
# Bloque 5: PSA, DSA, CEAC y EVPI
# ---------------------------------------------------------------------------

def iteracion_psa(muestra: dict[str, float]) -> tuple[float, float, float, float]:
    """Una iteración del PSA: devuelve (C_pap, Q_pap, C_hpv, Q_hpv)."""
    c_pap, q_pap = simular_cohorte(muestra, "pap")
    c_hpv, q_hpv = simular_cohorte(muestra, "hpvdna")
    return c_pap, q_pap, c_hpv, q_hpv


def correr_psa(params: dict[str, dict], n_iter: int = 10_000, semilla: int = 42) -> np.ndarray:
    """Corre el PSA y devuelve un array (n_iter, 4): C_pap, Q_pap, C_hpv, Q_hpv."""
    rng = np.random.default_rng(semilla)
    resultados = np.empty((n_iter, 4))
    for i in range(n_iter):
        muestra = muestrear_parametros(params, rng)
        resultados[i] = iteracion_psa(muestra)
    return resultados


def _rcei(c_pap: float, q_pap: float, c_hpv: float, q_hpv: float) -> float:
    """RCEI incremental HPV-DNA vs PAP: (ΔC)/(ΔQ)."""
    dq = q_hpv - q_pap
    dc = c_hpv - c_pap
    if abs(dq) < 1e-12:
        return float("inf")
    return dc / dq


def rcei_central(v: dict[str, float]) -> tuple[tuple[float, float], tuple[float, float], float]:
    """Pares centrales (C_PAP, Q_PAP), (C_HPV, Q_HPV) y RCEI incremental."""
    c_pap, q_pap = simular_cohorte(v, "pap")
    c_hpv, q_hpv = simular_cohorte(v, "hpvdna")
    return (c_pap, q_pap), (c_hpv, q_hpv), _rcei(c_pap, q_pap, c_hpv, q_hpv)


def dsa_tornado(params: dict[str, dict], top_n: int = 10) -> list[tuple[str, float, float, float]]:
    """DSA univariante a ±20% (o IC) sobre el RCEI.

    Devuelve una lista ordenada de mayor a menor amplitud del RCEI inducido:
    (nombre, rcei_bajo, rcei_alto, amplitud).
    """
    base = valores_centrales(params)
    filas: list[tuple[str, float, float, float]] = []
    for nombre, spec in params.items():
        if spec["tipo"] == "constante":
            continue
        if spec["ic"] is not None:
            lo, hi = spec["ic"]
        else:
            lo = spec["valor"] * 0.80
            hi = spec["valor"] * 1.20

        v_lo = dict(base)
        v_lo[nombre] = lo
        _, _, rcei_lo = rcei_central(v_lo)

        v_hi = dict(base)
        v_hi[nombre] = hi
        _, _, rcei_hi = rcei_central(v_hi)

        if not (np.isfinite(rcei_lo) and np.isfinite(rcei_hi)):
            amplitud = float("inf")
        else:
            amplitud = abs(rcei_hi - rcei_lo)
        filas.append((nombre, rcei_lo, rcei_hi, amplitud))

    filas.sort(key=lambda f: (np.isinf(f[3]), f[3]), reverse=True)
    return filas[:top_n]


def _nmb(psa: np.ndarray, lam: float) -> tuple[np.ndarray, np.ndarray]:
    """Beneficio neto monetario por iteración para PAP y HPV-DNA."""
    nmb_pap = lam * psa[:, 1] - psa[:, 0]
    nmb_hpv = lam * psa[:, 3] - psa[:, 2]
    return nmb_pap, nmb_hpv


def prob_costo_efectividad(psa: np.ndarray, lam: float) -> float:
    """Probabilidad de que HPV-DNA sea costo-efectivo frente a PAP al umbral lam."""
    nmb_pap, nmb_hpv = _nmb(psa, lam)
    return float(np.mean(nmb_hpv > nmb_pap))


def ceac(psa: np.ndarray, lambdas: np.ndarray) -> np.ndarray:
    """Curva de aceptabilidad: prob. de costo-efectividad de HPV-DNA por umbral."""
    return np.array([prob_costo_efectividad(psa, lam) for lam in lambdas])


def evpi_per_capita(psa: np.ndarray, lam: float) -> float:
    """EVPI per cápita al umbral lam: E[max NMB] - max E[NMB]."""
    nmb_pap, nmb_hpv = _nmb(psa, lam)
    nmb = np.column_stack([nmb_pap, nmb_hpv])
    e_max = float(np.mean(np.max(nmb, axis=1)))     # Información perfecta.
    max_e = float(np.max(np.mean(nmb, axis=0)))     # Decisión bajo info actual.
    return max(e_max - max_e, 0.0)


def evpi_poblacional(
    evpi_pc: float,
    n_elegible: int = N_ELEGIBLE,
    horizonte: int = HORIZONTE_DECISION,
    d: float = DESCUENTO,
) -> float:
    """EVPI poblacional: EVPI per cápita por población elegible y horizonte descontado."""
    factor_pob = sum(1.0 / (1.0 + d) ** t for t in range(horizonte))
    return evpi_pc * n_elegible * factor_pob


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    """Ejecuta el modelo y reporta los resultados centrales, PSA, EVPI y DSA."""
    t0 = time.perf_counter()
    params = parametros_cuadro_11_2()
    base = valores_centrales(params)

    # 1) Resultados centrales (sin PSA).
    (c_pap, q_pap), (c_hpv, q_hpv), rcei = rcei_central(base)

    # 2) PSA con 10 000 iteraciones.
    psa = correr_psa(params, n_iter=10_000, semilla=42)

    # 3) Probabilidad de costo-efectividad al umbral peruano vigente.
    prob_ce = prob_costo_efectividad(psa, LAMBDA_PERU)

    # 4) EVPI per cápita y poblacional.
    evpi_pc = evpi_per_capita(psa, LAMBDA_PERU)
    evpi_pob = evpi_poblacional(evpi_pc)

    # 5) DSA tornado (top-5).
    tornado = dsa_tornado(params, top_n=5)

    elapsed = time.perf_counter() - t0

    print("=" * 70)
    print("Caja 11.1 — Modelo costo-utilidad de tamizaje de VPH (Perú)")
    print("Script pedagógico; cifras estilizadas (Cuadro 11.2 de final.md).")
    print("=" * 70)
    print("\n[Resultados centrales por mujer, descontados al 3%]")
    print(f"  (C_PAP, Q_PAP)  = (S/. {c_pap:,.2f} ; {q_pap:.4f} AVAC)")
    print(f"  (C_HPV, Q_HPV)  = (S/. {c_hpv:,.2f} ; {q_hpv:.4f} AVAC)")
    print(f"  Delta C = S/. {c_hpv - c_pap:,.2f} ; Delta Q = {q_hpv - q_pap:.5f} AVAC")
    if np.isfinite(rcei):
        signo = "(HPV-DNA dominante)" if (c_hpv < c_pap and q_hpv > q_pap) else ""
        print(f"  RCEI incremental = S/. {rcei:,.2f} por AVAC {signo}")
    else:
        print("  RCEI incremental = indefinido (ΔQ ≈ 0)")

    print("\n[Análisis de sensibilidad probabilístico, 10 000 iteraciones]")
    print(f"  Prob. costo-efectividad HPV-DNA al umbral S/. {LAMBDA_PERU:,.0f}/AVAC = {prob_ce:.3f}")

    print("\n[Valor esperado de información perfecta]")
    print(f"  EVPI per cápita (umbral peruano) = S/. {evpi_pc:,.2f} por mujer")
    print(f"  EVPI poblacional (n={N_ELEGIBLE:,}, H={HORIZONTE_DECISION} años, d=3%) "
          f"= S/. {evpi_pob:,.0f}")

    print("\n[Top-5 DSA tornado: amplitud del RCEI por parámetro]")
    for nombre, r_lo, r_hi, amp in tornado:
        amp_txt = "inf" if np.isinf(amp) else f"S/. {amp:,.0f}"
        print(f"  {nombre:<22} amplitud RCEI = {amp_txt}")

    print(f"\n[Tiempo de ejecución: {elapsed:.2f} s]")


if __name__ == "__main__":
    main()
