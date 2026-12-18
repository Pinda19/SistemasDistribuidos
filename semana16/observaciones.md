# Laboratorio N°7 — Observaciones (semana 16)

**Equipo:** Pinda  
**Integrante:** Thomas Pinda  
**Dominio:** RepoSync — control de versiones distribuido  
**Fecha:** 18-12-2026

Evidencias: `evidencias/20261218_120218_04860d/`.

## Paso 1 y 2 — Coordinador y condición de carrera

| Corrida | SIN_LOCK | CERCA | CONGELAR_EN | Valor final | Esperado | Aceptadas | Rechazadas | Vencidos |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 · con coordinador | 0 | 0 | 0 | 60 | 60 | 60 | 0 | 0 |
| 2 · sin exclusión | 1 | 0 | 0 | 28 | 60 | 60 | 0 | 0 |

Con exclusión mutua se completaron los 60 incrementos sin pérdidas. Sin exclusión se perdieron 32 actualizaciones (53,3 % de los incrementos esperados). Las 60 escrituras se aceptaron, pero varias sobrescribieron valores que otros workers acababan de modificar.

Registro de `c2.logs.txt` (acentos normalizados): «OJO worker_1 escribió 5 sobre 5, se perdió 1 actualización».

Al igual que en la semana 6, leer, modificar y escribir no son una operación indivisible. La diferencia es que aquí los procesos se ejecutan en nodos distintos; un lock local no cubre el intervalo entre las llamadas remotas.

## Paso 3 — Fallas en la exclusión mutua

| Corrida | SIN_LOCK | CERCA | CONGELAR_EN | Valor final | Esperado | Rechazadas | Vencidos |
|---|---:|---:|---:|---|---:|---|---|
| 3 · congelado sin cerca | 0 | 0 | 5 | Sin medición final | 60 | Sin medición final | Al menos 2 en logs |
| 4 · congelado con cerca | 0 | 1 | 5 | Sin medición final | 60 | Sin medición final | Al menos 2 en logs |
| 5 · caída del coordinador | 0 | 1 | 0 | Sin medición final | 300 | Sin medición final | Al menos 2 tras reinicio |

### Corrida 3: arriendo sin cerca

Predicción: al congelarse worker_1 durante ocho segundos, su arriendo de tres segundos debe vencer y permitir que otro worker entre. La escritura atrasada podría sobrescribir el contador.

Se observó worker_1 congelado con token 7 después de leer 6. El coordinador registró ARRIENDO VENCIDO para ese token y posteriormente para el token 9 de worker_3. Al despertar, worker_1 intentó escribir 7, pero la llamada terminó en `ConnectionClosedError: receiving: not enough data`. Los otros workers también experimentaron cierres de conexión al leer. No se confirmó la escritura atrasada ni se obtuvo un valor final.

Fuente: `c3.logs.txt`.

### Corrida 4: arriendo con cerca

Predicción: el recurso debe rechazar un token antiguo después de aceptar un permiso de mayor número. El worker debe adquirir un nuevo permiso y reintentar el incremento.

Worker_1 se congeló con token 14 después de leer 13. El coordinador registró los vencimientos de los tokens 14 y 15. Worker_1 despertó e intentó escribir 14, pero su conexión al recurso se cerró. Los otros workers también terminaron con errores de conexión. No se cuenta con una escritura vieja explícitamente rechazada en esta corrida ni con la medición final.

Fuente: `c4.logs.txt`.

### Corrida 5: caída y recuperación del coordinador

Predicción: durante la caída no se conceden nuevos permisos; al volver el servicio se conserva la secuencia y la corrida debería continuar hasta 300.

| Momento | Valor contador | Escrituras | Último token del recurso | Token del coordinador |
|---|---:|---:|---:|---|
| Antes de detenerlo | 88 | 88 | 88 | 89 |
| Durante la caída | 92 | 92 | 92 | No disponible |
| Tras el reinicio | 92 | 92 | 92 | 93 |

Las diferencias entre las dos primeras capturas corresponden al progreso observado entre la consulta inicial y la interrupción efectiva, no a permisos nuevos comprobados durante la caída. Los workers registraron que el coordinador no respondía y reintentaron. Al volver, la secuencia se recuperó y se concedió el token 93, superior a los anteriores.

La corrida no finalizó por cierres de conexión al recurso después del período de espera, por lo que no se midieron los 300 incrementos ni se obtuvo la duración final consolidada de recuperación. El contador no se reinició al caer el coordinador. Si la secuencia se reiniciara en 1, un recurso que ya vio tokens mayores rechazaría los nuevos permisos.

Fuentes: `c5-antes-caida.json`, `c5-durante-caida.json`, `c5-reinicio.json`, `c5.logs.txt`.

Las tres corridas incompletas presentan el mismo tipo de error después de períodos de inactividad. El comportamiento es compatible con el cierre de conexiones Pyro inactivas. Se requiere renovar las conexiones al recurso y repetir las corridas para validar las hipótesis sin confundir un fallo de comunicación con el rechazo de la cerca.

