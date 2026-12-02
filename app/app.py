"""
Servicio web del modelo clínico ONNX.

Rutas:
    GET  /          Formulario web.
    POST /          Procesa el formulario y muestra el resultado.
    GET  /predecir  Predicción con parámetros en la URL.
    POST /predecir  Predicción con un JSON.
    GET  /health    Estado del servicio, ambiente y modelo desplegado.

Variables de entorno:
    AMBIENTE       dev, prod o local (por defecto local).
    MODELO_RUTA    Ruta del archivo .onnx (por defecto modelo.onnx).
    MODELO_NOMBRE  Nombre del modelo desplegado, p. ej. modelo-v1.onnx.
    BUCKET         Bucket de las predicciones; sin él se escriben en disco.
    AWS_REGION     Región de AWS (por defecto us-east-2).
"""

import os
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

from modelo import ModeloClinico
from registro import RegistroPredicciones

AMBIENTE = os.environ.get("AMBIENTE", "local")
MODELO_NOMBRE = os.environ.get("MODELO_NOMBRE", "modelo.onnx")

modelo = ModeloClinico(os.environ.get("MODELO_RUTA", "modelo.onnx"))
registro = RegistroPredicciones(
    AMBIENTE,
    bucket=os.environ.get("BUCKET"),
    region=os.environ.get("AWS_REGION", "us-east-2"),
)

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False

VALORES_INICIALES = {
    "temperatura": "36.6",
    "duracion_dias": "1",
    "severidad_dolor": "1",
    "biomarcador_anormal": "0",
}


def leer_numero(datos, campo, entero=False, defecto=None):
    """Lee un parámetro numérico. Lanza ValueError con un mensaje claro."""
    valor = datos.get(campo)
    if valor in (None, ""):
        if defecto is None:
            raise ValueError(f"Falta el parámetro {campo}.")
        return defecto
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} debe ser numérico.") from None
    if entero:
        if not numero.is_integer():
            raise ValueError(f"{campo} debe ser un número entero.")
        return int(numero)
    return numero


def validar_entradas(datos):
    """Convierte y valida las entradas; el biomarcador es opcional."""
    temperatura = leer_numero(datos, "temperatura")
    dias = leer_numero(datos, "duracion_dias", entero=True)
    dolor = leer_numero(datos, "severidad_dolor", entero=True)
    biomarcador = leer_numero(datos, "biomarcador_anormal", entero=True, defecto=0)

    if not 30 <= temperatura <= 45:
        raise ValueError("temperatura debe estar entre 30 y 45 °C.")
    if dias < 1:
        raise ValueError("duracion_dias debe ser al menos 1.")
    if not 0 <= dolor <= 10:
        raise ValueError("severidad_dolor debe estar entre 0 y 10.")
    if biomarcador not in (0, 1):
        raise ValueError("biomarcador_anormal debe ser 0 o 1.")

    return {
        "temperatura": temperatura,
        "duracion_dias": dias,
        "severidad_dolor": dolor,
        "biomarcador_anormal": biomarcador,
    }


def predecir_y_registrar(datos):
    """Valida, predice y agrega la línea al archivo de predicciones."""
    entradas = validar_entradas(datos)
    estado, probabilidad = modelo.predecir(**entradas)
    resultado = {
        "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ambiente": AMBIENTE,
        "modelo": MODELO_NOMBRE,
        **entradas,
        "estado": estado,
        "probabilidad": round(probabilidad, 4),
    }
    registro.registrar(resultado)
    return resultado


@app.route("/", methods=["GET", "POST"])
def index():
    resultado, error, valores = None, None, VALORES_INICIALES
    if request.method == "POST":
        valores = {campo: request.form.get(campo, "") for campo in VALORES_INICIALES}
        try:
            resultado = predecir_y_registrar(valores)
        except ValueError as exc:
            error = str(exc)
    return render_template(
        "index.html",
        ambiente=AMBIENTE,
        modelo=MODELO_NOMBRE,
        resultado=resultado,
        error=error,
        valores=valores,
    )


@app.route("/predecir", methods=["GET", "POST"])
def predecir():
    datos = request.get_json(silent=True) if request.method == "POST" else request.args
    if request.method == "POST" and not isinstance(datos, dict):
        return jsonify({"error": "Envíe un objeto JSON con los parámetros."}), 400
    try:
        return jsonify(predecir_y_registrar(datos)), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/health")
def health():
    return jsonify({"estado": "ok", "ambiente": AMBIENTE, "modelo": MODELO_NOMBRE}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
