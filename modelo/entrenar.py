"""
Entrena una versión del modelo clínico, la exporta a ONNX y mide su F1 macro.

La métrica se calcula ejecutando el archivo .onnx con onnxruntime sobre los
datos de prueba, es decir, sobre el mismo artefacto que se despliega.

Uso:
    python modelo/entrenar.py --version v1
"""

import argparse
import csv
from pathlib import Path

import numpy as np
import onnxruntime as ort
from skl2onnx import to_onnx
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

# v1: un modelo lineal aproxima mal reglas basadas en umbrales.
# v2: un árbol aprende umbrales de forma natural.
MODELOS = {
    "v1": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
    "v2": lambda: DecisionTreeClassifier(max_depth=6, random_state=0),
}


def leer_csv(ruta):
    """Devuelve las entradas como matriz float32 de 4 columnas y las etiquetas."""
    with open(ruta, encoding="utf-8") as archivo:
        filas = list(csv.DictReader(archivo))
    entradas = np.array(
        [
            [
                float(f["temperatura"]),
                float(f["duracion_dias"]),
                float(f["severidad_dolor"]),
                float(f["biomarcador_anormal"]),
            ]
            for f in filas
        ],
        dtype=np.float32,
    )
    etiquetas = np.array([f["estado"] for f in filas])
    return entradas, etiquetas


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--version", choices=MODELOS, required=True)
    parser.add_argument("--datos", type=Path, default=Path("modelo/artefactos"))
    args = parser.parse_args()

    x_entrenamiento, y_entrenamiento = leer_csv(args.datos / "datos_entrenamiento.csv")
    x_prueba, y_prueba = leer_csv(args.datos / "datos_prueba.csv")

    modelo = MODELOS[args.version]()
    modelo.fit(x_entrenamiento, y_entrenamiento)

    # zipmap=False entrega las probabilidades como tensor en lugar de una
    # lista de diccionarios, que es más simple de leer desde la aplicación.
    onnx_modelo = to_onnx(
        modelo,
        x_entrenamiento[:1],
        options={"zipmap": False},
        target_opset={"": 17, "ai.onnx.ml": 3},
    )
    ruta_onnx = args.datos / f"modelo-{args.version}.onnx"
    ruta_onnx.write_bytes(onnx_modelo.SerializeToString())

    sesion = ort.InferenceSession(str(ruta_onnx), providers=["CPUExecutionProvider"])
    nombre_entrada = sesion.get_inputs()[0].name
    predicciones = sesion.run(None, {nombre_entrada: x_prueba})[0]

    print(f"{ruta_onnx}: {ruta_onnx.stat().st_size / 1024:.1f} KB")
    print(classification_report(y_prueba, predicciones, digits=3, zero_division=0))
    print(f"F1 macro ({args.version}): {f1_score(y_prueba, predicciones, average='macro'):.4f}")


if __name__ == "__main__":
    main()
