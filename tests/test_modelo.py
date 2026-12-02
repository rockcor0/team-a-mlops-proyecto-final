"""
Pruebas del modelo ONNX descargado de S3, exigidas por la etapa test.

1. El modelo responde con las entradas canónicas, una por estado.
2. La F1 macro sobre los datos de prueba no cae por debajo de UMBRAL_F1.
"""

import numpy as np
import pytest
from sklearn.metrics import f1_score

# (temperatura, duracion_dias, severidad_dolor, biomarcador_anormal) → estado.
# Casos claros, lejos de los umbrales de las reglas clínicas.
ENTRADAS_CANONICAS = [
    ((36.6, 1, 1, 0), "NO ENFERMO"),
    ((37.6, 3, 4, 0), "ENFERMEDAD LEVE"),
    ((39.1, 4, 8, 1), "ENFERMEDAD AGUDA"),
    ((37.4, 45, 5, 1), "ENFERMEDAD CRÓNICA"),
    ((37.0, 120, 9, 1), "ENFERMEDAD TERMINAL"),
]


def predecir(sesion, entradas):
    nombre = sesion.get_inputs()[0].name
    etiquetas, probabilidades = sesion.run(None, {nombre: np.asarray(entradas, dtype=np.float32)})
    return etiquetas, probabilidades


@pytest.mark.parametrize(
    "entrada, esperado",
    ENTRADAS_CANONICAS,
    ids=["NO_ENFERMO", "LEVE", "AGUDA", "CRONICA", "TERMINAL"],
)
def test_modelo_responde_con_entradas_definidas(sesion_onnx, entrada, esperado):
    etiquetas, probabilidades = predecir(sesion_onnx, [entrada])

    assert etiquetas[0] == esperado
    assert probabilidades.shape == (1, 5)
    assert probabilidades[0].sum() == pytest.approx(1.0, abs=1e-4)


def test_f1_macro_no_cae_bajo_el_umbral(sesion_onnx, datos_prueba, umbral_f1):
    entradas, esperadas = datos_prueba
    etiquetas, _ = predecir(sesion_onnx, entradas)

    f1 = f1_score(esperadas, etiquetas, average="macro")
    print(f"\nF1 macro: {f1:.4f} (umbral {umbral_f1})")
    assert f1 >= umbral_f1, f"F1 macro {f1:.4f} por debajo del umbral {umbral_f1}"
