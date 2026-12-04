# RepoSync — Semana 14: observaciones del laboratorio

**Integrante:** Thomas Pinda. **Dominio:** control de versiones distribuido.
**Fecha de ejecución:** 04-12-2026.

Resultados obtenidos ejecutando el laboratorio en Windows PowerShell y Docker Desktop. Las cifras se transcriben de la salida del monitor y del CSV de la ejecución final. Las horas se conservan tal como las registraron los contenedores. La captura adjunta corresponde al exchange de esta ejecución.

## Paso 1. Entorno
| Verificación | Resultado observado |
|---|---|
| `docker compose config -q` | Finalizó sin errores ni salida. |
| `docker compose --profile herramientas build` | Se construyeron las 12 imágenes. |
| `docker compose up -d --wait rabbitmq` | El broker quedó `Healthy`. |
| Consola de administración | Se accedió a `http://localhost:15672` con `lab / lab`. |

El proyecto Compose se llama `semana14`; utiliza la red `sd_net` y el volumen `rabbit_data` dentro de ese proyecto. El intercambio de mensajes utiliza RabbitMQ mediante AMQP.

## Paso 2. Filtrado por tópico

Se utilizó el exchange durable de tipo `topic` llamado `eventos`. Cada clave tiene la forma `reposync.operacion.rama`. El comodín `*` coincide con una palabra; `#`, con cero o más palabras.

| Suscriptor | Claves de enlace | Cola |
|---|---|---|
| auditoria | `#` | `auditoria`, durable |
| publicaciones | `reposync.push.*` | Temporal y exclusiva, con nombre generado |
| main | `reposync.*.main` | Temporal y exclusiva, con nombre generado |

### Predicción y resultado

Cada celda muestra **predicción / observado**.

| Evento publicado | Auditoría | Publicaciones | Main |
|---|---|---|---|
| `reposync.push.main`, `revision=1` | Sí / Sí | Sí / Sí | Sí / Sí |
| `reposync.rama.desarrollo`, `origen=main` | Sí / Sí | No / No | No / No |
| `reposync.clonar.main`, `head=1` | Sí / Sí | No / No | Sí / Sí |
| `reposync.push.desarrollo`, `revision=2` | Sí / Sí | Sí / Sí | No / No |

Totales observados en esta primera prueba: auditoría recibió **4**, publicaciones recibió **2** y main recibió **2**. Coincidieron con la predicción.

Cada suscriptor tiene su propia cola, por lo que un mismo evento puede llegar a varios suscriptores. Esto difiere de varios trabajadores que compiten por consumir tareas de una sola cola.

### Evento sin destinatarios

Se ejecutó:

```powershell
docker compose run --rm -e EXCHANGE=sin_suscriptores evento reposync.push.main revision=1
```

Resultado: **0 enrutados y 1 descartado por no tener suscriptores**. El exchange de esta prueba no tenía una cola enlazada que coincidiera con la clave. Un exchange por sí solo no almacena los mensajes para futuros suscriptores. Una cola existente sí puede recibirlos aunque su consumidor esté desconectado.

### Captura

`evidencia_exchange.png` muestra el exchange `eventos`, de tipo `topic`, durable, con sus tres enlaces: `#`, `reposync.push.*` y `reposync.*.main`.

## Paso 3. Suscriptores apagados

Se detuvieron con Ctrl+C los suscriptores auditoría y publicaciones. Main permaneció conectado. Luego se publicaron **3** eventos `reposync.push.main`, con `revision=3` e identificadores 1, 2 y 3.

| Suscriptor | Predicción | Resultado observado |
|---|---|---|
| auditoria, durable | Recuperar los 3 al volver | Recuperó los 3 eventos al reiniciarse. |
| publicaciones, temporal | No recuperar eventos del intervalo desconectado | Volvió con una cola nueva; recibió 0 eventos antes de cerrarse nuevamente. |
| main, conectado | Recibir los 3 durante la prueba | Recibió los 3 y llegó a un acumulado de 5. |

Antes de reiniciar auditoría, su cola mostraba **Ready=3, Unacked=0 y Consumers=0** en RabbitMQ. Al reconectarse, a las 14:27:26 según el registro del contenedor, recibió los tres mensajes acumulados.

La cola durable ya estaba declarada y enlazada antes de la desconexión; conservó esos enlaces y acumuló mensajes. La cola exclusiva de publicaciones desapareció al cerrarse la conexión. La nueva cola no tenía los eventos publicados durante su ausencia.

