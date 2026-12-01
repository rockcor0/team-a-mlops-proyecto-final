"""
Configuración compartida de las pruebas.

El modelo y los datos de prueba no están en el repositorio: el pipeline los
descarga de S3 a artefactos/ antes de correr pytest. Para correr las pruebas
localmente:

    aws s3 cp $MODELO_URI artefactos/modelo.onnx
    aws s3 cp $DATOS_PRUEBA_URI artefactos/datos_prueba.csv
    pytest
"""

import csv
import io
import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest

RAIZ = Path(__file__).resolve().parent.parent
RUTA_MODELO = Path(os.environ.get("MODELO_RUTA", RAIZ / "artefactos" / "modelo.onnx"))
RUTA_DATOS = Path(os.environ.get("DATOS_PRUEBA_RUTA", RAIZ / "artefactos" / "datos_prueba.csv"))


def leer_modelo_env():
    """Valores de modelo.env; las variables de entorno tienen prioridad."""
    valores = {}
    for linea in (RAIZ / "modelo.env").read_text(encoding="utf-8").splitlines():
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            valores[clave] = os.environ.get(clave, valor)
    return valores


def exigir_archivo(ruta):
    if not ruta.exists():
        pytest.fail(f"No existe {ruta}. Descárguelo de S3 antes de correr las pruebas.")


@pytest.fixture(scope="session")
def umbral_f1():
    return float(leer_modelo_env()["UMBRAL_F1"])


@pytest.fixture(scope="session")
def sesion_onnx():
    exigir_archivo(RUTA_MODELO)
    return ort.InferenceSession(str(RUTA_MODELO), providers=["CPUExecutionProvider"])


@pytest.fixture(scope="session")
def datos_prueba():
    """Entradas como matriz float32 de 4 columnas y etiquetas esperadas."""
    exigir_archivo(RUTA_DATOS)
    with open(RUTA_DATOS, encoding="utf-8") as archivo:
        filas = list(csv.DictReader(archivo))
    columnas = ["temperatura", "duracion_dias", "severidad_dolor", "biomarcador_anormal"]
    entradas = np.array([[float(f[c]) for c in columnas] for f in filas], dtype=np.float32)
    etiquetas = np.array([f["estado"] for f in filas])
    return entradas, etiquetas


class S3Falso:
    """Sustituto mínimo del cliente de S3: guarda los objetos en un diccionario."""

    class exceptions:
        class NoSuchKey(Exception):
            pass

    def __init__(self):
        self.objetos = {}
        self.fallar = False

    def get_object(self, Bucket, Key):
        if self.fallar:
            raise ConnectionError("S3 no disponible")
        if (Bucket, Key) not in self.objetos:
            raise self.exceptions.NoSuchKey()
        return {"Body": io.BytesIO(self.objetos[(Bucket, Key)])}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.objetos[(Bucket, Key)] = Body

    def lineas(self, Bucket, Key):
        return self.objetos.get((Bucket, Key), b"").decode("utf-8").splitlines()


@pytest.fixture
def s3_falso():
    return S3Falso()


@pytest.fixture
def cliente(monkeypatch, s3_falso):
    """Cliente de pruebas de Flask para el ambiente dev, con S3 sustituido."""
    exigir_archivo(RUTA_MODELO)
    monkeypatch.setenv("MODELO_RUTA", str(RUTA_MODELO))
    monkeypatch.setenv("AMBIENTE", "dev")
    monkeypatch.setenv("MODELO_NOMBRE", "modelo-prueba.onnx")

    import app as modulo_app
    import registro

    monkeypatch.setattr(registro.boto3, "client", lambda *args, **kwargs: s3_falso)
    monkeypatch.setattr(modulo_app, "AMBIENTE", "dev")
    monkeypatch.setattr(modulo_app, "MODELO_NOMBRE", "modelo-prueba.onnx")
    monkeypatch.setattr(
        modulo_app, "registro", registro.RegistroPredicciones("dev", bucket="bucket-prueba")
    )
    return modulo_app.app.test_client()
