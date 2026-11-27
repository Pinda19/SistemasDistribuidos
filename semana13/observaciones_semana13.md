# Observaciones Semana 13 — RepoSync

Fecha de ejecución: 27-11-2026. Entorno: Windows, PowerShell y Docker Desktop. CPU asignadas a Docker: no incluidas en el archivo de evidencias; comprobar con `docker info --format '{{.NCPU}}'` (si la configuración no ha cambiado). Evidencias: `evidencias/20261127_124816_dc4eb9/`.

## Paso 2. Persistencia

Con el procesador apagado se publicaron 20 mensajes `PUBLICAR_AUTO`. Antes y después del reinicio de RabbitMQ se observaron 20 Ready, 0 Unacked y 0 consumidores. Después se procesaron los 20 mensajes y el historial remoto registró 20 revisiones nuevas (1–20, además de la revisión inicial 0). Las condiciones fueron cola durable y mensajes persistentes (`delivery_mode=2`); se utilizaron confirmaciones de publicación y un volumen para los datos del broker.

## Paso 3. Reentrega y confirmaciones

- ACK manual: se eliminó la réplica `9053dd` durante el procesamiento del mensaje 3. El procesador `f8c5b7` recibió el mismo UID con la marca `REENTREGADO` y terminó la operación. Se completaron las 12 operaciones, revisiones 21–32. Semántica at-least-once: puede existir más de una entrega.
- ACK automático: se eliminó `e80202` mientras procesaba el mensaje 1. Terminaron 8 de 12 operaciones (revisiones 33–40); se perdieron los mensajes 1, 4, 7 y 10. La cola quedó con 0 Ready, 0 Unacked y 2 consumidores. Con auto_ack no se limita la entrega mediante prefetch; los mensajes ya entregados y considerados confirmados no se reencolan al morir la réplica. Semántica at-most-once en este experimento.

## Integración con RepoSync

El UID de deduplicación se publicó dos veces; ambos procesadores devolvieron la revisión 41 y la segunda respuesta indicó `duplicado=True`. Dos validaciones remotas de dicha revisión devolvieron `valido=true`. Una operación inexistente se descartó como mensaje venenoso. El estado y la deduplicación viven en RAM del servidor Pyro5; no se verificó su supervivencia a un reinicio del servidor.

## Pasos 4 y 5. Master-worker y speedup

N=5.000.000 (intervalo [2,N)), 40 trozos; una corrida por configuración. Todas devolvieron 348.513 primos y `ok=True`.

| Workers | T(p) s | S(p) | E(p) | Karp-Flatt |
|---:|---:|---:|---:|---:|
| 1 | 75,975 | 1,00 | 1,00 | — |
| 2 | 40,209 | 1,89 | 0,94 | 0,058 |
| 3 | 41,844 | 1,82 | 0,61 | 0,326 |
| 4 | 30,814 | 2,47 | 0,62 | 0,207 |

[Gráfico de speedup](mediciones/speedup.svg). La mejora se interrumpe en 3 workers, pero se recupera en 4. No se observa una meseta definitiva. La coincidencia con el número de CPU de Docker queda pendiente de comprobar; no se puede atribuir el cambio a saturación de CPU sin ese dato y más mediciones.
