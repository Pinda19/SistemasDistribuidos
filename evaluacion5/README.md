# RepoSync — Evaluación 5

Integración de las semanas 7, 11, 13 y 14: cliente HTTP, Nginx, dos réplicas FastAPI, servidor gRPC y RabbitMQ con un worker. Se conserva el dominio de repositorios, ramas, revisiones y conflicto de HEAD. El servicio contiene inicialmente `proyecto/main`, revisión 0.

## Levantar y comprobar

Desde la raíz del repositorio:

```powershell
cd evaluacion5
docker compose config -q
docker compose up -d --build --wait
docker compose ps
docker compose run --rm --no-deps cliente consulta
```

API: <http://localhost:8085/docs>. RabbitMQ: <http://localhost:15675>, usuario `lab`, contraseña `lab`. Los puertos difieren de las semanas anteriores para evitar conflictos. Solo Nginx publica la API; gRPC, las dos APIs y AMQP son internos.

El cliente opcional también corre en un contenedor y solo hace HTTP a Nginx. `--no-deps` evita que una consulta durante una falla vuelva a levantar el nodo que se acaba de detener. No se necesita instalar Python en Windows.

## Recorrido síncrono: REST → gRPC

```powershell
docker compose run --rm --no-deps cliente consulta
docker compose run --rm --no-deps cliente push presentacion-sync-1 0 primer_cambio
docker compose run --rm --no-deps cliente historial
```

En una base nueva la publicación devuelve `head=1`. La API usa `Push` del contrato de semana11, con deadline de **1,5 segundos**. La base debe coincidir con el HEAD vigente; si ya hiciste publicaciones, usa el HEAD que devuelve `consulta` y un ID nuevo.

Repetir exactamente la solicitud devuelve la respuesta persistida y `duplicado=true`:

```powershell
docker compose run --rm --no-deps cliente push presentacion-sync-1 0 primer_cambio
```

El mismo ID con otro contenido devuelve HTTP 409. Otro ID con una base antigua también devuelve 409 por conflicto. Una respuesta perdida no prueba que la escritura no ocurrió: se reintenta con el mismo ID y el mismo contenido.

## Recorrido asíncrono: REST → RabbitMQ → worker → resultado

```powershell
docker compose run --rm --no-deps cliente publicar presentacion-async-1 segundo_cambio
docker compose run --rm --no-deps cliente tarea presentacion-async-1
```

La primera respuesta es HTTP **202** y contiene el ID y `/tareas/{id}`. El estado inicialmente puede ser `PENDIENTE`. El worker simula 8 segundos de preparación, ejecuta la publicación real en el dominio mediante gRPC, y hace ACK después de que el resultado se guarda en disco.

Tras unos segundos:

```powershell
docker compose run --rm --no-deps cliente tarea presentacion-async-1
docker compose logs --tail 12 worker
```

Debe aparecer `COMPLETADA` con un HEAD. Ese resultado se consulta desde cualquiera de las APIs porque ambas llaman al mismo servicio gRPC.

La tarea corresponde a `PUBLICAR_AUTO`, ya estudiada en semana11: agrega una revisión al HEAD actual sin exigir una base suministrada por el cliente. Es una publicación diferida real, no una lectura de sensor. Para comprobar conflictos explícitos se usa el endpoint síncrono `commits`.

## Caída elegida: worker durante una tarea

Decir antes: «Si el worker muere antes del ACK, RabbitMQ vuelve a dejar disponible el mensaje. Al recuperar el worker la tarea se procesa; repetir el ID no crea otra revisión».

```powershell
docker compose run --rm --no-deps cliente publicar caida-worker-1 cambio_con_falla
docker compose logs --tail 4 worker
docker compose kill worker
docker compose run --rm --no-deps cliente tarea caida-worker-1
```

Ejecutar `kill` dentro de los 8 segundos de preparación; el log debe mostrar `procesando id=caida-worker-1`. En RabbitMQ, la cola `reposync.publicaciones` conserva el mensaje. El resultado permanece pendiente si aún no se aplicó.

```powershell
docker compose start worker
```

Esperar aproximadamente 10 segundos:

