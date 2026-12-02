"""
Genera los datos sintéticos de entrenamiento y de prueba del caso clínico.

Las reglas de la Entrega 1 actúan como el experto que etiqueta cada caso.
Después de etiquetar se agrega ruido de medición y se cambia una fracción de
etiquetas, para que los casos cercanos a los umbrales sean ambiguos y la
métrica del modelo tenga sentido.

Uso:
    python modelo/generar_datos.py --salida modelo/artefactos
"""

import argparse
import csv
from pathlib import Path

import numpy as np

COLUMNAS = ["temperatura", "duracion_dias", "severidad_dolor", "biomarcador_anormal"]
ESTADOS = [
    "NO ENFERMO",
    "ENFERMEDAD LEVE",
    "ENFERMEDAD AGUDA",
    "ENFERMEDAD CRÓNICA",
    "ENFERMEDAD TERMINAL",
]

# Conjuntos que se generan: nombre del archivo, filas por clase y semilla.
# Semillas distintas garantizan que la prueba no repite casos del entrenamiento.
CONJUNTOS = [
    ("datos_entrenamiento.csv", 1000, 1),
    ("datos_prueba.csv", 200, 2),
]

FRACCION_ETIQUETAS_CAMBIADAS = 0.05


def etiquetar(temperatura, dias, dolor, biomarcador):
    """Reglas clínicas de la Entrega 1, evaluadas en el mismo orden."""
    if temperatura <= 37.2 and dias <= 2 and dolor <= 2 and biomarcador == 0:
        return "NO ENFERMO"
    if dias >= 60 and dolor >= 9 and biomarcador == 1:
        return "ENFERMEDAD TERMINAL"
    if dias >= 30 or (dias >= 14 and biomarcador == 1):
        return "ENFERMEDAD CRÓNICA"
    if temperatura >= 38.5 or dolor >= 7 or biomarcador == 1:
        return "ENFERMEDAD AGUDA"
    return "ENFERMEDAD LEVE"


def muestrear_paciente(rng):
    """Un paciente al azar. La duración sigue una escala logarítmica para que
    los cuadros cortos (NO ENFERMO, LEVE) no sean casi inexistentes."""
    temperatura = round(rng.uniform(35.5, 41.0), 1)
    dias = int(round(np.exp(rng.uniform(0, np.log(180)))))
    dolor = int(rng.integers(0, 11))
    biomarcador = int(rng.integers(0, 2))
    return temperatura, dias, dolor, biomarcador


def agregar_ruido(rng, temperatura, dias, dolor, biomarcador):
    """Error de medición: termómetro, duración reportada por el paciente y
    percepción subjetiva del dolor. El biomarcador es un resultado de
    laboratorio y no lleva ruido."""
    temperatura = round(temperatura + rng.normal(0, 0.3), 1)
    dias = max(1, int(round(dias * rng.uniform(0.85, 1.15))))
    dolor = int(np.clip(dolor + rng.integers(-1, 2), 0, 10))
    return temperatura, dias, dolor, biomarcador


def generar(filas_por_clase, semilla):
    """Filas balanceadas por clase, con ruido y etiquetas cambiadas."""
    rng = np.random.default_rng(semilla)
    por_clase = {estado: [] for estado in ESTADOS}

    while any(len(filas) < filas_por_clase for filas in por_clase.values()):
        paciente = muestrear_paciente(rng)
        estado = etiquetar(*paciente)
        if len(por_clase[estado]) < filas_por_clase:
            por_clase[estado].append((*agregar_ruido(rng, *paciente), estado))

    filas = [fila for filas_estado in por_clase.values() for fila in filas_estado]
    for i in range(len(filas)):
        if rng.random() < FRACCION_ETIQUETAS_CAMBIADAS:
            otros = [e for e in ESTADOS if e != filas[i][4]]
            filas[i] = (*filas[i][:4], otros[rng.integers(len(otros))])

    rng.shuffle(filas)
    return filas


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--salida", type=Path, default=Path("modelo/artefactos"))
    args = parser.parse_args()
    args.salida.mkdir(parents=True, exist_ok=True)

    for nombre, filas_por_clase, semilla in CONJUNTOS:
        filas = generar(filas_por_clase, semilla)
        ruta = args.salida / nombre
        with open(ruta, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.writer(archivo)
            escritor.writerow(COLUMNAS + ["estado"])
            escritor.writerows(filas)
        print(f"{ruta}: {len(filas)} filas (semilla {semilla})")


if __name__ == "__main__":
    main()
