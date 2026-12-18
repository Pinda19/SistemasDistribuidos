# Bitácora del proyecto integrador — Semana 15

**Integrante:** Thomas Pinda  
**Dominio:** 04, control de versiones distribuido — RepoSync  
**Tema:** Transacciones distribuidas  
**Fecha de validación:** 18-12-2026.

## Desarrollo y decisiones

La semana 15 continúa la arquitectura implementada en la Evaluación 5, conservando REST, FastAPI, Nginx, gRPC, SQLite y RabbitMQ. Se identificaron dos problemas que requieren coordinación: registrar una validación en dos nodos y garantizar el despacho de una tarea después de almacenarla en el servicio de dominio.

Para aplicar commit en dos fases y sagas se añadió una operación de validación de revisiones existentes. El repositorio y el validador conservan registros independientes, mientras que un coordinador dirige las operaciones y registra sus decisiones en disco.

Se eligió 2PC para las validaciones que requieren una decisión común. Cada participante registra su voto y conserva un bloqueo sobre el recurso mientras está en duda. La decisión de COMMIT o ABORT se persiste antes de enviarla, para que pueda recuperarse tras una caída.

También se implementó una saga para estudiar la consistencia eventual. La operación se divide en pasos locales y, si el segundo paso rechaza la validación, se compensa el primero. La compensación conserva la historia y no sobrescribe el HEAD. Al perder una respuesta se reintenta con el mismo ID, en lugar de asumir que el paso no ocurrió.

Finalmente, se incorporó Transactional Outbox a las publicaciones asíncronas. La tarea y el registro del despacho pendiente se almacenan juntos en SQLite. El relay publica en RabbitMQ con confirmación y marca el envío solamente después de recibirla. La deduplicación persistente evita que la repetición de una entrega cree otra revisión.

## Pruebas realizadas

El 18-12-2026 se ejecutó la suite de pruebas integral en Docker Desktop mediante `pruebas.ps1`, utilizando dos APIs y dos workers.

Se comprobaron los 16 casos definidos: operaciones anteriores del repositorio, transacciones 2PC correctas y abortadas, caídas del coordinador antes y después de decidir, recuperación de participantes, sagas correctas y compensadas, persistencia, outbox y caídas de RabbitMQ, relay, API, gRPC y worker.

**Resultado: 16 de 16 pruebas aprobadas.** El estado final mostró cinco validaciones activas coincidentes en ambos participantes, sin bloqueos pendientes. El historial de la rama principal conservó cuatro publicaciones distintas más la revisión inicial, con HEAD = 4.

Las evidencias correspondientes se encuentran en `evidencias/20261218_112941_643110/`, especialmente en `resumen.csv`, `pruebas.txt`, `bitacora_coordinador.json` y `estado_final.json`.

## Aprendizaje y próximos pasos

El principal aprendizaje fue que una operación distribuida no se vuelve atómica por utilizar gRPC o RabbitMQ. Es necesario definir las decisiones, su persistencia y el comportamiento cuando una respuesta se pierde.

2PC sacrifica disponibilidad mientras existen operaciones en duda; las sagas permiten continuar y alcanzar consistencia mediante compensaciones; el outbox permite recuperar un despacho sin exigir transacciones distribuidas entre SQLite y RabbitMQ.

La semana 15 queda validada para los escenarios de laboratorio ejecutados. El siguiente hito es integrar los mecanismos de coordinación de la semana 16 en el proyecto final, manteniendo la trazabilidad de decisiones y los resultados de las pruebas anteriores.
