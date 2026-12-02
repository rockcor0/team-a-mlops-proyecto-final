# Infraestructura en AWS

Recursos que usa el pipeline y cómo crearlos con la AWS CLI. Todos viven en la región `us-east-2`; la cuenta (*project* de la nueva experiencia de AWS) no permite crear recursos regionales en otra región, por eso todo comando y todo cliente de AWS debe indicar `us-east-2`.

| Recurso | Nombre | Para qué |
| :--- | :--- | :--- |
| Bucket S3 | `team-a-mlops-proyecto-final` | Modelos ONNX, datos de prueba y archivos de predicciones |
| Proveedor OIDC | `token.actions.githubusercontent.com` | Que AWS confíe en los tokens que firma GitHub |
| Rol de IAM | `github-actions-mlops` | Credenciales temporales para el pipeline, sin llaves guardadas en GitHub |
| Repositorio ECR | `servicio-clinico` | Imágenes del servicio, etiquetadas por ambiente y commit |
| Clúster ECS | `cluster-mlops` | Una EC2 `t3.small` con IP fija `3.150.55.99` que corre los dos ambientes |
| Servicios ECS | `servicio-dev`, `servicio-prod` | Un contenedor por ambiente: dev en el puerto 8080, prod en el 80 |
| Roles de IAM | `ecs-instancia-mlops`, `ecs-ejecucion-mlops`, `ecs-tarea-mlops` | Permisos de la instancia, de ECS y de la aplicación |
| Presupuesto | `presupuesto-mensual-mlops` | Aviso por correo si el gasto real se acerca a 25 USD al mes |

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
- [`permisos-github-despliegue.json`](../infra/iam/permisos-github-despliegue.json): subir imágenes solo al repositorio `servicio-clinico`, registrar definiciones de tarea, actualizar solo `servicio-dev` y `servicio-prod`, y asignar los dos roles de ECS solo a tareas de ECS. No puede borrar servicios ni crear recursos. Un único rol despliega ambos ambientes: el workflow elige el servicio según la rama, y a `prod` solo se llega por *pull request* con la etapa `test` aprobada.

```bash
aws iam put-role-policy --role-name github-actions-mlops \
  --policy-name despliegue-ecs \
  --policy-document file://infra/iam/permisos-github-despliegue.json
```

## 3. Despliegue en ECS sobre una EC2

```
Internet → 3.150.55.99:80   → contenedor prod (puerto 5000)
         → 3.150.55.99:8080 → contenedor dev  (puerto 5000)
```

### Roles

| Rol | Lo usa | Permisos |
| :--- | :--- | :--- |
| `ecs-instancia-mlops` | La EC2 | `AmazonEC2ContainerServiceforEC2Role` (agente de ECS) y `AmazonSSMManagedInstanceCore` (acceso por Session Manager, sin SSH) |
| `ecs-ejecucion-mlops` | ECS al iniciar una tarea | `AmazonECSTaskExecutionRolePolicy`: descargar la imagen de ECR y escribir logs |
| `ecs-tarea-mlops` | La aplicación | [`permisos-tarea.json`](../infra/iam/permisos-tarea.json): leer y escribir solo en `predicciones/` |

La aplicación también tiene `s3:ListBucket`: sin él, S3 responde 403 en lugar de 404 cuando el archivo de predicciones aún no existe y el primer registro de cada ambiente fallaría. Los dos roles de ECS solo pueden asumirse desde ECS en esta cuenta y región ([`confianza-ecs-tareas.json`](../infra/iam/confianza-ecs-tareas.json)). Ambos ambientes comparten el rol de tarea: es la misma aplicación, y separarlos solo evitaría que dev escriba el archivo de prod.

```bash
aws iam create-role --role-name ecs-instancia-mlops \
  --assume-role-policy-document file://infra/iam/confianza-ec2.json
aws iam attach-role-policy --role-name ecs-instancia-mlops \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonEC2ContainerServiceforEC2Role
aws iam attach-role-policy --role-name ecs-instancia-mlops \
  --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam create-instance-profile --instance-profile-name ecs-instancia-mlops
aws iam add-role-to-instance-profile --instance-profile-name ecs-instancia-mlops \
  --role-name ecs-instancia-mlops

aws iam create-role --role-name ecs-ejecucion-mlops \
  --assume-role-policy-document file://infra/iam/confianza-ecs-tareas.json
aws iam attach-role-policy --role-name ecs-ejecucion-mlops \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy

aws iam create-role --role-name ecs-tarea-mlops \
  --assume-role-policy-document file://infra/iam/confianza-ecs-tareas.json
aws iam put-role-policy --role-name ecs-tarea-mlops --policy-name escritura-predicciones \
  --policy-document file://infra/iam/permisos-tarea.json
```

### Imágenes, logs y red