Esta prueba verificó desconexión y recuperación de consumidores. No se reinició el broker. Para conservar mensajes también frente a ese reinicio hacen falta la durabilidad de la cola, mensajes persistentes y almacenamiento conservado. Tampoco se demuestra una garantía de procesamiento exactamente una vez.

## Paso 4. Línea base del flujo

El sensor simuló la **cantidad de validaciones pendientes** de RepoSync. Publicó en el exchange `telemetria`, con la clave `reposync.carga.validaciones`; el monitor utilizó el filtro `reposync.carga.*`.

En cada corrida se enviaron **20 lecturas por segundo durante 30 segundos: 600 lecturas**. Los mensajes incluyeron identificador de corrida, secuencia, total esperado, instante de envío y valor simulado. El indicador no consultó pendientes reales del servidor ni ejecutó validaciones del dominio.

La línea base terminó a las 14:40:42 según el CSV. Se recibieron las **600** lecturas, con **0 pérdidas y 0 desórdenes**. La latencia media fue **1,6 ms**, el percentil 95 **2,2 ms** y la máxima **5,5 ms**. El jitter final fue **0,4 ms** y el máximo **0,8 ms**.

## Paso 5. Monitor congelado cinco segundos

Se ejecutaron las tres corridas completas por separado. En las dos corridas con falla se inició el sensor en segundo plano, se esperaron aproximadamente 10 segundos, se pausó el monitor durante 5 segundos y se reanudó. El sensor siguió enviando durante la pausa. Antes de cambiar la configuración se esperó el resumen `FIN de corrida` y la escritura de la fila del CSV.

El valor `FRESCURA_MS=0` del programa significa **sin configurar TTL**. Con `FRESCURA_MS=500` se declara `x-message-ttl=500` en la cola temporal del monitor. No se reutiliza una cola con argumentos distintos: cada recreación del monitor crea una nueva.

| Escenario | Frescura ms | Recibidas | Perdidas | Desorden |
|---|---:|---:|---:|---:|
| base | Sin límite | 600 | 0 | 0 |
| pausa | Sin límite | 600 | 0 | 0 |
| pausa_frescura | 500 | 506 | 94 | 0 |

Todos los tiempos de la siguiente tabla están expresados en **milisegundos**.

| Escenario | Latencia media | Latencia p95 | Latencia máxima | Jitter final | Jitter máximo |
|---|---:|---:|---:|---:|---:|
| base | 1,6 | 2,2 | 5,5 | 0,4 | 0,8 |
| pausa | 471,4 | 3824,1 | 5257,1 | 0,4 | 329,0 |
| pausa_frescura | 17,0 | 2,1 | 5228,8 | 0,3 | 603,5 |

Fuente: `mediciones/flujo.csv`. El archivo conserva las tres filas originales de la ejecución final, con punto como separador decimal.

### Interpretación

**Sin pausa:** las 600 lecturas llegaron con latencia baja. Es la referencia para evaluar el efecto de congelar al receptor.

**Pausa sin frescura:** se recibieron las 600 lecturas. Los mensajes se acumularon y llegaron después de reanudar el monitor. La latencia media pasó de 1,6 a 471,4 ms; el máximo alcanzó aproximadamente 5,26 segundos. Se conservó la información, pero una parte llegó tarde.

**Pausa con frescura:** se recibieron 506 lecturas y faltaron 94, un **15,7 %** de las 600 enviadas. El resultado es consistente con el descarte por caducidad de las lecturas que esperaron demasiado en la cola. La media bajó a 17,0 ms y el p95 a 2,1 ms. Estos valores se calculan sobre las lecturas recibidas; las descartadas se contabilizan como pérdidas y no entran en los percentiles.

**Por qué el máximo siguió cerca de cinco segundos:** el TTL limita la permanencia en la cola; no impone un plazo total hasta que la aplicación procesa el mensaje. Una lectura ya entregada y pendiente de ACK puede quedar detenida con el monitor. El máximo de 5228,8 ms es compatible con ese comportamiento; estas métricas agregadas no identifican por sí solas el mensaje concreto. El monitor usa `prefetch_count=1`.

**Por qué el jitter máximo no bajó:** con frescura alcanzó 603,5 ms, frente a 329,0 ms sin frescura. El salto entre una entrega retrasada y las siguientes lecturas, después del descarte, es compatible con ese pico de variación. Por tanto, descartar mensajes antiguos mejoró media y p95 en esta prueba, pero no todas las métricas. El jitter final volvió a valores bajos porque el flujo continuó normalmente después de la pausa.

