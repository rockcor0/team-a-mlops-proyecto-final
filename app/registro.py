"""
Registro de cada predicción como una línea JSON en predicciones_<ambiente>.txt.

Con BUCKET definido, el archivo vive en s3://<BUCKET>/predicciones/. S3 no
permite agregar líneas a un objeto existente, así que cada registro lee el
archivo, le agrega la línea y lo reescribe. Un candado evita que dos hilos
pierdan líneas al escribir a la vez; basta porque cada ambiente corre un solo
proceso. Sin BUCKET, el archivo se escribe en el disco local.
"""

import json
import logging
import threading

import boto3

log = logging.getLogger(__name__)


class RegistroPredicciones:
    def __init__(self, ambiente, bucket=None, region="us-east-2"):
        self.nombre = f"predicciones_{ambiente}.txt"
        self.bucket = bucket
        self.clave = f"predicciones/{self.nombre}"
        self._candado = threading.Lock()
        self._s3 = boto3.client("s3", region_name=region) if bucket else None

    def registrar(self, registro):
        """Agrega el registro al archivo. Si falla, lo deja en el log y
        devuelve False: la predicción ya se calculó y se entrega igual."""
        linea = json.dumps(registro, ensure_ascii=False) + "\n"
        try:
            with self._candado:
                if self.bucket:
                    self._agregar_en_s3(linea)
                else:
                    with open(self.nombre, "a", encoding="utf-8") as archivo:
                        archivo.write(linea)
            return True
        except Exception:
            log.exception("No se pudo registrar la predicción en %s", self.nombre)
            return False

    def _agregar_en_s3(self, linea):
        try:
            actual = self._s3.get_object(Bucket=self.bucket, Key=self.clave)["Body"].read()
        except self._s3.exceptions.NoSuchKey:
            actual = b""
        self._s3.put_object(
            Bucket=self.bucket,
            Key=self.clave,
            Body=actual + linea.encode("utf-8"),
            ContentType="text/plain; charset=utf-8",
        )
