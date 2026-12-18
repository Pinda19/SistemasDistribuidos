# RepoSync — Proyecto integrador

**Integrante:** Thomas Pinda · **Dominio 04:** control de versiones distribuido.

Simulador de repositorio que conserva ramas, HEAD, revisiones y mensajes. Integra REST, gRPC, objetos Pyro5, RabbitMQ, transacciones distribuidas de semana 15 y coordinación de escrituras de semana 16. No implementa Git ni transferencias reales de archivos.

## Levantar en tres comandos

Desde la carpeta `proyecto/`, con Docker Desktop (Linux containers):

```powershell
docker compose up -d --build --wait --scale worker=2
docker compose ps
docker compose run --rm cliente_pyro nombres
```

API: http://localhost:8086/docs · RabbitMQ: http://localhost:15685 (lab/lab). Se pueden cambiar los puertos por `PUERTO_HTTP` y `PUERTO_RABBIT`.

## Arquitectura

Ver `arquitectura.drawio` y `bitacora.md`. La red lógica de Compose es `sd_net` (Docker antepone el nombre del proyecto para aislar instancias).

| Nodo | Rol |
|---|---|
| nginx, api1, api2 | Balanceo y API REST sin estado |
| grpc | Dominio persistente, servidor gRPC, objeto remoto Repositorio y participante de 2PC/Saga |
| validador | Objeto remoto Validador y participante independiente de 2PC/Saga |
| nombres | Localiza sd.pinda.repositorio, sd.pinda.validador y sd.pinda.coordinador |
| coordinacion | Permisos por rama con arriendo y tokens en volumen |
| rabbitmq, relay, worker (2) | Outbox, cola durable y procesamiento asíncrono |
| coordinador | Cliente orquestador 2PC/Saga, distinto del servicio de permisos |

El cliente Pyro abre un CambioEnCurso en Repositorio; el servidor devuelve una referencia remota con estado. Se agrega texto, se confirma o cancela explícitamente. Confirmar llama al Validador remoto y al coordinador por nombre. La referencia se elimina al confirmar o cancelar; un conflicto la conserva para inspección/cancelación. El cambio temporal sigue siendo volátil.

## Pruebas y demostraciones

En un proyecto limpio:

```powershell
docker compose run --rm cliente_pyro ciclo
docker compose run --rm cliente_pyro cerca
docker compose run --rm cliente_pyro estado
```

`ciclo` prueba la referencia remota y el conflicto. `cerca` demuestra dos ramas independientes, vencimiento del permiso, rechazo del token atrasado y HEAD intacto. Usar `cerca` una vez por entorno limpio (IDs de prueba fijos).

Ejemplo REST de publicación diferida:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8086/repos/proyecto/ramas/main/publicaciones -ContentType application/json -Body '{"id_solicitud":"demo16","mensaje":"publicacion"}'
Invoke-RestMethod http://localhost:8086/tareas/demo16
docker compose logs worker
```

El POST registra tarea y outbox de forma atómica; relay publica con confirmación, los dos workers consumen y llaman al repositorio. La validación remota ocurre antes de modificar HEAD. El ACK se envía después de persistir. Repetir un UID no duplica efectos. Para validar revisiones ya existentes con 2PC y saga:

```powershell
docker compose run --rm coordinador 2pc --id demo-tx --revision 0
docker compose run --rm coordinador saga --id demo-saga --revision 0
docker compose run --rm ver --una
```

## Coordinación y falla provocada

La clave es repositorio/rama. El coordinador concede permisos con FIFO, lease de tres segundos y token durable. El repositorio rechaza una escritura si su token no es superior al último aplicado; cerca, HEAD, revisión e ID se guardan en una transacción. El chequeo optimista de base sigue evitando sobreescritura entre clientes. Lecturas y registro de tarea pendiente no necesitan bloqueo de HEAD.

Predicción: al matar `coordinacion`, las lecturas continúan, los pushes nuevos reciben error temporal y las tareas pendientes se reencolan al intentar procesarlas. Al reiniciar, se conserva la secuencia durable, se espera el vencimiento de permisos previos y se reanudan escrituras.

```powershell
docker compose kill coordinacion
docker compose logs grpc worker
docker compose start coordinacion
docker compose run --rm cliente_pyro estado
```

**Prueba completa:** desde `semana16/`, ejecutar `powershell -ExecutionPolicy Bypass -File .\pruebas.ps1 -SoloProyecto`. Utiliza un entorno aislado, comprueba las funcionalidades y guarda aserciones y registros. Sin el parámetro también ejecuta el laboratorio.

## Alcance y límites

- Coordinador único y servidor de nombres único: no hay alta disponibilidad ni consenso/replicación del estado.
- El token protege contra escrituras obsoletas después de un token más reciente aplicado; no equivale a revocar físicamente al proceso congelado. El permiso se confía a nodos del laboratorio.
- `publicar_con_permiso` es una operación interna de demostración de cerca, sin autenticación de producción. No se expone por REST. No debe publicarse fuera de la red de laboratorio.
- La cola procesa publicaciones diferidas con validación previa. Las transacciones 2PC/Saga permiten registrar validaciones distribuidas de revisiones existentes; no hay creación automática de una tarea distinta de validación posterior a cada push.
- Los cambios temporales requieren confirmar o cancelar; no persisten ni tienen expiración automática. Las revisiones, tareas, cerca, efectos de validación y secuencias sí persisten.
- Se ejecutaron cinco pruebas locales de núcleo y una validación en Docker Desktop el 18-12-2026. De 17 casos combinados de laboratorio y proyecto, el registro reporta 11 OK y 6 FALLO. En el proyecto se verificaron el flujo principal, la concurrencia, la recuperación de coordinación, Validador y nombres, la cola, la reentrega y 2PC/Saga. La prueba de objetos por referencia tiene evidencia funcional favorable, aunque falló la comprobación textual. La prueba de escritor atrasado quedó incompleta por un cierre de conexión Pyro y debe repetirse. La demostración final queda pendiente. Consultar la bitácora y las evidencias de semana16.

Para detener sin eliminar datos: `docker compose down`. Para eliminar exclusivamente los datos de una instancia de ensayo: `docker compose down -v`.