```powershell
docker compose run --rm --no-deps cliente tarea caida-worker-1
docker compose logs --tail 12 worker
```

Mostrar `reentregado=True`, el resultado y el ACK. Si se alcanzó a completar antes de matarlo, explicarlo a partir del log y repetir con otro ID para mostrar la ventana anterior al ACK.

## Segunda caída: opciones para la elección del docente

### Una API

Predecir: las consultas GET continúan mediante la réplica restante; no se pierde el estado porque vive en gRPC/SQLite.

```powershell
docker compose kill api1
docker compose run --rm --no-deps cliente consulta
docker compose run --rm --no-deps cliente consulta
docker compose start api1
```

La respuesta identifica `api2` durante la caída. Nginx tiene detección pasiva y reintento de conexión; puede haber una demora breve en la primera petición. No se habilita la repetición indiscriminada de POST ya enviados: el cliente conserva el ID para resolver una respuesta incierta.

### Servidor gRPC

Predecir: las operaciones del dominio devuelven HTTP 503, o 504 si se agota el deadline; la API sigue viva. El estado y los resultados ya confirmados sobreviven en el volumen.

```powershell
docker compose run --rm --no-deps cliente consulta
docker compose kill grpc
docker compose run --rm --no-deps cliente consulta
docker compose run --rm --no-deps cliente salud
docker compose start grpc
```

Esperar unos segundos y volver a consultar: se conserva el HEAD. Si un worker no obtiene respuesta gRPC, devuelve su mensaje a la cola sin ACK de éxito.

### RabbitMQ

Predecir: las consultas y publicaciones síncronas por gRPC siguen funcionando. Las nuevas publicaciones asíncronas devuelven HTTP 503 si no logran confirmación; no se informa una aceptación falsa. Los mensajes persistentes confirmados se recuperan al volver el broker con su volumen.

Para mostrar almacenamiento, detener primero el worker, encolar una tarea nueva, matar RabbitMQ y recuperarlo:

```powershell
docker compose stop worker
docker compose run --rm --no-deps cliente publicar broker-1 cambio_durable
docker compose kill rabbitmq
docker compose run --rm --no-deps cliente consulta
docker compose start rabbitmq
```

Esperar a que `docker compose ps rabbitmq` indique `healthy`, después:

```powershell
docker compose start worker
```

Tras aproximadamente 10 segundos, consultar `cliente tarea broker-1`. Para una publicación sin confirmación se reenvían el mismo ID y contenido cuando el broker vuelve. Una tarea registrada como pendiente no demuestra por sí sola que el broker haya confirmado su publicación.

### Nginx o ambos servidores API

Se pierde la puerta pública: el cliente informa indisponibilidad. El dominio y la cola pueden conservar sus datos, pero no hay otra puerta pública. Recuperar con `docker compose start nginx`, o `docker compose start api1 api2` según lo detenido. No se atribuye alta disponibilidad completa a esta topología.

## Contrato y mensajería

| Método HTTP | Recurso | Ruta interna / resultado |
|---|---|---|
| GET | `/salud` | Vida de la API; no verifica todos los componentes. |
| GET | `/repos/{repo}/ramas/{rama}` | gRPC `Clonar`, HTTP 200. |
| GET | `/repos/{repo}/ramas/{rama}/historial` | gRPC `Historial`, HTTP 200. |
| POST | `/repos/{repo}/ramas` | gRPC `Rama`, HTTP 201. |
| POST | `/repos/{repo}/ramas/{rama}/commits` | gRPC `Push`, HTTP 201. |
| POST | `/repos/{repo}/ramas/{rama}/publicaciones` | Registra ID por gRPC; publica en AMQP con confirm; HTTP 202. |
| GET | `/tareas/{id}` | gRPC `ConsultarTarea`, devuelve pendiente/completada/error. |

El esquema `.proto` conserva números y operaciones de semana11 y añade el indicador de duplicado y métodos de tareas. Los stubs se generan al construir la imagen. JSON es el contrato externo; Protobuf es el interno. Las dos APIs no mantienen copias del estado de negocio.

