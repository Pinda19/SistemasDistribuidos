# Presentación RepoSync — 8 minutos

Usar los comandos de README. Arrancar los contenedores antes de comenzar y consultar el HEAD real. Para cada nueva demostración usar IDs nuevos; para demostrar un duplicado conservar el mismo ID y contenido.

## 0:00–1:00 — Arquitectura

Proyectar `arquitectura.drawio`.

«RepoSync administra revisiones de un repositorio. El cliente solo conoce HTTP y la dirección de Nginx. Nginx reparte entre dos APIs sin estado. Para consultar una rama o publicar sobre una base, las APIs llaman al servidor gRPC con un plazo máximo. Una publicación diferida se encola en RabbitMQ, el worker la ejecuta y después consultamos su resultado. Solo el servidor gRPC modifica SQLite».

«REST facilita el acceso del cliente. gRPC conserva un contrato tipado para el dominio y respuestas inmediatas. La cola permite que una publicación diferida espere mientras su worker está desconectado».

## 1:00–3:00 — Recorrido de punta a punta

Consultar HEAD, publicar un commit sobre ese HEAD y consultar historial. Señalar el ID y el resultado. Repetir la misma escritura: `duplicado=true` y el HEAD no avanza otra vez.

Publicar una tarea asíncrona con otro ID. Mostrar HTTP 202 y consultar `PENDIENTE`. Esperar unos segundos, consultar `COMPLETADA` y señalar el nuevo HEAD.

«202 significa que la API confirmó el envío de una tarea; no significa que el cambio ya terminó. El resultado final está en `/tareas/{id}`. El ACK del worker ocurre después de almacenar el resultado, no cuando recibe el mensaje».

## 3:00–5:00 — Caída elegida: worker

**Antes de matar:** «Esperamos que el mensaje sin ACK vuelva a estar disponible. El estado de la tarea permanece pendiente si aún no se aplicó. Al recuperar el worker, se ejecuta. Si ya se había aplicado antes de perder el ACK, el ID persistido evita crear otra revisión».

Enviar `caida-worker-1`, mostrar `procesando` en los logs y ejecutar `docker compose kill worker`. Mostrar pendiente y mensaje disponible en la consola del broker. Recuperar con `docker compose start worker`, esperar y consultar el resultado. Señalar `reentregado=True` y el ACK.

**Después:** explicar lo observado, sin afirmar que se aplicó antes de caer si el log no lo demuestra.

## 5:00–7:00 — Caída que elige el docente

Antes de ejecutar el comando, explicar el efecto previsto:

| Nodo | Predicción |
|---|---|
| api1 o api2 | GET continúa por la otra API. El estado no vive en ellas. |
| worker | Nuevas tareas se acumulan y su resultado espera. |
| grpc | Operaciones del dominio responden 503/504; `/salud` sigue respondiendo; los datos sobreviven al reinicio. |
| rabbitmq | Síncronas siguen; nuevas asíncronas fallan con 503 si no hay confirmación; mensajes confirmados se conservan en su volumen. |
| nginx | Se pierde la entrada pública; conservar datos no equivale a conservar disponibilidad. |
| ambas APIs | La entrada devuelve error hasta recuperar al menos una réplica. |

Recuperar el nodo y comprobar una consulta o un resultado que existía antes de la caída.

## 7:00–8:00 — Mejoras y evidencia

«No recibimos correcciones particulares de la Evaluación 4. Incorporamos dos mejoras propias sobre sus limitaciones documentadas: persistencia transaccional de revisiones y resultados, y rechazo de IDs reutilizados con contenido distinto. Antes esos datos vivían en memoria».

Mostrar la tabla de semana14: «Con pausa y sin frescura recibimos 600 de 600; con frescura perdimos 94. Para publicaciones elegimos conservar los mensajes, aunque se atrasen. Estos números corresponden a nuestro laboratorio de flujo, no a una medición de rendimiento de esta nueva API».

## Preguntas posibles

**¿Por qué dos APIs no eliminan todos los puntos únicos de falla?**

Porque comparten un Nginx, un servidor gRPC, un broker y el almacenamiento del mismo equipo. La réplica de API tolera la caída de una API; no replica los demás nodos ni el host.

**¿Qué diferencia hay entre publisher confirm y ACK?**

El confirm lo envía RabbitMQ al publicador cuando acepta el mensaje según su configuración. El ACK lo envía el consumidor tras procesarlo. Son confirmaciones de etapas distintas.

**¿Por qué puede repetirse una entrega?**

El worker puede terminar y caer antes de enviar el ACK. RabbitMQ no sabe si completó el efecto y vuelve a entregar. El ID y el resultado persistido permiten responder sin crear otra revisión.

**¿Entonces hay exactamente una vez?**

La entrega es al menos una vez, con posibles duplicados. El efecto de una solicitud válida se protege por ID dentro de la transacción de esta aplicación y de su almacenamiento conservado. No es una garantía universal de exactamente una vez.

**¿Qué se guarda en disco?**

Revisiones, padres, HEAD de las ramas, resultados de solicitudes y tareas en SQLite. Los mensajes pendientes viven en RabbitMQ. Cada servicio tiene su volumen; las APIs no comparten archivos de base de datos.

**¿Qué pasa si el cliente recibe timeout después de publicar?**

El cambio pudo aplicarse. Debe consultar o repetir con el mismo ID y contenido. Usar otro ID puede representar otra operación.

**¿Qué pasa si el mismo ID llega con un mensaje diferente?**

HTTP 409. Para escrituras se compara una huella de operación y parámetros; para tareas se compara su contenido registrado. Un ID no debe representar dos solicitudes diferentes.

**¿Qué pasa entre registrar la tarea y enviarla a RabbitMQ?**

No hay transacción distribuida. Si no se obtiene confirmación, se devuelve 503 con el ID. Se reenvía el mismo contenido con ese ID; la tarea puede estar pendiente o haber sido procesada. Un outbox permitiría recuperar automáticamente registros que nunca alcanzaron el broker y es una mejora pendiente.

**¿Por qué el sensor de semana14 no es la operación asíncrona de esta evaluación?**

El sensor solo medía transporte con datos simulados. Aquí la API solicita una publicación real; el worker crea una revisión y el resultado se consulta después.

**¿Por qué no usar TTL para publicaciones?**

Porque caducar la tarea puede perder un cambio esperado. TTL puede ser útil para indicadores antiguos, pero aquí se prioriza conservar la publicación.

**¿Qué significa un deadline?**

Es el tiempo máximo que el llamador espera esa RPC. No deshace por sí solo una escritura ya aplicada. La API usa 1,5 segundos y traduce el vencimiento a HTTP 504.

**¿Por qué gRPC si Pyro5 tuvo mejor tiempo en la evaluación anterior?**

La medición anterior era una consulta pequeña. Se eligió gRPC por el contrato explícito y tipado, sus errores y los deadlines. Menor tamaño serializado tampoco garantiza menor latencia.

**¿Qué falta para producción?**

Autenticación, TLS, réplicas o respaldo del almacenamiento, broker en clúster, recuperación automática del despacho y observabilidad. Esta demostración comprueba fallas de nodos del laboratorio; no la pérdida completa del equipo o de sus volúmenes.
