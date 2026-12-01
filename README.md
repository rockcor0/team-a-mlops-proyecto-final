# Despliegue automático de un modelo ONNX de diagnóstico clínico

Proyecto final de Electiva III — MLOps Engineering, Maestría en IA Aplicada (ICESI).

**Equipo A:** Ricardo Delgado, David Valencia y Alonso Arbeláez.

**Antecedente:** este proyecto implementa el pipeline propuesto en la Entrega 3 del repositorio [team-a-mlops-U2](https://github.com/rockcor0/team-a-mlops-U2).

## Ramas

| Rama | Propósito |
| :--- | :--- |
| `dev` | Desarrollo. Cada push despliega en el ambiente de desarrollo. |
| `prod` | Producción. Solo recibe cambios por *pull request* desde `dev`; cada mezcla despliega en producción. |
| `feature/*` | Trabajo en curso. Se mezcla a `dev` al terminar. |

Flujo: `feature/*` → `dev` → *pull request* → `prod`.
