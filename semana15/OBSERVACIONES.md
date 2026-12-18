# Observaciones — Semana 15 — RepoSync

**Asignatura:** Sistemas Distribuidos (FDICI25 / INFO35)  
**Integrante:** Thomas Pinda  
**Dominio:** 04, control de versiones distribuido  
**Fecha de ejecución:** 18-12-2026  
**Entorno:** Windows, PowerShell y Docker Desktop.

## 1. Implementación

Se continuó la arquitectura de la Evaluación 5 y se incorporaron tres mecanismos de transacciones y comunicación distribuida:

- **Commit en dos fases (2PC):** el repositorio y el validador preparan una operación, registran su voto y esperan una decisión común de COMMIT o ABORT. Los votos, decisiones y bloqueos se almacenan en SQLite.
- **Saga:** la solicitud se registra primero en el repositorio y posteriormente en el validador. Si el segundo paso rechaza la operación, el primero se compensa sin eliminar el historial de revisiones.
- **Transactional Outbox:** el registro de una tarea y su despacho pendiente se guardan en la misma transacción local. Un relay publica en RabbitMQ, espera la confirmación y marca el envío. Si se repite el mensaje, el worker evita duplicar la revisión.

Para 2PC y saga se utiliza la validación de una revisión existente. La regla válida es `metadatos`; una regla inexistente permite provocar un rechazo de negocio. El invariante esperado al completar una validación es que ambos participantes tengan una constancia activa con el mismo ID; al abortar o compensar, no debe quedar un efecto activo unilateral.

## 2. Ejecución de las pruebas

Se ejecutó `pruebas.ps1` en Docker Desktop, con un proyecto Compose aislado, dos réplicas API y dos workers. Se registraron las predicciones, los resultados de las operaciones, los estados de los participantes y los logs de las fallas provocadas.

- Inicio: 11:29:41.
- Finalización de las aserciones: 11:33:36 (hora de Chile).
- Resultado: **16 de 16 casos OK**, sin aserciones fallidas.
- Directorio de evidencia: `evidencias/20261218_112941_643110/`.

El registro `pruebas.txt` terminó con el mensaje:

> PRUEBAS TERMINADAS: todas las aserciones OK

Este resultado también consta en `resumen.csv`.

## 3. Resultados por caso

| Caso | Predicción | Resultado observado | Estado |
| --- | --- | --- | --- |
| 01 — Regresión | REST/gRPC conserva las operaciones y el balanceo de la evaluación anterior. | HEAD inicial 0; un PUSH avanzó a 1. Se rechazó la base antigua y la reutilización del ID con otro contenido. Repetir la solicitud no creó otra revisión. Ambas APIs atendieron consultas. | OK |
| 02 — 2PC correcto | Dos votos afirmativos producen COMMIT y efectos coincidentes. | Ambos participantes terminaron CONFIRMADA, con una constancia activa por ID y sin bloqueos. | OK |
| 03 — Voto negativo | Una regla inválida produce ABORT y ningún efecto nuevo. | El validador rechazó la regla y ambos participantes quedaron ABORTADA. Se conservó la validación anterior. | OK |
| 04 — Caída antes de decisión | Si el coordinador cae después de los votos, los participantes permanecen en duda. | Se observaron dos bloqueos sobre proyecto/main. El reinicio del validador no los eliminó. Otra transacción fue rechazada. La recuperación sin decisión previa registró ABORT y liberó ambos bloqueos. | OK |
| 05 — Caída después de decisión | Si existe COMMIT durable, debe recuperarse esa decisión, no abortar. | Ambos participantes confirmaron tras recuperar el coordinador. Repetir COMMIT no duplicó los efectos. | OK |
| 05c — Decisión sin acuse | Si un participante cae después de decidir COMMIT, la decisión debe preservarse. | El repositorio confirmó mientras el validador no estaba disponible. Al recuperar el validador, se reenvió COMMIT y ambos efectos coincidieron. | OK |
| 06 — Silencio en fase 1 | La ausencia de voto provoca ABORT. | El coordinador registró ABORT y notificó al validador cuando volvió a estar disponible. | OK |
| 07 — Saga correcta | Es posible observar T1 sin T2 y después alcanzar consistencia. | Durante la pausa existían cuatro efectos activos en el repositorio y tres en el validador, sin bloqueos. Al finalizar, ambos tenían cuatro. | OK |
| 08 — Saga compensada | Un rechazo explícito del segundo paso compensa el primero. | Antes de compensar hubo cinco efectos activos frente a cuatro. Después quedaron cuatro en cada nodo; la solicitud conservó su estado COMPENSADA. Repetir la compensación no creó otro evento. | OK |
| 09 — Falla de red en saga | Una respuesta perdida no prueba que T2 haya fallado. | T1 permaneció durable con el validador detenido. Al recuperar el servicio y reintentar con el mismo ID, la saga terminó correctamente. | OK |
| 10 — Durabilidad | Reiniciar los participantes no elimina el estado confirmado. | Se conservó HEAD = 1 y los estados de validación, incluida la compensación y las decisiones anteriores. | OK |
| 11 — Outbox y RabbitMQ | Una tarea aceptada mientras el broker está caído debe poder despacharse al volver. | La API registró `outbox1` como PENDIENTE y durable. Al recuperar el broker y relay, la tarea terminó COMPLETADA con HEAD = 2, sin requerir otro POST para procesarla. | OK |
| 11b — Confirmación antes de marca | Una caída del relay después del confirm puede producir una nueva entrega, pero no una revisión duplicada. | Se republicó `relay-falla` y se verificó un único efecto, HEAD = 3. | OK |
| 12 — Caída de API | Nginx puede atender desde la réplica restante. | Al detener api1, las consultas continuaron por api2. | OK |
| 13 — Caída de gRPC | La API entrega un error acotado sin perder los datos confirmados. | Se observó HTTP 504 (Gateway Timeout); el endpoint de salud siguió respondiendo. Tras reiniciar gRPC, se conservó HEAD = 3. | OK |
| 14 — Caída de worker | Otro consumidor recibe el mensaje sin ACK. | Se comprobó una reentrega real al otro worker y una única revisión para el mensaje `reentrega`, HEAD = 4. | OK |

