# Bitácora del proyecto integrador

## Entrada 1 — Semana 12 — Preparación del 20-11-2026

**Integrante:** Thomas Pinda.

**Decisiones:** conservar el dominio RepoSync de semana11 sin cambios y exponer
Repositorio como entrada; CambioEnCurso representa autor, base y rutas mediante
una referencia remota. El proyecto integrador añadirá Validador en otro nodo.

**Motivos:** mantener las reglas de conflicto ya estudiadas y separar negocio de
transporte. Usar el inventario genérico no representaría el tema asignado.
La devolución de diccionarios basta para consultas, pero una referencia remota
permite estudiar vida y pérdida de un cambio temporal.

**Desarrollo:** objetos, cliente, servidor, Compose, pruebas funcionales,
observaciones de los cinco pasos y propuesta de alcance. Se validaron Pyro5,
referencias, modos y fallos entre procesos locales separados. El dominio se
comparó byte por byte con el de semana11.

**Validación recibida:** el 20-11-2026 se ejecutó pruebas.ps1 en Windows con
Docker Desktop. El registro concluye con PRUEBAS TERMINADAS; los cuatro bloques
de aserciones remotas terminaron en OK. Se comprobaron las tres situaciones
de falla del paso 5 y el re-registro periódico. Se incorporaron las salidas a
observaciones.md y se completó calidad.md.

**Problemas:** la primera comprobación se realizó entre procesos locales; la validación posterior se realizó en Docker Desktop. Se contempló que la primera llamada de una conexión cortada
puede informar ConnectionClosedError antes de detectar la referencia colgante.
No se reintentan publicaciones automáticamente cuando el resultado es desconocido.

| Próximo paso | Responsable | Plazo |
|---|---|---|
| Pruebas Docker y documentación | Thomas Pinda | Completado 20-11-2026 |
| Solicitar revisión del alcance | Thomas Pinda / docente | Próxima instancia de revisión |
| Integrar RabbitMQ con dos workers | Thomas Pinda | 26-11-2026 |
| Añadir persistencia y segundo nodo de objetos | Thomas Pinda | Antes de la demostración final |
| Implementar coordinación y probar la falla | Thomas Pinda | 11-12-2026 |

## Entrada 2 — Semana 13 — Preparación del 27-11-2026

Se integró RabbitMQ a la base real de semana12. Se conserva el contrato Pyro5
existente y se agrega `ejecutar_cola` para que los procesadores sin estado
llamen al servidor. Se asigna UID de lote y posición a cada mensaje; se
mantiene el resultado por UID bajo un lock del servidor para evitar escrituras
duplicadas ante reentregas mientras el servidor permanece vivo.

Se preparó la validación remota de metadatos de revisiones y la consulta por UID,
con dos consumidores competidores. La publicación de validaciones es explícita
por ahora. Quedan pendientes el nodo Validador separado, el envío automático
tras publicación y la persistencia de revisiones y resultados en disco,
previstos en ALCANCE.md. No se cambia el alcance aprobado (aún pendiente).

La topología implementada está en `topologia_colas.drawio`. Las pruebas de
persistencia del broker, caída de procesadores, deduplicación, validación,
master-worker y speedup están especificadas en las pruebas de semana13.
En esta fecha todavía estaba pendiente la validación en Docker Desktop; los resultados se incorporan en la entrada siguiente.

## Entrada 3 — Semana 13 — Validación en Docker del 27-11-2026

Se recibieron las evidencias reales de `semana13/evidencias/20261127_124816_dc4eb9/` y las cuatro mediciones. Se comprobaron 20 mensajes persistentes tras reiniciar RabbitMQ; con ACK manual se completaron 12/12 operaciones, incluyendo el mensaje 3 reentregado de `9053dd` a `f8c5b7`. Con ACK automático se completaron 8/12 y se perdieron cuatro. El UID repetido no creó una segunda revisión (41), las dos validaciones de esa revisión fueron correctas y se descartó una operación inexistente.

Master-worker devolvió 348.513 primos en todas las configuraciones: 75,975; 40,209; 41,844 y 30,814 segundos para 1, 2, 3 y 4 workers. Se generaron CSV y SVG. Se actualizó el análisis con evidencia y se dejó pendiente el experimento de 10 trozos y confirmar las CPU asignadas a Docker. No se afirma que el estado en RAM sobreviva al reinicio del servidor, ni que esté implementado el Validador independiente o la validación automática posterior al push.

## Entrada 4 — Semana 14 — Validación del 04-12-2026

