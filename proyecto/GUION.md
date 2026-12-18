# Evaluación 6 — Guion propuesto (8 minutos)

Realizar un ensayo con cronómetro y verificar previamente el clon limpio mediante README.

| Tiempo | Mostrar | Evidencia/criterio |
|---|---|---|
| 0:00–1:30 | Arquitectura y `docker compose ps`, listado `cliente_pyro nombres` | Roles distintos, red, nombres |
| 1:30–3:30 | `cliente_pyro ciclo`, publicar dos tareas desde REST y consultar | Repositorio→Validador, referencias, cola con dos consumidores |
| 3:30–5:00 | `cliente_pyro cerca`, estado y logs del coordinador | Exclusión por rama, arriendo, cerca |
| 5:00–7:00 | Predecir la caída de coordinación, matar, consultar, intentar push, recuperar y reintentar | Falla provocada, lectura disponible, HEAD intacto, token durable |
| 7:00–8:00 | Falla elegida por docente y responder qué se conserva | Predicción y recuperación |

## Tabla de fallas

| Nodo | Predicción | Recuperación |
|---|---|---|
| coordinacion | push temporalmente indisponible; lectura sigue; no se conceden nuevos tokens | iniciar, esperar arriendo, reintentar mismo ID |
| worker | entrega sin ACK vuelve a la cola; sin duplicación del resultado | otro consumidor procesa; reiniciar worker |
| nombres | nuevas resoluciones fallan; no hay nuevas escrituras que requieran descubrimiento | iniciar; objetos se registran otra vez |
| validador | validación no disponible; push no cambia HEAD | iniciar y reintentar |
| grpc | dominio no disponible, no se confirma tarea; datos sobreviven | iniciar, reintentar por ID |
| rabbitmq | outbox retiene pendientes; lectura y push directo no dependen del broker | iniciar, relay confirma envíos |
| api1 | Nginx puede atender por api2; POST en tránsito puede fallar | iniciar; reintentar con mismo ID |
| nginx | acceso REST indisponible, otros nodos siguen funcionando | iniciar |

Las predicciones son condiciones a comprobar durante la demo; no son mediciones realizadas. El ensayo y la evaluación no se dan por realizados.