## Paso 4 — Elección de líder (Bully)

| Evento | Líder observado | Tiempo hasta observarlo |
|---|---:|---:|
| Arranque | 3 | 0,72 s |
| Caída de nodo3 | 2 | 1,18 s |
| Regreso de nodo3 | 3 | 2,07 s |
| Caída de nodo3 y nodo2 | 1 | 27,62 s |
| Recuperación del directorio | 1 | 1,61 s |

El nodo de mayor ID disponible asumió el liderazgo. En el cliente se observó una ventana de 19,0 s sin líder tras la caída de los nodos 3 y 2, y otra de 6,0 s durante la caída del servidor de nombres. Son tiempos registrados desde el primer fallo detectado hasta la siguiente respuesta; no equivalen al tiempo desde la orden de detener los servicios.

Sin el servidor de nombres, la resolución nueva falló con `Failed to locate the nameserver`, pero el cliente con URI conocida recibió «nodo1 (líder) atendió el pedido directo». Al volver el directorio, nodo1 se registró de nuevo y el cliente recuperó sus respuestas.

La comprobación textual del caso figura como FALLO, porque los registros mostraron caracteres acentuados alterados (por ejemplo, «SIN L├ìDER»). Los JSON, el CSV y el registro del cliente sí respaldan el cambio de líder y la recuperación. Es necesario repetir la comprobación con una codificación coherente.

Fuentes: `lider.csv`, `cliente_lider.txt`, `lider.logs.txt`, `sin-nombres.json`, `uri-conocida.json`, `vuelve-nombres-lider.json`.

## Paso 5 — Integración en RepoSync

Se escogió exclusión mutua centralizada por repositorio/rama. Push, creación de rama y publicación diferida pasan por un mecanismo común de coordinación. El token persistente y la comprobación de base protegen la actualización de HEAD; la deduplicación evita repetir los efectos de una misma solicitud.

### Resultados del proyecto

| Caso | Resultado registrado | Observación |
|---|---|---|
| 07 Arranque | OK | Dos réplicas REST, dos workers, objetos registrados. |
| 08 REST/gRPC | OK | HEAD 1 y mismo resultado para un ID repetido; rama creada. |
| 09 Objetos por referencia | FALLO textual | HEAD 2 al confirmar; cancelación y referencias liberadas. El Validador registró la llamada remota. |
| 10 Concurrencia | OK | Cliente-b avanzó a HEAD 3; cliente-a recibió conflicto. |
| 11 Token de cerca | FALLO | ConnectionClosedError antes de obtener el segundo permiso; no se confirmó TOKEN_OBSOLETO. |
| 12 Caída de coordinación | OK | Lectura disponible, escritura temporalmente rechazada, token 10 → 11 y HEAD 4 al recuperar. |
| 13 Caída del Validador | OK | HEAD intacto durante la falla; HEAD 5 al recuperar. |
| 14 Dos workers | OK | cola16a y cola16b se completaron en workers distintos (HEAD 6 y 7). |
| 15 Reentrega | OK | falla16 persistida en HEAD 8 y reentregada al otro worker; resultado duplicado sin otra revisión. |
| 16 Transacciones | OK | 2PC confirmada y Saga aplicada; dos efectos activos coincidentes, sin bloqueos. |
| 17 Reinicio de nombres | OK | Registro recuperado y push en HEAD 9. |

La comprobación de la validación remota del caso 09 falló textualmente por caracteres acentuados alterados. El registro de validador-1 incluye el mensaje «cambio remoto: contenido» y el cliente obtuvo HEAD 2. Las referencias confirmada y cancelada dejaron de ser accesibles.

Falla elegida para la Evaluación 6: detener el servicio de coordinación, verificar que HEAD se puede consultar y que no cambia ante una escritura rechazada, recuperar el servicio, comprobar que los tokens siguen creciendo y reintentar el push. Esta secuencia quedó comprobada.

La prueba específica del escritor retrasado requiere repetirse con reconexión Pyro. No se presenta el mecanismo de cerca como validado de extremo a extremo en Docker.

## Conclusión

El registro consolidado presenta **11 OK y 6 FALLO de 17 casos**. Los casos 06 y 09 tienen evidencia funcional favorable pese a errores de comprobación textual; los casos 03, 04, 05 y 11 quedaron incompletos. Se conservan todas las mediciones observadas sin asignar resultados a corridas inconclusas. La integración funcional y la recuperación del coordinador están respaldadas por los registros, pero todavía debe completarse la prueba de la cerca distribuida.

Fuentes adicionales: `resumen.csv`, `pruebas.txt`, `objetos-proyecto.logs.txt`, `competencia.json`, `coord-proyecto-antes.json`, `coord-proyecto-despues.json`, `proyecto.logs.txt`, `transacciones-proyecto.json`.
