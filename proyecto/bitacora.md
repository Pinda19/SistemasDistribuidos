# Bitácora del proyecto integrador

## Entrada 1 — Semana 12 — Preparación del 20-11-2026

**Integrante:** Thomas Pinda. Entrada preparada a partir de la adaptación del
proyecto; no se atribuye asistencia ni aprobación docente del 13-11.

**Decisiones:** conservar el dominio RepoSync de semana11 sin cambios y exponer
Repositorio como entrada; CambioEnCurso representa autor, base y rutas mediante
una referencia remota. El proyecto integrador añadirá Validador en otro nodo.

**Motivos:** mantener las reglas de conflicto ya estudiadas y separar negocio de
transporte. Usar el inventario genérico no representaría el tema asignado.
La devolución de diccionarios basta para consultas, pero una referencia remota
permite estudiar vida y pérdida de un cambio temporal.

**Trabajo preparado:** objetos, cliente, servidor, Compose, pruebas automáticas,
observaciones de los cinco pasos y propuesta de alcance. Se validaron Pyro5,
referencias, modos y fallos entre procesos locales separados. El dominio se
comparó byte por byte con el de semana11.

**Validación recibida:** el 20-11-2026 se ejecutó pruebas.ps1 en Windows con
Docker Desktop. El registro concluye con PRUEBAS TERMINADAS; los cuatro bloques
de aserciones remotas terminaron en OK. Se comprobaron las tres situaciones
de falla del paso 5 y el re-registro periódico. Se incorporaron las salidas a
observaciones.md y se completó calidad.md.

**Problemas:** el entorno de preparación no dispone de Docker ni PowerShell.
La validación entre contenedores se realizó en el equipo del estudiante. Se contempló que la primera llamada de una conexión cortada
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
master-worker y speedup están automatizadas en `semana13/pruebas.ps1`.
La ejecución real en Docker Desktop y los resultados de las mediciones están
pendientes; no se registra ningún resultado experimental no observado.

## Entrada 3 — Semana 13 — Validación en Docker del 27-11-2026

Se recibieron las evidencias reales de `semana13/evidencias/20261127_124816_dc4eb9/` y las cuatro mediciones. Se comprobaron 20 mensajes persistentes tras reiniciar RabbitMQ; con ACK manual se completaron 12/12 operaciones, incluyendo el mensaje 3 reentregado de `9053dd` a `f8c5b7`. Con ACK automático se completaron 8/12 y se perdieron cuatro. El UID repetido no creó una segunda revisión (41), las dos validaciones de esa revisión fueron correctas y se descartó una operación inexistente.

Master-worker devolvió 348.513 primos en todas las configuraciones: 75,975; 40,209; 41,844 y 30,814 segundos para 1, 2, 3 y 4 workers. Se generaron CSV y SVG. Se actualizó el análisis con evidencia y se dejó pendiente el experimento de 10 trozos y confirmar las CPU asignadas a Docker. No se afirma que el estado en RAM sobreviva al reinicio del servidor, ni que esté implementado el Validador independiente o la validación automática posterior al push.
