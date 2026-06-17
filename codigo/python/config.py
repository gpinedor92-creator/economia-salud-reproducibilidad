"""Rutas base del repositorio de reproducibilidad.

Calcula la raíz del repositorio a partir de la ubicación de este archivo, de
modo que los scripts puedan ejecutarse desde cualquier directorio. La raíz puede
sobreescribirse con la variable de entorno LIBRO_ECONSALUD_ROOT.
"""
import os
from pathlib import Path

BASE = Path(os.environ.get("LIBRO_ECONSALUD_ROOT",
                           Path(__file__).resolve().parents[2]))
DATA_DIR = BASE / "datos"        # el lector coloca aquí los microdatos
OUT_DIR = BASE / "resultados"    # los scripts escriben aquí sus salidas
OUT_DIR.mkdir(parents=True, exist_ok=True)
