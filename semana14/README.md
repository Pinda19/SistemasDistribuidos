# RepoSync — Semana 14: pub/sub y flujo con jitter

Base: Semana 13 publicada en `Pinda19/SistemasDistribuidos`

## 1. Preparar en Windows

Extraer la carpeta `semana14` del ZIP en la raíz del repositorio, junto a `semana13`. Con Docker Desktop iniciado, abrir PowerShell en esa raíz.

Si Semana 13 sigue usando el puerto 15672, detenerla primero, conservando su volumen:

```powershell
docker compose -f semana13/docker-compose.yml --profile herramientas down
```

Preparar Semana 14:

```powershell
cd semana14
docker compose config -q
docker compose --profile herramientas build
docker compose up -d --wait rabbitmq
docker compose ps rabbitmq
```

`config -q` no imprime nada si el YAML es válido. RabbitMQ debe aparecer healthy. Consola: http://localhost:15672, usuario **lab**, clave **lab**. No usar guest: se conservan las credenciales de la Semana 13 real.

La separación del proyecto Compose (`name: semana14`) conserva la red y el volumen de semana13. Los servicios de esta semana usan `sd_net`, y los nuevos clientes incluyen las credenciales del broker.

## 2. Evento sin destinatarios

Desde `semana14`, antes de abrir suscriptores:

```powershell
docker compose run --rm -e EXCHANGE=sin_suscriptores evento reposync.push.main revision=1
```

Esta prueba usa un exchange separado, sin colas enlazadas. Debe informar que el evento no tuvo destinatarios. Un exchange durable por sí solo no almacena eventos: se necesitan colas enlazadas. Si una cola durable ya existe y tiene un enlace coincidente, un evento puede almacenarse aunque su consumidor esté apagado.

## 3. Filtrado por tópico — cuatro terminales

En cada terminal abrir `semana14` antes de ejecutar su comando. Dejar las tres primeras abiertas hasta ver el mensaje `suscrito`.

Terminal 1, auditoría de todos los eventos, cola durable:

```powershell
docker compose run --rm -e NOMBRE=auditoria -e CLAVES="#" -e COLA=auditoria suscriptor
```

Terminal 2, publicaciones en cualquier rama, cola temporal:

```powershell
docker compose run --rm -e NOMBRE=publicaciones -e CLAVES="reposync.push.*" suscriptor
```

Terminal 3, cualquier operación sobre main, cola temporal:

```powershell
docker compose run --rm -e NOMBRE=main -e CLAVES="reposync.*.main" suscriptor
```

Terminal 4, publicar uno por uno y contrastar la tabla de observaciones:

```powershell
docker compose run --rm evento reposync.push.main revision=1
docker compose run --rm evento reposync.rama.desarrollo origen=main
docker compose run --rm evento reposync.clonar.main head=1
docker compose run --rm evento reposync.push.desarrollo revision=2
```

La clave se divide en `dominio.operacion.rama`. `*` reemplaza una palabra; `#`, cero o más. Cada suscriptor tiene su propia cola: un evento coincidente puede llegar a varios suscriptores. Esto difiere de los procesadores de semana13 que compiten por tareas de una misma cola.

`evento.py` publica avisos de laboratorio con claves del dominio. **No ejecuta PUSH, no crea ramas y no representa una notificación automática integrada al servidor.** Así se estudia el enrutamiento del topic exchange sin alterar la lógica de RepoSync.

Capturar en la consola RabbitMQ: **Exchanges → eventos**, mostrando los tres bindings. Guardar como `semana14/evidencia_exchange.png`.

## 4. Caída de suscriptores

1. Presionar Ctrl+C en terminales 1 y 2. Dejar funcionando el suscriptor main.
2. Publicar desde terminal 4:

```powershell
docker compose run --rm evento --n 3 reposync.push.main revision=3
```

3. Mirar Queues en la consola. La cola `auditoria` debería mostrar **3 Ready**; la cola temporal de publicaciones deja de existir al cerrarse su conexión.
4. Volver a ejecutar los mismos comandos de terminales 1 y 2. Auditoría debe recuperar tres eventos. Publicaciones empieza sin esos eventos anteriores; main los recibió mientras seguía conectado.

La cola durable debe haberse creado y enlazado antes de la falla. Una suscripción nueva no recibe el pasado solo por llamarse durable. La durabilidad de la cola, la persistencia del mensaje y el volumen del broker son conceptos diferentes. Aquí los eventos se publican como persistentes y RabbitMQ tiene un volumen, pero no se promete exactamente una vez.

## 5. Flujo continuo — línea base

