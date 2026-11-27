# RepoSync — Semana 13: colas de mensajes y master-worker

Proyecto derivado de la semana 12 real de RepoSync (equipo pinda). Se conservan
Pyro5, el directorio de nombres, Repositorio, CambioEnCurso y el cliente anterior.
RabbitMQ agrega comunicación asíncrona mediante AMQP; no reemplaza Pyro5.

## Ejecutar el laboratorio (Windows, PowerShell)

Desde esta carpeta, con Docker Desktop iniciado:

```powershell
powershell -ExecutionPolicy Bypass -File .\pruebas.ps1
```

Opcionalmente `-Repeticiones 2` para repetir las mediciones de 1 a 4 workers.
`-SoloMaster` omite las pruebas de colas. Para un experimento de granularidad,
tras la corrida base, ejecutar `-SoloMaster -Trozos 10` (mismo N, 10 en vez de
40 tareas); el script archiva CSV y SVG anteriores en la carpeta de evidencias
nueva. Conservar ambas series y compararlas sin mezclarlas.

El script crea una rama exclusiva para cada ejecución, elimina residuos de la
cola operaciones de este proyecto de laboratorio y provoca la caída de dos
contenedores procesador. No ejecutar mientras se estén usando esas colas para
otros trabajos. No elimina volúmenes ni modifica la semana 12. Puede tardar
varios minutos, especialmente las pruebas de caída y el cálculo de primos.
No hay resultados precargados. Si alguna aserción falla, revisar la carpeta de
evidencias de esa ejecución. El broker y el servidor quedan levantados; los
procesadores y workers se detienen. `docker compose down` detiene todo sin borrar
el volumen. `docker compose down -v` elimina también los mensajes persistidos.

Consola de RabbitMQ: http://localhost:15672, usuario `lab`, clave `lab` (solo
laboratorio, puerto publicado en loopback). Se usa una cuenta no guest para
permitir AMQP desde los otros contenedores. Si el puerto está ocupado, detener
el otro broker antes de arrancar este proyecto.

## Pruebas manuales

```powershell
docker compose --profile herramientas build
docker compose up -d --wait nombres servidor cliente rabbitmq
docker compose up -d --scale procesador=2 procesador
docker compose run --rm publicador PUBLICAR_AUTO proyecto main prueba
docker compose logs procesador
docker compose exec cliente python cliente_pyro.py historial proyecto main
```

Operaciones aceptadas por la cola `operaciones`:

| Operación | Argumentos |
|---|---|
| CLONAR | repo rama |
| RAMA | repo nueva origen |
| PUSH | repo rama base mensaje |
| HISTORIAL | repo rama |
| PUBLICAR_AUTO | repo rama mensaje |
| VALIDAR_REVISION | repo numero |
| CONSULTAR_VALIDACION | uid |

PUBLICAR_AUTO no requiere base; se usa para probar múltiples escrituras sin
conflictos de HEAD. PUSH mantiene el control de concurrencia de la semana 12.
Los resultados asíncronos aparecen en logs. Para validar una revisión existente:

```powershell
docker compose run --rm publicador --lote validacion-demo VALIDAR_REVISION proyecto 0
docker compose exec cliente python verificar_cola.py validacion validacion-demo:1
```

Consultar tras ver `terminado` en el log. Reutilizar `--lote` y los mismos
argumentos reproduce el mismo UID; no crea una segunda revisión. No reutilizar
UID con argumentos diferentes. Las operaciones desconocidas se descartan.

## Diseño y límites

El procesador llama a `Repositorio.ejecutar_cola` a través de Pyro5, nunca
importa el dominio para modificar su estado local. El servidor guarda UID y
resultado bajo un lock compartido; el ACK sucede después de la llamada remota.
La deduplicación protege frente a reintentos mientras vive ese servidor, no
frente a reinicios del servidor. El estado de RepoSync continúa en RAM tal como
estaba en semana 12. La validación comprueba metadatos de la revisión, no código
ni archivos reales. La tarea de validación se publica explícitamente; todavía
no existe publicación automática transaccional ni segundo nodo Validador, que
quedan para el proyecto integrador. AUTO_ACK=1 es únicamente una demostración
de pérdida. El valor normal es AUTO_ACK=0.

Master y worker usan dos colas separadas para contar primos: tareas_primos y
resultados_primos. Se esperan 348513 primos menores que 5000000. La criba local
verifica el resultado fuera de la medición. El CSV, SVG y observaciones se
completan al ejecutar en Docker. La interpretación del speedup y del experimento
requiere esos datos. No se inventaron mediciones.

El archivo `pruebas_semana12.ps1` es la prueba histórica del directorio y de
objetos Pyro5; ejecutarla solo si se desea repetir la semana anterior.
