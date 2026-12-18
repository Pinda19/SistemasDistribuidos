# RepoSync — Semana 15: transacciones distribuidas

**Asignatura:** Sistemas Distribuidos FDICI25 / INFO35, Universidad de Los Lagos.
**Dominio:** 04, control de versiones distribuido. **Proyecto:** RepoSync — Thomas Pinda.

Esta entrega continúa **evaluacion5** (REST + Nginx + gRPC + RabbitMQ + SQLite).
La semana 15 aborda commit en dos fases (2PC), sagas y la escritura doble
entre el servicio de dominio y el broker. Los ejemplos del material docente
se adaptan a la validación de revisiones de RepoSync; la demo original se
conserva en `demo/`.

**Estado de verificación (18-12-2026):** 16 de 16 casos de prueba aprobados
en Docker Desktop. Los registros de la ejecución se encuentran en
`evidencias/20261218_112941_643110/`.

## 1. Problema elegido en RepoSync

Una revisión de una rama puede requerir validación. Se simula una operación
que registra **una solicitud de validación de una revisión existente** en el
repositorio y una **constancia de validación** en un servicio independiente.
El repositorio comprueba que la revisión pertenece al historial de la rama
y que su mensaje no está vacío. El validador verifica identificadores y
reconoce la regla `metadatos`; una regla inexistente es un rechazo de negocio.
No se inspeccionan archivos reales. Se pueden emitir validaciones distintas
sobre una misma revisión, cada una con un ID lógico distinto.

El invariante de una operación finalizada es: si se acepta, existe exactamente
una solicitud ACTIVA y una constancia ACTIVA con el mismo ID; si se aborta
o compensa, no debe quedar un efecto activo unilateral. Una saga puede
violar temporalmente el invariante. La compensación cambia la solicitud
a COMPENSADA y registra el evento inverso; **no elimina revisiones ni sobrescribe
HEAD**. La validación se refiere a una revisión inmutable, no a un HEAD que
necesariamente siga vigente. El recurso bloqueado por 2PC es el registro de
validaciones de la rama, no todo RepoSync.

La escritura doble original es otra operación: la API registraba la tarea
de publicación, después la enviaba a RabbitMQ. Una caída entre ambos pasos
podía dejar la tarea pendiente sin mensaje. Ahora se usa **transactional outbox**:
tarea y registro de envío se guardan en una única transacción SQLite; un
relay independiente publica y espera el publisher confirm; después marca el
envío. Si cae antes de marcar, repite el mismo ID. El worker existente conserva
ACK manual y deduplicación de efectos. No se presenta el outbox como 2PC:
es una estrategia de entrega eventual, sin XA en RabbitMQ.

## 2. Arquitectura

| Servicio Compose | Rol, comunicación y estado |
| --- | --- |
| nginx | Entrada HTTP 8086 (configurable); balancea dos APIs. |
| api1 / api2 | REST FastAPI sin estado; gRPC al dominio. |
| grpc | Operaciones de repositorio, ramas, publicaciones, tareas y outbox; también participante HTTP interno 8090 que usa la misma base SQLite del proceso. |
| validador | Participante HTTP interno 8090 con SQLite propia; constancias, votos, bloqueos y compensaciones. |
| coordinador | CLI ejecutada en un contenedor temporal; dirige 2PC/saga por HTTP, almacena decisión y fases en su volumen SQLite. |
| rabbitmq | Cola durable de publicaciones; panel local 15685. |
| relay | Publica tareas pendientes del outbox con confirmación AMQP. |
| worker | Consumo de publicaciones; escalable a dos o más; gRPC al dominio, ACK tras persistir efecto. |
| cliente / ver | Herramientas CLI; observan HTTP público/estados internos respectivamente. |

Todos los servicios usan `sd_net` (red puente con nombre prefijado por Compose).
Volúmenes independientes: `reposync_data`, `validador_data`,
`coordinador_data`, `rabbit_data`. Las APIs no guardan copias del dominio.
Las llamadas de coordinación usan HTTP interno para seguir la demo del curso;
se mantiene gRPC para el contrato existente. No se exponen los participantes
al host. No se altera la rama histórica de Pyro5 (semanas 12–14) ni se declara
cumplida la Evaluación 6.

## 3. Inicio en tres comandos

En Windows, Docker Desktop iniciado y Compose v2 reciente:

```powershell
cd semana15
docker compose up -d --build --wait --scale worker=2
docker compose run --rm --no-deps cliente consulta
```