El sensor simula **cantidad de validaciones pendientes** de RepoSync. No consulta pendientes reales ni ejecuta validaciones. Cada mensaje contiene corrida, secuencia, total esperado, instante de envío y valor simulado; el monitor mide la calidad del transporte. El topic del flujo es `reposync.carga.validaciones`, en el exchange separado `telemetria`.

Terminal 1:

```powershell
$env:ESCENARIO="base"
$env:FRESCURA_MS="0"
docker compose up -d --force-recreate monitor
docker compose logs -f monitor
```

Esperar `monitor listo`. Terminal 2:

```powershell
docker compose run --rm sensor
```

Por defecto emite 20 lecturas/s durante 30 s: **600 lecturas**. Esperar en los logs del monitor a `FIN de corrida` y `fila agregada a mediciones/flujo.csv`. Hay una espera de tres segundos de inactividad al finalizar. No iniciar otra corrida antes de ese resumen.

Ctrl+C sobre `logs -f` solo cierra el seguimiento del log; no detiene el monitor.

## 6. Monitor pausado sin frescura

En terminal 1, salir del seguimiento del log con Ctrl+C y configurar:

```powershell
$env:ESCENARIO="pausa"
$env:FRESCURA_MS="0"
docker compose up -d --force-recreate monitor
docker compose logs -f monitor
```

Esperar `monitor listo`. En terminal 2 ejecutar sensor y, enseguida, pegar la secuencia de terminal 3.

Terminal 2:

```powershell
docker compose run --rm sensor
```

Terminal 3:

```powershell
Start-Sleep -Seconds 10
docker compose pause monitor
Start-Sleep -Seconds 5
docker compose unpause monitor
```

Esperar `FIN de corrida`. Se espera acumulación y entrega tardía: puede llegar todo, con latencias y jitter mayores. Registrar lo observado, sin copiar cifras de referencia como si fueran resultados propios.

## 7. Monitor pausado con frescura de 500 ms

En terminal 1:

```powershell
$env:ESCENARIO="pausa_frescura"
$env:FRESCURA_MS="500"
docker compose up -d --force-recreate monitor
docker compose logs -f monitor
```

Esperar `monitor listo` y repetir los comandos de sensor y pausa del punto 6. Cada recreación crea una cola temporal nueva y permite aplicar otro TTL sin reutilizar una cola con argumentos incompatibles.

El TTL descarta lecturas que llevan más de 500 ms **esperando en la cola**. Una lectura ya entregada y pendiente de ACK puede conservarse durante la pausa: por eso el máximo puede seguir siendo grande aunque disminuyan media y p95. El monitor usa prefetch=1.

Completar las tres filas de observaciones con los resultados de `mediciones/flujo.csv`: base, pausa y pausa_frescura. Las pérdidas finales usan el total anunciado por el sensor para contar también faltantes al final. No hay mediciones precargadas.

## 8. Qué se está midiendo

- **Latencia:** llegada menos envío, en milisegundos. Los contenedores comparten el reloj del host; en máquinas distintas habría que sincronizarlo.
- **Jitter:** variación suavizada de los tiempos de tránsito, con el estimador de RFC 3550: `J = J + (abs(D) - J)/16`. No es simplemente la latencia máxima ni la desviación estándar.
- **Pérdidas:** secuencias que no llegaron. Durante el flujo solo se conocen huecos hasta la mayor secuencia vista; al cierre se usa el total esperado.
- **Desorden:** lecturas únicas que llegan después de una secuencia mayor.

No emitir dos sensores simultáneos hacia este monitor. Si no recibió ninguna lectura, no puede deducir desde el silencio cuántas se enviaron y no produce una fila con pérdidas inventadas.

## 9. Entrega y cierre

Conservar `observaciones.md`, el CSV con tres escenarios y `evidencia_exchange.png`. El código de esta carpeta se conserva para reproducir las pruebas. Las tablas de resultados se completan con la ejecución real.

Para detener sin eliminar mensajes/volumen:

```powershell
docker compose --profile herramientas down
```

`down -v` también elimina el volumen: usarlo solo después de guardar la evidencia y cuando se quiera borrar las colas y mensajes del laboratorio.

Desde la raíz del repositorio:

```powershell
git add semana14
git commit -m "Semana 14: pubsub RepoSync y medicion de flujo"
git push
```

## Referencias

Material del curso: Semana 14, Laboratorio N.º 6. RabbitMQ, tutorial de topic exchanges: https://www.rabbitmq.com/docs/tutorials/tutorial-five-python . TTL: https://www.rabbitmq.com/docs/ttl . Jitter: RFC 3550, apartado 6.4.1 y apéndice A.8, https://www.rfc-editor.org/rfc/rfc3550 .
