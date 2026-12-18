# Bitácora — Semana 16: Coordinación entre nodos

**Integrante:** Thomas Pinda  
**Proyecto:** RepoSync — Dominio 04  
**Fecha:** 18-12-2026

## Desarrollo

El objetivo de esta semana fue estudiar cómo se coordinan nodos que comparten recursos y cómo se recuperan ante fallas. Se realizaron corridas con exclusión mutua centralizada, sin exclusión, con arriendo y token de cerca, y elección de líder mediante Bully.

En RepoSync se integró un coordinador que concede permisos por repositorio/rama. Las escrituras se protegen mediante arriendos y tokens persistentes, junto al control de base y la deduplicación por ID. El repositorio verifica el token dentro de la transacción que modifica HEAD. Las lecturas no necesitan permiso; las publicaciones asíncronas utilizan el mismo mecanismo de escritura.

Se añadió Pyro5 para resolver los objetos Repositorio, Validador y Coordinador por nombre. CambioEnCurso permite confirmar y cancelar una referencia remota. Se conserva el funcionamiento de REST/gRPC, balanceo de APIs, RabbitMQ, dos workers, 2PC, Saga y Transactional Outbox.

## Resultados de la jornada

Evidencias: `evidencias/20261218_120218_04860d/`.

| Escenario | Resultado observado |
|---|---|
| Exclusión mutua | 60/60 incrementos, cero vencimientos y cero rechazos. |
| Sin exclusión | 28/60 incrementos; se perdieron 32 actualizaciones. |
| Congelamiento sin cerca | Arriendo vencido; la conexión al recurso se cerró y la corrida no terminó. |
| Congelamiento con cerca | Arriendo vencido; no se alcanzó a comprobar el rechazo del token antiguo. |
| Caída del coordinador | Se recuperó la secuencia de tokens (93 después de reiniciar); la corrida de 300 incrementos no finalizó. |
| Bully | Líder 3 → 2 → 3 → 1; recuperación del directorio. Los registros respaldan la elección, aunque falló la comprobación textual. |

En el proyecto se comprobó el arranque de los servicios, el registro de objetos, el push idempotente, la creación y cierre de referencias remotas, el conflicto entre clientes concurrentes, la recuperación del coordinador y Validador, la reentrega de RabbitMQ sin duplicación y la coincidencia de efectos de 2PC y Saga. Al término, el push posterior al reinicio del directorio obtuvo HEAD 9.

El balance registrado fue **11/17 casos OK y 6/17 FALLO**. Dos de estos fallos corresponden a la lectura de mensajes acentuados en los registros (Bully y Validador), donde sí existe evidencia del comportamiento esperado. Cuatro escenarios quedaron incompletos por cierres de conexión Pyro: c3, c4, c5 y la prueba de cerca de RepoSync.

## Aprendizaje

Sin exclusión mutua, las operaciones sobre un mismo valor pueden sobrescribirse incluso cuando todas las escrituras fueron aceptadas. El arriendo permite recuperar un permiso cuyo dueño no responde; el token de cerca está destinado a impedir que un escritor atrasado modifique un recurso después de otro permiso más reciente.

La recuperación del coordinador exige persistencia de la secuencia. La caída de un directorio afecta la resolución de nombres, pero no necesariamente invalida direcciones previamente conocidas.

## Pendientes

Renovar las conexiones Pyro después de inactividad, repetir las tres corridas incompletas del laboratorio y la prueba de rechazo TOKEN_OBSOLETO, y corregir la interpretación de caracteres en los registros. Se mantienen los resultados obtenidos sin asignar valores finales a pruebas que no terminaron.
