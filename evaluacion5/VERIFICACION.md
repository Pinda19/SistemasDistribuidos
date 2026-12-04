# Verificación de preparación — 04-12-2026

Se ejecutó el código de esta entrega con procesos separados de Nginx **1.28.0**, dos FastAPI **0.141.1** sobre Uvicorn **0.52.1**, gRPC Python **1.78.0** y RabbitMQ real **4.0.5** con Pika **1.3.2**. El intérprete de preparación fue Python 3.12. No se usó un broker simulado.

La validación se realizó en Linux, **sin Docker disponible en ese entorno**. Para comunicar los procesos locales se sustituyeron nombres DNS y puertos del Compose por direcciones de loopback; no se probó aquí el DNS integrado de Docker ni la descarga/construcción de sus imágenes. El Compose se validó con `docker-compose config -q`, versión 5.8.1, sin errores. Los stubs se generaron con `grpcio-tools 1.78.0` y se verificó la sintaxis de los módulos.

Las pruebas de falla usaron preparación de worker de 0,4 segundos y ventanas específicas más largas para matarlo durante el procesamiento o antes del ACK. Para comprobar los límites de espera se usaron deadline gRPC de 0,6 segundos y límite AMQP de 2 segundos. La configuración de presentación utiliza respectivamente **8, 1,5 y 4 segundos**. Los límites de prueba no se presentan como una medición de la configuración de Docker Desktop.

| Comprobación | Resultado observado |
|---|---|
| Cliente HTTP → Nginx → dos APIs → gRPC | HEAD inicial 0 y respuestas de ambas réplicas. |
| Escritura y conflicto | Primera publicación HEAD 1; base antigua con otro ID: HTTP 409. |
| Repetición y contenido | Mismo ID y contenido: HEAD 1 y duplicado; mismo ID con otro contenido: 409. |
| Reinicio gRPC | Se conservó HEAD 1 y el resultado deduplicado. |
| Publicación asíncrona | HTTP 202, estado pendiente y mensaje inspeccionado con `delivery_mode=2`. |
| Worker y duplicado de cola | Se obtuvo completada, HEAD 2; una segunda entrega del mismo ID no avanzó HEAD. |
| SIGKILL del worker antes de ejecutar | Se observó reentrega y la tarea terminó con HEAD 3. |
| SIGKILL después de persistir, antes del ACK | Se reiniciaron worker y gRPC; la reentrega devolvió el mismo HEAD 4, sin duplicar. |
| SIGKILL de una API | Nginx respondió consultas mediante la API restante. |
| gRPC muerto y congelado | Muerto: HTTP 503; congelado: HTTP 504 en unos 0,61 s con deadline de prueba 0,6 s. |
| Reinicio de RabbitMQ | Un mensaje confirmado sobrevivió SIGKILL y recuperación del mismo almacenamiento; las consultas síncronas continuaron. Un envío fallido se recuperó al repetir el mismo ID. |
| RabbitMQ congelado | La nueva publicación respondió HTTP 503 en unos 2,01 s con límite de prueba 2 s; no quedó esperando indefinidamente. |

Se verificó además un historial de cuatro publicaciones más la revisión inicial, sin duplicados tras las fallas. La base utilizada para preparar estas comprobaciones no se incluye en la entrega: el volumen nuevo de Docker empieza con la revisión 0.

## Comprobación final en Windows

Antes de presentar, desde `evaluacion5`:

```powershell
docker compose up -d --build --wait
docker compose run --rm --no-deps cliente consulta
docker compose run --rm --no-deps cliente publicar comprobacion-1 cambio_de_prueba
```

Esperar unos 10 segundos y ejecutar:

```powershell
docker compose run --rm --no-deps cliente tarea comprobacion-1
```

Debe devolver `COMPLETADA`. Las caídas con `docker compose kill` y la recuperación se muestran siguiendo README y GUION. El arranque en Docker Desktop y los resultados de esa ejecución deben verificarse en el equipo del integrante; no se dan por realizados en este registro.