- **ECR:** etiquetas inmutables (una etiqueta siempre apunta a la misma imagen), escaneo de vulnerabilidades al subir y [política de ciclo de vida](../infra/ecs/ciclo-vida-ecr.json) que conserva las 10 imágenes más recientes.
- **Logs:** grupo `/ecs/servicio-clinico` con retención de 7 días.
- **Grupo de seguridad `servicio-clinico-web`:** solo entran los puertos 80 y 8080. No hay SSH; la instancia se administra con Session Manager.

```bash
aws ecr create-repository --repository-name servicio-clinico \
  --image-tag-mutability IMMUTABLE --image-scanning-configuration scanOnPush=true
aws ecr put-lifecycle-policy --repository-name servicio-clinico \
  --lifecycle-policy-text file://infra/ecs/ciclo-vida-ecr.json

aws logs create-log-group --log-group-name /ecs/servicio-clinico
aws logs put-retention-policy --log-group-name /ecs/servicio-clinico --retention-in-days 7

aws ec2 create-security-group --group-name servicio-clinico-web \
  --description "Servicio clinico: prod en 80 y dev en 8080; sin SSH" --vpc-id <vpc-por-defecto>
aws ec2 authorize-security-group-ingress --group-id <id-grupo> --ip-permissions \
  'IpProtocol=tcp,FromPort=80,ToPort=80,IpRanges=[{CidrIp=0.0.0.0/0}]' \
  'IpProtocol=tcp,FromPort=8080,ToPort=8080,IpRanges=[{CidrIp=0.0.0.0/0}]'
```

### Clúster e instancia

Una sola EC2 lanzada directamente, sin grupo de Auto Scaling: con una máquina no se justifica. Usa la AMI optimizada para ECS, IMDSv2 obligatorio con salto 1 (los contenedores no pueden leer las credenciales de la instancia, solo las de su rol de tarea) y disco cifrado. El [*user data*](../infra/ec2/user-data.sh) la registra en el clúster. La Elastic IP mantiene los endpoints aunque la instancia se reinicie.

```bash
aws ecs create-cluster --cluster-name cluster-mlops

aws ec2 run-instances --instance-type t3.small \
  --image-id $(aws ssm get-parameter --name /aws/service/ecs/optimized-ami/amazon-linux-2023/recommended/image_id --query Parameter.Value --output text) \
  --subnet-id <subred-publica> --security-group-ids <id-grupo> \
  --iam-instance-profile Name=ecs-instancia-mlops \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled,HttpPutResponseHopLimit=1 \
  --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=30,VolumeType=gp3,Encrypted=true}' \
  --user-data file://infra/ec2/user-data.sh \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=ecs-mlops}]'

aws ec2 allocate-address --domain vpc
aws ec2 associate-address --instance-id <id-instancia> --allocation-id <id-asignacion>
```

### Tareas y servicios

Las definiciones de tarea ([dev](../infra/ecs/tarea-dev.json), [prod](../infra/ecs/tarea-prod.json)) difieren solo en el puerto del host y en `AMBIENTE`. El pipeline reemplaza la imagen en cada despliegue. Cada contenedor reserva 256 MB y puede usar hasta 512 MB; ECS lo reinicia si `/health` deja de responder.

Con un puerto fijo por ambiente en una sola máquina, la tarea nueva no puede arrancar mientras la anterior ocupe el puerto. Por eso los servicios usan `minimumHealthyPercent=0`: ECS detiene la tarea anterior y luego inicia la nueva, con unos segundos sin servicio en cada despliegue. Si la nueva versión no logra arrancar, el disyuntor de despliegue vuelve automáticamente a la anterior.

```bash
for amb in dev prod; do
  aws ecs register-task-definition --cli-input-json file://infra/ecs/tarea-$amb.json
  aws ecs create-service --cluster cluster-mlops --service-name servicio-$amb \
    --task-definition servicio-clinico-$amb --desired-count 0 --launch-type EC2 \
    --deployment-configuration 'minimumHealthyPercent=0,maximumPercent=100,deploymentCircuitBreaker={enable=true,rollback=true}'
done
```

Los servicios se crean con 0 tareas porque aún no hay imagen en ECR; el primer despliegue del pipeline los lleva a 1.

## 4. Presupuesto

Las alertas miden el gasto real antes de aplicar los créditos de la cuenta (`IncludeCredit=false`); si se descontaran, el gasto neto sería 0 y la alerta nunca sonaría. El costo esperado está entre 21 y 22 USD al mes (EC2, IPv4 pública y disco), así que el aviso del 50 % llega a mitad de mes y el del 100 % solo si algo consume más de lo previsto.

```bash
aws budgets create-budget --account-id <id-cuenta> \
  --budget '{"BudgetName":"presupuesto-mensual-mlops","BudgetLimit":{"Amount":"25","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST","CostTypes":{"IncludeCredit":false,"IncludeRefund":false}}' \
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