Swagger: http://localhost:8086/docs. RabbitMQ: http://localhost:15685
(usuario/clave de laboratorio `lab`). Para pruebas manuales usar IDs nuevos.
Si ya existe historia, consultar HEAD antes de elegir la revisión o base.
Inicialmente `proyecto/main` tiene revisión 0. Crear una revisión de ejemplo:

```powershell
docker compose run --rm --no-deps cliente push ejemplo-1 0 primer_cambio
docker compose run --rm --no-deps cliente historial
```

Los ejemplos siguientes suponen que existe revisión 1 en main. En otro estado
usar una revisión del historial real.

## 4. Prueba automática integral (recomendada)

No requiere instalar Python ni librerías en el host Windows:



Crea un proyecto Compose exclusivo con nombre aleatorio y puertos libres.
Levanta imágenes, escribe la predicción antes de cada falla, ejecuta las
situaciones y aserciones, y registra la evidencia en
`evidencias/AAAAmmdd_HHmmss_id/`. Si una aserción falla, termina con código 1,
registra el error y no presenta los casos siguientes como aprobados.
Retorna 0 si todas las pruebas y limpieza completan. Puede tardar varios
minutos (construcción inicial, tiempos de trabajo de los workers, pausas).

- `pruebas.txt`: comandos, predicciones, resultados y aserciones.
- `resumen.csv`: un resultado por caso ejecutado.
- JSON: capturas de estados intermedios y finales, bloqueos, compensaciones.
- `bitacora_coordinador.json`: fases y decisiones del coordinador.
- `docker_logs.txt` y logs de procesos de falla.
- `-Conservar`: mantiene los servicios y sus datos del proyecto de prueba
  para inspección posterior; por defecto elimina **solo sus propios** contenedores
  y volúmenes. El log informa el nombre del proyecto.

La prueba crea, mata y reinicia contenedores de esa ejecución. No usar contra
una infraestructura de producción. Si se interrumpe a la fuerza y quedan
contenedores, recuperar el nombre en el log y ejecutar desde esta carpeta:
`docker compose -p NOMBRE --profile herramientas down -v`. No ejecutar
`down -v` en el proyecto manual si se quieren conservar sus datos.

La ejecución del 18-12-2026 terminó con todas las aserciones correctas.
Para revisar el resultado de esa corrida, consultar
`evidencias/20261218_112941_643110/resumen.csv` y `pruebas.txt` en el mismo
directorio. Las capturas JSON permiten comprobar los estados intermedios
y el estado final.

## 5. Demostración manual del material

### A: commit en dos fases

En otra terminal el observador consulta ambos nodos; también puede usarse
`ver --una` para una sola captura.

```powershell
docker compose run --rm --no-deps ver
```

1. Caso feliz:

```powershell
docker compose run --rm --no-deps coordinador 2pc --id tx-ok --revision 1
```

Ambos votan SI, persisten PREPARADA, coordinador escribe COMMIT y solo entonces
lo envía. Al terminar: ambas CONFIRMADA, efectos activos coinciden.

2. Voto NO por regla inválida:

```powershell
docker compose run --rm --no-deps coordinador 2pc --id tx-no --revision 1 --regla inexistente
```

Repositorio SI, validador NO; decisión ABORT, sin efectos nuevos.

3. Matar coordinador durante preparación en una terminal:

```powershell
docker compose run --rm --no-deps --name rs15-coord coordinador 2pc --id tx-duda --revision 1 --pausa 120
```

Esperar la marca TODOS_PREPARADOS. En otra terminal:

```powershell
docker kill rs15-coord
docker compose run --rm --no-deps ver --una
docker compose run --rm --no-deps coordinador 2pc --id tx-competencia --revision 1
docker compose run --rm --no-deps coordinador recuperar --id tx-duda
docker compose run --rm --no-deps ver --una
```

Ambos quedan PREPARADA y bloquean otra validación de la misma rama. No
deciden por sí solos. Recuperar sin COMMIT durable registra ABORT y libera.
La prueba de Docker también comprobó que los bloqueos se conservan al reiniciar un participante mientras está en duda.

4. La decisión COMMIT ya está en disco:

```powershell
docker compose run --rm --no-deps --name rs15-decision coordinador 2pc --id tx-decision --revision 1 --pausa-decision 120
```

Esperar DECISION_DURABLE, y en otra terminal:

```powershell
docker kill rs15-decision
docker compose run --rm --no-deps coordinador recuperar --id tx-decision
docker compose run --rm --no-deps coordinador reenviar --id tx-decision --nodo validador --accion commit
```

Recupera COMMIT (no ABORT); el reenvío es idempotente.

