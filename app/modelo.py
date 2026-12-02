"""
Inferencia con el modelo clínico en formato ONNX.

El modelo recibe un tensor float32 de forma [N, 4] con las columnas
temperatura, duracion_dias, severidad_dolor y biomarcador_anormal, y devuelve
la etiqueta del estado y las probabilidades de las 5 clases.
"""

import numpy as np
import onnxruntime as ort


class ModeloClinico:
    def __init__(self, ruta):
        # Se carga una sola vez al arrancar: si el archivo no existe, el
        # contenedor falla de inmediato en lugar de quedar activo sin modelo.
        self._sesion = ort.InferenceSession(ruta, providers=["CPUExecutionProvider"])
        self._entrada = self._sesion.get_inputs()[0].name

    def predecir(self, temperatura, duracion_dias, severidad_dolor, biomarcador_anormal):
        """Devuelve el estado estimado y su probabilidad."""
        x = np.array(
            [[temperatura, duracion_dias, severidad_dolor, biomarcador_anormal]],
            dtype=np.float32,
        )
        etiquetas, probabilidades = self._sesion.run(None, {self._entrada: x})
        return str(etiquetas[0]), float(probabilidades[0].max())
