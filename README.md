# Despliegue automático de un modelo ONNX de diagnóstico clínico

Sistema que despliega automáticamente nuevas versiones de un modelo de clasificación clínica. Cada push a `dev` o `prod` prueba el modelo referenciado en [`modelo.env`](modelo.env), construye un contenedor con él y actualiza el endpoint del ambiente correspondiente en AWS. Cada predicción queda registrada en un archivo de texto en S3.

| Ambiente | Rama | Endpoint |
| :--- | :--- | :--- |
| Desarrollo | `dev` | http://3.150.55.99:8080 |
| Producción | `prod` | http://3.150.55.99 |

Proyecto final de Electiva III — MLOps Engineering, Maestría en IA Aplicada (ICESI). **Equipo A:** Ricardo Delgado, David Valencia y Alonso Arbeláez.

**Antecedente:** implementa el pipeline propuesto en la Entrega 3 del repositorio [team-a-mlops-U2](https://github.com/rockcor0/team-a-mlops-U2), con el mismo caso clínico y las mismas entradas.

## Arquitectura

```mermaid
flowchart LR
    dev["Rama dev"] -- push --> gha
    prod["Rama prod"] -- push --> gha
    pr["Pull request"] -. solo test .-> gha

    subgraph gha["GitHub Actions"]
        test["test<br/>pruebas del modelo y de la API"] --> build["build-promote<br/>imagen, prueba de humo y despliegue"]
    end

    gha -- "OIDC: credenciales temporales" --> aws

    subgraph aws["AWS us-east-2"]
        s3[("S3<br/>modelos/<br/>datos-prueba/<br/>predicciones/")]
        ecr[("ECR<br/>imágenes")]
        subgraph ec2["ECS en una EC2 · 3.150.55.99"]
            cdev["Contenedor dev<br/>puerto 8080"]
            cprod["Contenedor prod<br/>puerto 80"]
        end
    end

    s3 -- "modelo y datos de prueba" --> test
    s3 -- "modelo" --> build
    build -- "imagen con el modelo" --> ecr
    build -- "actualiza el servicio" --> ec2
    ecr --> cdev & cprod
    cdev & cprod -- "una línea por predicción" --> s3
    usuario(["Usuario"]) --> cdev & cprod
```

## Cómo se despliega un modelo nuevo

1. **Publicar el modelo en S3** (acción deliberada del equipo; el pipeline no puede escribir en `modelos/`):
   ```bash
   aws s3 cp modelo-v2.onnx s3://team-a-mlops-proyecto-final/modelos/modelo-v2.onnx
   ```
2. **Cambiar la referencia en `dev`:** editar `MODELO_URI` en [`modelo.env`](modelo.env) y hacer push. El pipeline prueba el modelo y, si supera el umbral de la métrica, lo despliega en dev.
3. **Promover a producción:** abrir un *pull request* de `dev` a `prod`. La etapa `test` debe pasar para poder mezclarlo; al mezclar, el pipeline despliega en prod.

Cada rama tiene su propio `modelo.env`, así que dev puede servir una versión nueva mientras prod sigue con la anterior.

## Dónde está cada cosa

| Elemento | Ubicación |
| :--- | :--- |
| Modelos ONNX | `s3://team-a-mlops-proyecto-final/modelos/` (`modelo-v1.onnx`, `modelo-v2.onnx`) |
| Datos de prueba | `s3://team-a-mlops-proyecto-final/datos-prueba/datos_prueba.csv` |
| Predicciones | `s3://team-a-mlops-proyecto-final/predicciones/predicciones_dev.txt` y `predicciones_prod.txt` |
| Referencia al modelo desplegado | [`modelo.env`](modelo.env): `MODELO_URI`, `DATOS_PRUEBA_URI` y `UMBRAL_F1` |
| Imágenes | ECR `servicio-clinico`, etiquetadas `<ambiente>-<commit>-<intento>` |

Ningún archivo `.onnx` ni `.csv` está en el repositorio.

```
app/                 Servicio Flask: inferencia ONNX, formulario y registro de predicciones
modelo/              Generación de datos sintéticos y entrenamiento de v1 y v2
tests/               Pruebas del modelo y de la API
infra/               Políticas de IAM, definiciones de tarea de ECS y user data de la EC2
docs/                Guía de la infraestructura en AWS
.github/workflows/   Pipeline CI/CD
Dockerfile           Imagen del servicio con el modelo descargado de S3
modelo.env           Referencia al modelo que despliega la rama
```

## Pipeline

[`.github/workflows/cicd.yml`](.github/workflows/cicd.yml) se ejecuta en cada push a `dev` o `prod` (ambas etapas) y en cada *pull request* hacia ellas (solo `test`).

| Etapa | Pasos |
| :--- | :--- |
| `test` | Credenciales por OIDC → descarga del modelo y de los datos de prueba desde S3 → pruebas |
| `build-promote` | Descarga del modelo → `docker build` → prueba de humo del contenedor → subida a ECR → despliegue en el servicio ECS de la rama → verificación de que el endpoint público sirve el modelo de `modelo.env` |

`build-promote` solo corre si `test` pasa. Si el contenedor nuevo no arranca en ECS, el servicio vuelve automáticamente a la versión anterior.

**Pruebas** ([`tests/`](tests)):

| Prueba | Qué verifica |
| :--- | :--- |
| El modelo responde con entradas definidas | Las 5 entradas canónicas, una por estado, devuelven el estado esperado |
| La métrica no cae del umbral | La F1 macro sobre los datos de prueba es al menos `UMBRAL_F1` (0,75) |
| API y registro | `/health`, una línea por predicción, rechazo de entradas inválidas, conservación de las líneas anteriores y respuesta aunque S3 falle (con S3 sustituido en memoria) |

## Modelo

Clasifica a un paciente en NO ENFERMO, ENFERMEDAD LEVE, AGUDA, CRÓNICA o TERMINAL a partir de temperatura, días con síntomas, severidad del dolor (0 a 10) y biomarcador anormal (0 o 1).

Los datos son sintéticos ([`modelo/generar_datos.py`](modelo/generar_datos.py)): las reglas clínicas de la Entrega 1 etiquetan cada caso, con clases balanceadas, ruido de medición y un 5 % de etiquetas cambiadas, para que los casos cercanos a los umbrales sean ambiguos. Entrenamiento y prueba usan semillas distintas.

| Versión | Clasificador | F1 macro |
| :--- | :--- | :--- |
| v1 | Regresión logística | 0,799 |
| v2 | Árbol de decisión (profundidad 6) | 0,919 |

El umbral de 0,75 deja margen bajo la v1 y bloquea un modelo claramente peor. La F1 macro pesa igual las cinco clases, así que un modelo que falle en una clase poco frecuente no pasa.

## Uso

**Interfaz web:** abrir el endpoint en el navegador. La franja superior indica el ambiente y el modelo desplegado; los botones cargan un caso de cada estado.

**API:**

```bash
# Predicción con JSON (el biomarcador es opcional; por defecto 0)
curl -X POST http://3.150.55.99/predecir -H "Content-Type: application/json" \
  -d '{"temperatura": 39.1, "duracion_dias": 4, "severidad_dolor": 8, "biomarcador_anormal": 1}'

# Predicción con parámetros en la URL
curl "http://3.150.55.99/predecir?temperatura=37.6&duracion_dias=3&severidad_dolor=4"

# Ambiente y modelo desplegado
curl http://3.150.55.99/health
```

Cada predicción agrega una línea al archivo del ambiente:

```json
{"fecha": "2026-12-02T23:29:15Z", "ambiente": "prod", "modelo": "modelo-v1.onnx", "temperatura": 37.0, "duracion_dias": 120, "severidad_dolor": 9, "biomarcador_anormal": 1, "estado": "ENFERMEDAD TERMINAL", "probabilidad": 0.822}
```

## Decisiones técnicas

| Decisión | Justificación |
| :--- | :--- |
| AWS en `us-east-2` | Mismo proveedor que la Entrega 3. La cuenta solo permite recursos en esa región; `sa-east-1`, propuesta en la Entrega 3, cuesta entre 30 % y 50 % más |
| ECS sobre una sola EC2 | Opción del tutorial sugerido, con una instancia `t3.small` del plan gratuito. Dos servicios en puertos distintos dan un endpoint por ambiente sin balanceador de carga |
| Modelo dentro de la imagen | Lo exige el enunciado (el build obtiene el modelo del bucket). Cambia la propuesta de la Entrega 3, que lo leía al arrancar: la imagen queda inmutable y reproducible |
| Referencia en `modelo.env` | Desplegar un modelo es cambiar una línea; pruebas y pipeline leen la misma fuente |
| OIDC entre GitHub y AWS | Sin llaves guardadas: credenciales de una hora, solo para este repositorio y sus ramas `dev` y `prod`. Cada rol tiene los permisos mínimos ([guía](docs/infraestructura-aws.md)) |
| Registro: leer, agregar y reescribir | S3 no permite agregar líneas a un objeto. Un candado y un solo proceso por ambiente evitan perder líneas |
| `prod` protegida | Solo recibe *pull requests* desde `dev` con la etapa `test` aprobada |

**Límites conocidos:**

- Cada despliegue deja el ambiente sin servicio unos segundos: con un puerto fijo por ambiente en una sola máquina, la tarea anterior debe detenerse antes de iniciar la nueva.
- Cada predicción descarga el archivo completo de predicciones. Con miles de líneas convendría un archivo por día o una base de datos.
- El registro es seguro con una sola réplica por ambiente; con varias réplicas se necesitarían escrituras condicionales.
- Si la EC2 falla, ambos ambientes se caen hasta recrearla.

La creación de cada recurso de AWS está en [`docs/infraestructura-aws.md`](docs/infraestructura-aws.md).

## Ejecución local

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Modelo y datos de prueba desde S3 (requiere credenciales de AWS)
aws s3 cp s3://team-a-mlops-proyecto-final/modelos/modelo-v1.onnx artefactos/modelo.onnx
aws s3 cp s3://team-a-mlops-proyecto-final/datos-prueba/datos_prueba.csv artefactos/datos_prueba.csv

pytest -v

# Servicio en http://localhost:5050 (sin BUCKET, las predicciones se escriben en disco)
cd app && MODELO_RUTA=../artefactos/modelo.onnx PORT=5050 python app.py
```

Para regenerar los datos y entrenar: `pip install -r modelo/requirements.txt`, luego `python modelo/generar_datos.py` y `python modelo/entrenar.py --version v2`.