## 4. Estado final y evidencia

El archivo `estado_final.json` muestra cinco validaciones activas en cada participante, sin bloqueos pendientes ni efectos activos unilaterales (`coinciden: true`).

La consulta final de historial registrada en `pruebas.txt` mostró:

| Revisión | Mensaje |
| ---: | --- |
| 4 | reentrega |
| 3 | confirm-perdido |
| 2 | trabajo-durable |
| 1 | semana15 |
| 0 | inicio |

Cada publicación produjo una única revisión. Las validaciones 2PC y saga registran constancias asociadas a revisiones existentes y no modifican por sí mismas el HEAD.

Archivos de evidencia dentro del directorio de la ejecución:

| Archivo | Evidencia |
| --- | --- |
| `resumen.csv` | Resultado de los 16 casos. |
| `pruebas.txt` | Predicciones, comandos, respuestas HTTP y aserciones. |
| `02_feliz.json` a `06_silencio.json` | Votaciones, decisiones, bloqueos y recuperación de 2PC. |
| `07a_intermedio.json` a `09b_recuperada.json` | Estado intermedio, compensación y recuperación de sagas. |
| `10_persistencia.json` | Estado conservado después del reinicio. |
| `bitacora_coordinador.json` | Fases y decisiones registradas por el coordinador. |
| `estado_final.json` | Comparación final de los dos participantes. |
| `docker_logs.txt` y logs del coordinador | Caídas, recuperación, despacho y reentrega de mensajes. |

## 5. Análisis y conclusión

El 2PC permite obtener una decisión común, pero su costo es el bloqueo mientras un participante permanece en duda. La caída del coordinador antes de decidir produce una espera hasta que se recupera su bitácora. Si COMMIT ya fue escrito, esa decisión debe mantenerse aunque un participante todavía no haya recibido la notificación.

La saga permite avanzar sin mantener bloqueados ambos participantes, a cambio de hacer visibles estados intermedios. En RepoSync, compensar no consiste en borrar la revisión: se cambia el estado de la solicitud y se conserva la evidencia del intento. Ante errores de comunicación se recupera el mismo ID antes de decidir qué hacer, evitando compensar basándose únicamente en un timeout.

El outbox permite cerrar la brecha entre registrar una publicación y enviarla a RabbitMQ. El registro durable y el ACK manual, combinados con deduplicación persistente, permiten recuperar las tareas y evitar efectos duplicados en los casos comprobados.

Las 16 pruebas en Docker se completaron correctamente. RepoSync conservó sus funciones anteriores y añadió mecanismos de consistencia, recuperación y coordinación de transacciones entre nodos.

**Limitaciones:** el protocolo 2PC no garantiza la visibilidad simultánea global de ambos efectos; puede existir una ventana mientras se notifica la decisión. La recuperación depende de conservar los volúmenes y de que los servicios vuelvan a estar disponibles. No existe una garantía universal de entrega exactamente una vez ni alta disponibilidad de todos los nodos. Las pruebas corresponden a fallas controladas del laboratorio, no a pérdida de almacenamiento ni a mediciones de SLA.