- Cola `reposync.publicaciones`: durable; mensajes con `delivery_mode=2`; publisher confirms y publicación obligatoria (`mandatory`).
- Worker: `auto_ack=False`, `prefetch_count=1`; ACK posterior al resultado durable.
- Entrega al menos una vez: puede repetirse un mensaje. La aplicación guarda tarea, resultado y efecto en una transacción SQLite para impedir otra aplicación del mismo ID.
- Un ID con contenido distinto se rechaza. La deduplicación y las revisiones sobreviven al reinicio del proceso mediante el volumen `reposync_data`.
- Mensajes inválidos o referencias a tareas inexistentes se rechazan sin reencolar hacia `reposync.fallidas`. Los fallos transitorios se reencolan.
- No hay garantía universal de «exactamente una vez», réplica del disco, broker en clúster ni recuperación frente a borrar los volúmenes.
- Registrar una tarea y publicarla en RabbitMQ son dos pasos, sin transacción distribuida. Si falla la confirmación, el HTTP 503 incluye el ID para reintentar con el mismo contenido. No se implementa un outbox automático para registros pendientes que nunca alcanzaron el broker.
- Cada llamada gRPC tiene deadline. La publicación AMQP se acota a 4 segundos; la API no queda esperando indefinidamente un confirm del broker.

## Mejoras y medición propia

El integrante no recibió correcciones del docente sobre la Evaluación 4. Estas son **mejoras propias verificables**, no retroalimentación atribuida al profesor:

1. En Ev4 las revisiones y la deduplicación estaban en RAM. Ahora una transacción SQLite persiste revisión, HEAD y resultado por ID, sobre un volumen. Código: `dominio.py`.
2. Se protege la reutilización del ID: el mismo ID con otra operación o contenido es conflicto, incluso después de reiniciar. En Ev4 la caché solo comprobaba el ID y se perdía con el proceso. Código: `modificar` y `registrar_tarea`.
3. Las piezas antes separadas se conectan: Nginx → dos APIs → gRPC, y REST → cola → worker → consulta del resultado. Los tiempos de espera y errores quedan explícitos.

Se conserva la medición Docker propia de semana14 en `evidencias/flujo_semana14.csv`:

| Escenario | Recibidas | Perdidas | Media ms | p95 ms |
|---|---:|---:|---:|---:|
| Base | 600 | 0 | 1,6 | 2,2 |
| Pausa sin frescura | 600 | 0 | 471,4 | 3824,1 |
| Pausa con frescura de 500 ms | 506 | 94 | 17,0 | 2,1 |

La decisión para publicaciones es **conservar completitud**, usando cola sin TTL: perder un cambio confirmado es peor que procesarlo tarde. La medición mostró 94 descartes al aplicar frescura, frente a 0 sin frescura. Esa prueba era telemetría simulada; no se presenta como un benchmark de esta nueva API. También mostró que el máximo y el jitter máximo no necesariamente bajan con TTL.

## Archivos y entrega

Proyectar `arquitectura.drawio`; `arquitectura.svg` sirve como vista rápida. `GUION.md` organiza los 8 minutos y las preguntas. La entrada de bitácora general acompaña esta entrega.

Desde la raíz del repositorio, después de probar en Docker Desktop:

```powershell
git add evaluacion5 semana14 proyecto/bitacora.md
git diff --cached --stat
git commit -m "Evaluacion 5: integra REST, gRPC y RabbitMQ en RepoSync"
git push
```

La carpeta semana14 conserva su código y evidencia. Su `.gitignore` excluye los CSV de intentos anteriores. Las pruebas de preparación y herramientas usadas para verificar no forman parte del paquete de entrega.

Para detener conservando los datos:

```powershell
docker compose down
```

`down -v` borra los datos: no usar antes de terminar la demostración. El proyecto es de laboratorio, sin autenticación ni TLS; no está preparado para publicarse en Internet como servicio de producción.

## Referencias técnicas

- Enunciado y rúbrica de Evaluación 5, FDICI25, Universidad de Los Lagos.
- <https://grpc.io/docs/guides/deadlines/>
- <https://www.rabbitmq.com/docs/confirms>
- <https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_next_upstream>
- <https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve>