### B: saga dirigida

```powershell
docker compose run --rm --no-deps coordinador saga --id saga-ok --revision 1 --pausa 10
docker compose run --rm --no-deps coordinador saga --id saga-no --revision 1 --regla inexistente --pausa 10
docker compose run --rm --no-deps coordinador reenviar --id saga-no --nodo repositorio --accion compensar
```

En la pausa, `ver` muestra el ID solo en repositorio y sin bloqueos. T2
correcto hace coincidir los efectos; T2 con rechazo provoca compensación
durable. Reenviar C1 no registra otra compensación. Ante fallo de red en T2,
no se sabe si se aplicó: se mantiene la fase en bitácora y se reintenta con
`coordinador recuperar`, no se compensa por mero timeout.

### C: doble escritura y outbox

```powershell
docker compose stop relay
docker compose kill rabbitmq
docker compose run --rm --no-deps cliente publicar tarea15 publicacion_durable
docker compose run --rm --no-deps cliente tarea tarea15
docker compose start rabbitmq
docker compose start relay
docker compose run --rm --no-deps cliente tarea tarea15
```

Esperar que el broker esté saludable y el worker termine. A diferencia de
Ev5, el HTTP 202 confirma **registro durable**, no publisher confirm del
broker; el usuario consulta PENDIENTE/COMPLETADA. La tarea sale automáticamente
del outbox al volver los servicios, sin reenviar desde el cliente.
La prueba automática también mata el relay después del confirm y antes de
marcar enviado, para comprobar la deduplicación del worker.

## 6. Contratos, archivos y limitaciones

- `proto/servicio.proto`: contrato compatible con operaciones previas; se añaden
  OutboxPendientes y OutboxConfirmar; stubs generados en la imagen.
- `dominio.py`: revisiones y tareas persistentes, outbox transaccional.
- `participante.py`: prepare/vote/commit/abort, aplicar/compensar y estados HTTP.
- `coordinador.py`: fases, decisiones, recuperación y reenvío controlado.
- `ver.py`: observación de efectos por ID, no snapshot global instantáneo.
- `relay.py`, `mensajeria.py`, `worker.py`: publicación durable y procesamiento.
- `OBSERVACIONES.md`, `BITACORA.md`: resultados y decisiones técnicas.

2PC garantiza una decisión común bajo el supuesto de bitácoras durables y
recuperación eventual; no significa que dos escrituras en hosts diferentes
se hagan visibles literalmente al mismo instante. Durante una decisión
parcialmente notificada un observador de dos nodos puede ver un efecto ya
confirmado mientras el otro sigue PREPARADA. El observador expone esta ventana
y los locks (no ofrece un snapshot linealizable global). El protocolo bloquea
otras validaciones del recurso preparado hasta que llega la decisión. Las
consultas del HEAD y publicaciones ordinarias no se bloquean porque no
modifican la revisión ya existente que se valida. Un coordinador a la vez usa
un lock OS de su volumen; no hay consenso/elección de líder, replicación,
XA ni recuperación si se pierde el volumen. La saga carece de aislamiento
global y requiere compensaciones idempotentes. El relay puede reenviar;
no se promete entrega exactamente una vez. Se asume red de laboratorio
confiable para autenticación de participantes, sin TLS ni seguridad de producción.

## 7. Resultados comprobados

La ejecución integral del 18 de diciembre obtuvo **16 casos OK de 16**.
El historial final de `proyecto/main` presentó HEAD = 4, con la revisión
inicial y cuatro publicaciones distintas. Las cinco validaciones activas
coincidieron entre el repositorio y el validador y no quedaron bloqueos
pendientes. El caso compensado conservó su registro histórico.

Las pruebas comprobaron recuperación ante caída del coordinador y de
participantes, aceptación durable durante indisponibilidad de RabbitMQ,
reenvío de mensajes sin efectos duplicados, conmutación de API y reentrega
al segundo worker. Durante la caída de gRPC se observó HTTP 504, mientras
la salud de la API continuó disponible.

Consultar `OBSERVACIONES.md` para la descripción de cada caso, sus
evidencias y los límites de estas conclusiones.

## 8. Detención y versionamiento

Para detener el proyecto manual conservando información:
`docker compose --profile herramientas down`.

Para versionar, agregar la carpeta semana15 y las evidencias de la ejecución;
excluir archivos de caché y bases SQLite locales. Si las reglas de Git
ignoran el directorio de evidencias, agregar la corrida seleccionada
explícitamente. Incorporar la entrada de `BITACORA.md` a la bitácora
general del proyecto.
