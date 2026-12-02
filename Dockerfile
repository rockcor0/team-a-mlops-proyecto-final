# Imagen del servicio clínico. El modelo no está en el repositorio: el
# pipeline lo descarga de S3 a artefactos/modelo.onnx antes de construir.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ .
COPY artefactos/modelo.onnx /app/modelo.onnx

# Nombre del modelo que lleva la imagen (p. ej. modelo-v1.onnx). AMBIENTE y
# BUCKET no van aquí: los define ECS, así la misma imagen sirve en dev y prod.
ARG MODELO_NOMBRE=modelo.onnx
ENV MODELO_RUTA=/app/modelo.onnx \
    MODELO_NOMBRE=${MODELO_NOMBRE}

# Usuario sin privilegios. El código en /app queda de solo lectura; el
# directorio de trabajo es el home del usuario, donde sí puede escribir.
RUN useradd --create-home --uid 1000 servicio
USER servicio
WORKDIR /home/servicio

EXPOSE 5000

# Un proceso con 4 hilos: el candado del registro de predicciones solo
# protege dentro de un mismo proceso.
CMD ["gunicorn", "--pythonpath", "/app", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "app:app"]
