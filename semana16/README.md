# Semana 16 — Coordinación entre nodos

**Proyecto:** RepoSync | **Equipo:** Pinda | **Integrante:** Thomas Pinda.

Laboratorio 7: exclusión mutua centralizada, arriendos, tokens de cerca y elección Bully. La aplicación final actualizada se encuentra en la carpeta hermana `proyecto/`.

## Ejecutar todas las pruebas

Con Docker Desktop iniciado (contenedores Linux), desde PowerShell en esta carpeta:

```powershell
powershell -ExecutionPolicy Bypass -File .\pruebas.ps1
```

El script prueba el laboratorio y el proyecto integrador. Usa entornos Compose separados y puertos libres; no borra contenedores ni volúmenes de otras semanas. Cada corrida comienza con su propio contador y secuencia de permisos. Por defecto elimina solo sus contenedores y volúmenes al terminar, después de guardar los registros.

- `-SoloLaboratorio`: únicamente los pasos 1 a 4.
- `-SoloProyecto`: únicamente las pruebas del proyecto integrador.
- `-Conservar`: mantiene los entornos de prueba para inspeccionarlos; posteriormente deben limpiarse por su nombre de proyecto Compose.

Resultados en `evidencias/<fecha>/`: `resumen.csv` (aserciones), `contador.csv`, `lider.csv`, `observaciones_ejecucion.md`, `cliente_lider.txt`, estados JSON y logs completos. Una prueba fallida se registra como FALLO y el script termina con código 1; no se considera aprobada por el solo hecho de generar logs.

## Laboratorio manual

### Parte A

En `.env`, dejar `COMPOSE_PROFILES=exclusion`. Para cada corrida, cambiar las variables y comenzar con un entorno limpio de laboratorio.

```powershell
docker compose up -d --build
docker compose exec cliente python ver.py
docker compose logs coordinador recurso worker_1 worker_2 worker_3
```

Esperar a que terminen los tres workers. La configuración de cinco corridas está en `observaciones.md`. En el caso de caída, detener y reiniciar el coordinador durante la corrida larga. El token se conserva en el volumen `tokens`.

### Parte B

Detener el entorno anterior y cambiar `COMPOSE_PROFILES=lider` en `.env`.

```powershell
docker compose up -d --build
docker compose exec cliente python cliente_lider.py
docker compose logs nodo1 nodo2 nodo3
```

En otra consola, detener `nodo3`, observar el nuevo líder y volver a iniciarlo. Repetir con `nodo3` y `nodo2` detenidos. Detener `nombres` para ver la falla de resolución de clientes y reiniciarlo para ver el registro recuperado.

`demo/` conserva las demostraciones complementarias de Lamport y etcd entregadas con la materia. El demo de etcd no es un requisito del laboratorio ni se usa como coordinador de RepoSync.

## Estado

Validación realizada en Docker Desktop el 18-12-2026. El registro consolidado presenta 11 casos OK y 6 FALLO. Se obtuvieron 60/60 incrementos con exclusión y 28/60 sin exclusión. Los registros respaldan la elección Bully y la validación remota de RepoSync, aunque dos comprobaciones textuales fallaron por problemas de codificación.

Quedaron pendientes las corridas de congelamiento y caída del coordinador (c3, c4, c5) y la comprobación del rechazo de un token antiguo en RepoSync, por cierres de conexión Pyro. Consultar las observaciones y la bitácora de esta semana para los resultados y los pasos pendientes.