Se completó el laboratorio de topic exchange con claves de RepoSync. Auditoría (`#`) recibió cuatro eventos; publicaciones (`reposync.push.*`), dos; main (`reposync.*.main`), dos. La consola mostró los tres enlaces del exchange `eventos`. En el exchange separado sin destinatarios se descartó un evento no enrutable.

Durante la desconexión se enviaron tres eventos: auditoría durable los acumuló y recuperó; publicaciones temporal recibió cero del intervalo al volver. Main, conectado, recibió los tres.

Se completaron tres corridas de 600 lecturas a 20 Hz durante 30 segundos. Base: 600 recibidas, 0 pérdidas, media 1,6 ms. Pausa de cinco segundos sin frescura: 600 recibidas, 0 pérdidas, media 471,4 ms. Pausa con frescura de 500 ms: 506 recibidas, 94 pérdidas, media 17,0 ms. El máximo siguió cerca de cinco segundos porque el TTL limita la espera en la cola, no toda la vida de un mensaje ya entregado. Evidencias: `semana14/observaciones.md`, `mediciones/flujo.csv` y `evidencia_exchange.png`.

Un intento anterior cambió de escenario durante una corrida. Se conservó como respaldo y se repitieron las tres mediciones completas; el CSV final utiliza las corridas válidas.

## Entrada 5 — Evaluación 5 — Integración del 04-12-2026

Se añadió `evaluacion5` como entrega independiente, levantada desde su Compose: Nginx, dos FastAPI, RepoSync gRPC, RabbitMQ y worker en contenedores separados, más un cliente HTTP opcional. La consulta de HEAD y PUSH pasan de REST a gRPC con deadline. La API registra publicaciones diferidas, confirma su envío a una cola durable y permite consultar el resultado por ID. El worker usa mensajes persistentes, ACK manual posterior al resultado durable y prefetch 1.

No se recibió retroalimentación particular del docente sobre Ev4. Se incorporaron mejoras sobre las limitaciones identificadas en el informe anterior:

1. Persistencia transaccional de revisiones, HEAD, tareas y resultados por ID en SQLite sobre volumen. Antes el reinicio del proceso borraba la RAM.
2. Verificación de operación y contenido cuando se reutiliza un ID. Una misma solicitud recupera su respuesta; reutilizarlo con otro contenido se rechaza. La deduplicación también sobrevive al reinicio.

La tabla real de semana14 respalda mantener las publicaciones sin TTL: para un cambio confirmado interesa completitud antes que descartar trabajo por antigüedad. Esa medición corresponde a telemetría del laboratorio, no al rendimiento de la API nueva.

La topología editable está en `evaluacion5/arquitectura.drawio`; el recorrido, predicciones de fallas y respuestas están en README y GUION. `evaluacion5/VERIFICACION.md` delimita las comprobaciones locales y las verificaciones pendientes en Docker Desktop.

Límites declarados: gRPC, Nginx y RabbitMQ siguen siendo nodos únicos; las APIs no replican el dominio. Registrar tarea y publicar mensaje no constituyen una transacción distribuida. Un envío sin confirmación exige reintentar con el mismo ID; un outbox automático queda pendiente. No se modifica el alcance futuro del proyecto de objetos distribuidos ni se presenta como terminado el Validador independiente.


## Entrada 6 — Semana 15 — Validación del 18-12-2026

Se implementaron validaciones distribuidas con 2PC y Saga en participantes independientes (Repositorio y Validador), decisiones persistentes, recuperación, compensación e idempotencia. Se incorporó Transactional Outbox para almacenar una tarea y su despacho pendiente en la misma transacción; relay confirma en RabbitMQ antes de marcar envío.

Las evidencias de semana15 registraron 16/16 casos correctos, cinco validaciones activas coincidentes, sin bloqueos pendientes y HEAD 4 (cuatro publicaciones más la revisión inicial). Evidencias: `semana15/evidencias/20261218_112941_643110/`. Se conserva este resultado histórico para semana15; no constituye una ejecución de semana16.

## Entrada 7 — Semana 16 — Coordinación entre nodos (18-12-2026)

Se incorporó exclusión mutua centralizada por repositorio/rama mediante el servicio `coordinacion`. Cada permiso incluye un arriendo de tres segundos y un token persistente. El repositorio controla la cerca en la misma transacción que actualiza HEAD, conserva el control optimista por base y mantiene la deduplicación por ID.

Las operaciones REST/gRPC, Pyro5 y las publicaciones de RabbitMQ utilizan la misma ruta de coordinación. Se integró un servidor de nombres, el objeto Repositorio, el Validador en un nodo independiente y CambioEnCurso, con confirmación o cancelación explícita. Se conservan 2PC, Saga y Transactional Outbox de la semana 15.

