# Infraestructura en AWS

Recursos que usa el pipeline y cómo crearlos con la AWS CLI. Todos viven en la región `us-east-2`; la cuenta (*project* de la nueva experiencia de AWS) no permite crear recursos regionales en otra región, por eso todo comando y todo cliente de AWS debe indicar `us-east-2`.

| Recurso | Nombre | Para qué |
| :--- | :--- | :--- |
| Bucket S3 | `team-a-mlops-proyecto-final` | Modelos ONNX, datos de prueba y archivos de predicciones |
| Proveedor OIDC | `token.actions.githubusercontent.com` | Que AWS confíe en los tokens que firma GitHub |
| Rol de IAM | `github-actions-mlops` | Credenciales temporales para el pipeline, sin llaves guardadas en GitHub |
| Presupuesto | `presupuesto-mensual-mlops` | Aviso por correo si el gasto real se acerca a 10 USD al mes |

## 1. Bucket S3

```bash
aws s3api create-bucket --bucket team-a-mlops-proyecto-final \
  --region us-east-2 --create-bucket-configuration LocationConstraint=us-east-2
```

Organización por prefijos:

| Prefijo | Contenido | Quién escribe | Quién lee |
| :--- | :--- | :--- | :--- |
| `modelos/` | `modelo-v1.onnx`, `modelo-v2.onnx` | El equipo, al publicar un modelo | Pipeline |
| `datos-prueba/` | `datos_prueba.csv` | El equipo | Pipeline |
| `predicciones/` | `predicciones_dev.txt`, `predicciones_prod.txt` | Contenedor de cada ambiente | El equipo, para monitoreo |

Configuración, con los valores por defecto de S3:

- **Acceso público bloqueado:** el bucket nunca se expone a internet; el acceso es solo por roles de IAM.
- **Cifrado SSE-S3:** cada objeto se cifra al guardarse, sin costo.
- **Sin versionado:** el archivo de predicciones se reescribe en cada llamada y el versionado guardaría una copia por predicción. Los modelos no se sobrescriben: cada versión tiene su propio nombre.

## 2. Acceso de GitHub Actions por OIDC

En cada ejecución, GitHub Actions presenta un token firmado por GitHub y AWS le entrega credenciales que duran como máximo una hora. No hay llaves de AWS guardadas en el repositorio ni en sus *secrets*.

```bash
aws iam create-open-id-connect-provider \
  --url https://token.actions.githubusercontent.com \
  --client-id-list sts.amazonaws.com

aws iam create-role --role-name github-actions-mlops --max-session-duration 3600 \
  --assume-role-policy-document file://infra/iam/confianza-github.json

aws iam put-role-policy --role-name github-actions-mlops \
  --policy-name lectura-s3-modelos-datos \
  --policy-document file://infra/iam/permisos-github.json
```

- [`confianza-github.json`](../infra/iam/confianza-github.json): solo este repositorio puede asumir el rol, y solo desde un push a `dev` o `prod` o desde un *pull request*. Un *fork* u otra rama no puede. GitHub identifica al repositorio con los ID numéricos del dueño y del repositorio (`repo:rockcor0@13651996/team-a-mlops-proyecto-final@1478490649:...`), así que un repositorio nuevo con el mismo nombre tampoco obtendría acceso.
- [`permisos-github.json`](../infra/iam/permisos-github.json): el pipeline solo puede leer `modelos/` y `datos-prueba/`. No puede escribir ni borrar, ni tocar `predicciones/`.

## 3. Presupuesto

Las alertas miden el gasto real antes de aplicar los créditos de la cuenta (`IncludeCredit=false`); si se descontaran, el gasto neto sería 0 y la alerta nunca sonaría.

```bash
aws budgets create-budget --account-id <id-cuenta> \
  --budget '{"BudgetName":"presupuesto-mensual-mlops","BudgetLimit":{"Amount":"10","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST","CostTypes":{"IncludeCredit":false,"IncludeRefund":false}}' \
  --notifications-with-subscribers '[
    {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":50,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"<correo>"}]},
    {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"<correo>"}]}]'
```

## Verificación

El simulador de IAM necesita saber la región: sin ella, la política de la organización del *project* niega todo.

```bash
aws iam simulate-principal-policy \
  --policy-source-arn arn:aws:iam::<id-cuenta>:role/github-actions-mlops \
  --action-names s3:GetObject s3:PutObject \
  --resource-arns arn:aws:s3:::team-a-mlops-proyecto-final/modelos/modelo-v1.onnx \
  --context-entries ContextKeyName=aws:RequestedRegion,ContextKeyValues=us-east-2,ContextKeyType=string
```

Resultado esperado: `s3:GetObject` → `allowed`; `s3:PutObject` → `implicitDeny`.
