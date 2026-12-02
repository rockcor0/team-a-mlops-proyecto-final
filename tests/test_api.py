"""
Pruebas de la API y del registro de predicciones, con S3 sustituido.
"""

import json

CLAVE = ("bucket-prueba", "predicciones/predicciones_dev.txt")
CASO_AGUDA = {"temperatura": 39.1, "duracion_dias": 4, "severidad_dolor": 8, "biomarcador_anormal": 1}


def test_health_informa_ambiente_y_modelo(cliente):
    respuesta = cliente.get("/health")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {
        "estado": "ok",
        "ambiente": "dev",
        "modelo": "modelo-prueba.onnx",
    }


def test_prediccion_valida_agrega_una_linea(cliente, s3_falso):
    respuesta = cliente.post("/predecir", json=CASO_AGUDA)

    assert respuesta.status_code == 200
    assert respuesta.get_json()["estado"] == "ENFERMEDAD AGUDA"
    lineas = s3_falso.lineas(*CLAVE)
    assert len(lineas) == 1
    registro = json.loads(lineas[0])
    assert registro["ambiente"] == "dev"
    assert registro["modelo"] == "modelo-prueba.onnx"
    assert registro["estado"] == "ENFERMEDAD AGUDA"
    assert {"fecha", "probabilidad", *CASO_AGUDA} <= registro.keys()


def test_entrada_invalida_responde_400_y_no_registra(cliente, s3_falso):
    respuesta = cliente.get("/predecir?temperatura=50&duracion_dias=3&severidad_dolor=4")

    assert respuesta.status_code == 400
    assert "temperatura" in respuesta.get_json()["error"]
    assert s3_falso.lineas(*CLAVE) == []


def test_registro_conserva_las_lineas_anteriores(cliente, s3_falso):
    cliente.post("/predecir", json=CASO_AGUDA)
    primera = s3_falso.lineas(*CLAVE)[0]
    cliente.get("/predecir?temperatura=37.6&duracion_dias=3&severidad_dolor=4")

    lineas = s3_falso.lineas(*CLAVE)
    assert len(lineas) == 2
    assert lineas[0] == primera
    assert json.loads(lineas[1])["biomarcador_anormal"] == 0


def test_falla_de_s3_no_impide_la_prediccion(cliente, s3_falso):
    s3_falso.fallar = True

    respuesta = cliente.post("/predecir", json=CASO_AGUDA)

    assert respuesta.status_code == 200
    assert respuesta.get_json()["estado"] == "ENFERMEDAD AGUDA"