El laboratorio estudia exclusión mutua, condiciones de carrera, arriendos, tokens de cerca y elección de líder Bully. Para la aplicación se eligió exclusión mutua por rama. Bully se utiliza como demostración separada.

### Validación en Docker Desktop

Fecha: 18-12-2026. Evidencias: `semana16/evidencias/20261218_120218_04860d/`.

Se ejecutaron 17 casos: 11 quedaron registrados como OK y 6 como FALLO. La revisión de los registros permite distinguir dos fallos de comprobación textual (Bully y objetos remotos) de cuatro escenarios sin validación completa (tres corridas del laboratorio y token de cerca del proyecto). Se conserva el resultado original.

**Laboratorio:** con exclusión mutua se obtuvieron 60/60 incrementos, 60 escrituras aceptadas y cero arriendos vencidos. Sin exclusión se obtuvieron 28/60, perdiéndose 32 actualizaciones aunque se aceptaron las 60 escrituras. En las corridas de congelamiento se observaron arriendos vencidos, pero se cerraron conexiones Pyro antes de obtener resultados finales. En la caída del coordinador se observaron 88 incrementos antes de la falla, 92 durante ella y token 93 tras el reinicio, sin completar los 300 incrementos esperados.

**Bully:** el liderazgo pasó por los nodos 3 → 2 → 3 → 1. Se observaron ventanas de 19,0 s sin líder tras detener los nodos 3 y 2, y 6,0 s durante la falla del directorio. La URI conocida permitió contactar al nodo 1 incluso sin servidor de nombres. Al volver el directorio se recuperaron los registros. La comprobación textual no reconoció los mensajes con caracteres acentuados alterados.

### Resultados de RepoSync

- **REST/gRPC:** el push inicial avanzó a HEAD 1; repetir el mismo ID devolvió el resultado existente sin crear otra revisión. También se verificó la creación de rama y se observaron las dos réplicas REST.
- **Objetos distribuidos:** se registraron Repositorio, Validador y Coordinador. Se abrió un CambioEnCurso, se confirmó y se obtuvo HEAD 2. Otro cambio se canceló; ambas referencias dejaron de estar disponibles. El log del Validador del nodo independiente registra la validación remota del mensaje «cambio remoto: contenido». La comprobación textual de esa validación quedó marcada como FALLO por la alteración de caracteres en la salida.
- **Concurrencia:** dos clientes partieron de la misma base. Cliente-b obtuvo HEAD 3 y cliente-a recibió CONFLICTO: HEAD=3. Se agregó una sola revisión.
- **Caída del coordinador:** la lectura continuó con HEAD 3, la escritura se rechazó temporalmente y no se produjo una modificación. Luego del reinicio el token avanzó de 10 a 11 y el reintento obtuvo HEAD 4.
- **Caída del Validador:** la escritura no se realizó mientras el nodo estaba detenido. Tras recuperarlo, el push obtuvo HEAD 5.
- **Cola y reentrega:** worker-1 procesó cola16a (HEAD 6) y worker-2 procesó cola16b (HEAD 7). Worker-1 persistió falla16 en HEAD 8 antes de caer; worker-2 recibió el mismo mensaje, recuperó el resultado con duplicado=True y envió ACK. Se mantuvo una sola revisión para ese ID.
- **Transacciones:** tx16 quedó CONFIRMADA mediante 2PC y saga16 APLICADA. Ambos participantes registraron dos efectos activos coincidentes y cero bloqueos.
- **Directorio:** después de reiniciar el servidor de nombres se recuperaron los tres registros y el push ns16 obtuvo HEAD 9.
- **Cerca:** la prueba de rechazo del token vencido se interrumpió antes de solicitar el segundo permiso por ConnectionClosedError. Se confirmó la exclusión ordinaria y la recuperación de la secuencia, pero no se comprobó en Docker el rechazo de la escritura retrasada.

### Conclusión y pendientes

RepoSync integró los componentes de las semanas anteriores. Se comprobó el recorrido principal, la concurrencia, la recuperación de servicios y la ausencia de duplicación de revisiones en la reentrega. La validación de cerca con un escritor retrasado todavía requiere renovar las conexiones Pyro después de períodos de inactividad, repetir las corridas c3, c4 y c5, y verificar el rechazo TOKEN_OBSOLETO de extremo a extremo. También se debe normalizar la codificación de los registros para comprobar Bully y el Validador sin ambigüedad.

Límites: coordinador y repositorio no replicados; Pyro en una red de laboratorio sin autenticación; referencias temporales sin expiración automática; validación en cola previa a la modificación de HEAD y validaciones distribuidas separadas sobre revisiones existentes. La Evaluación 6 queda pendiente de demostración y calificación.