Las diferencias con los números de referencia de la guía no implican una falla: dependen de los instantes de pausa, la ejecución de Docker y el equipo. Se observaron los tres comportamientos previstos: entrega rápida, acumulación con entrega tardía y descarte por frescura.

### Cómo se calculan las métricas

- **Latencia:** instante de llegada menos instante de envío, expresado en milisegundos. Los contenedores comparten el reloj del equipo; no se evalúa sincronización entre equipos distintos.
- **p95:** percentil 95 de las latencias recibidas, calculado por el monitor con `statistics.quantiles`.
- **Jitter:** estimador de RFC 3550, `J = J + (abs(D) - J) / 16`, donde `D` compara la separación entre llegadas con la separación entre envíos consecutivos recibidos.
- **Pérdidas finales:** total anunciado por el sensor menos cantidad de secuencias únicas recibidas.
- **Desorden:** lecturas únicas cuya secuencia es menor que la mayor secuencia recibida anteriormente.

## Preguntas de cierre

1. **¿Qué es un mensaje y qué es un flujo en RepoSync?**

Un evento individual, como una publicación aceptada o una validación terminada, informa algo concreto que ocurrió. Para auditoría puede ser necesario conservarlo. Un flujo es una sucesión continua de lecturas, como la cantidad de validaciones pendientes: en un panel interesa especialmente el valor más reciente. En este laboratorio esa cantidad fue simulada.

2. **¿Qué cambia en el publicador al añadir un consumidor?**

Si utiliza el contrato existente, no necesita incorporar la dirección del nuevo consumidor. Este declara su cola y sus enlaces; RabbitMQ enruta los mensajes según las claves. El contenido de los eventos sí debe mantenerse compatible con los consumidores.

3. **¿Qué mostrar en la demostración?**

Publicar un evento `reposync.push.main` y mostrar que coincide con los tres filtros. Desconectar auditoría y publicaciones, enviar tres eventos y comparar la recuperación de auditoría con la ausencia de recuperación de publicaciones. Finalmente, comparar las tres filas del flujo para explicar el compromiso entre conservar todas las lecturas y recibir información reciente.

4. **¿Cuándo usar cada alternativa?**

Para un registro de cambios o tareas que deben conservarse, interesa recibir todos los eventos, aunque el consumidor se retrase. Para un panel de carga puede ser razonable descartar lecturas antiguas, siempre que se acepte esa pérdida. El TTL de este laboratorio no garantiza por sí solo que toda lectura procesada tenga menos de 500 ms de antigüedad.

## Alcance y registro para la bitácora del proyecto

El laboratorio adapta claves, datos y escenarios a RepoSync. `evento.py` publica avisos manuales: no ejecuta PUSH, no crea ramas y no está integrado automáticamente a las transacciones del servidor. La telemetría también es simulada. Las pruebas de esta semana verifican pub/sub y calidad del transporte bajo una pausa controlada.

Correcciones técnicas registradas durante el trabajo:

- Se separó el exchange `eventos` del exchange de flujo `telemetria`.
- Se distinguió ausencia de consumidores de ausencia de colas enlazadas.
- Se documentó que durabilidad de cola, persistencia de mensajes y conservación del volumen son condiciones diferentes.
- Se contó la pérdida final usando el total anunciado por el sensor, incluidos faltantes al principio o al final.
- Se completó cada corrida antes de recrear el monitor. Un intento previo se interrumpió al cambiar de escenario durante el envío; se conservó como respaldo y se repitieron las tres corridas. El CSV entregado corresponde únicamente a las corridas finales completas.
- Se explicitó que las mediciones anteriores de serialización comparaban payload, no todo el tráfico de red ni escalabilidad. Pyro5 utiliza un directorio de nombres; gRPC localiza su destino mediante configuración y DNS de Docker.

Este registro describe correcciones técnicas verificables. Las indicaciones particulares de retroalimentación del docente sobre la Evaluación 4 deben incorporarse a la bitácora general del proyecto cuando corresponda; no se atribuyen aquí comentarios que no se han proporcionado.

## Referencias

- Guía de laboratorio N.º 6, Semana 14, Sistemas Distribuidos, Universidad de Los Lagos.
- RabbitMQ, TTL: <https://www.rabbitmq.com/docs/ttl>.
- RFC 3550, estimador de jitter, sección 6.4.1 y apéndice A.8: <https://www.rfc-editor.org/rfc/rfc3550>.
