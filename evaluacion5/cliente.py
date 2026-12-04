"""Cliente de presentación. Su único transporte es HTTP hacia Nginx."""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

p = argparse.ArgumentParser(description="Cliente HTTP RepoSync")
sub = p.add_subparsers(dest="accion", required=True)
for nombre in ("salud", "consulta", "historial"):
    sub.add_parser(nombre)
s = sub.add_parser("push")
s.add_argument("id")
s.add_argument("base", type=int)
s.add_argument("mensaje")
s = sub.add_parser("publicar")
s.add_argument("id")
s.add_argument("mensaje")
s = sub.add_parser("tarea")
s.add_argument("id")
s = sub.add_parser("rama")
s.add_argument("id")
s.add_argument("nueva")
s.add_argument("origen", nargs="?", default="main")
a = p.parse_args()
rama = "/repos/proyecto/ramas/main"
ruta = {"salud": "/salud", "consulta": rama, "historial": rama + "/historial"}.get(a.accion)
datos = None
if a.accion == "push":
    ruta, datos = rama + "/commits", {"id_solicitud": a.id, "base": a.base, "mensaje": a.mensaje}
elif a.accion == "publicar":
    ruta, datos = rama + "/publicaciones", {"id_solicitud": a.id, "mensaje": a.mensaje}
elif a.accion == "tarea":
    ruta = "/tareas/" + a.id
elif a.accion == "rama":
    ruta, datos = "/repos/proyecto/ramas", {"id_solicitud": a.id, "nueva": a.nueva, "origen": a.origen}
solicitud = urllib.request.Request(os.getenv("API_URL", "http://localhost:8085").rstrip("/") + ruta,
    data=json.dumps(datos).encode() if datos is not None else None,
    headers={"Content-Type": "application/json"})
inicio = time.perf_counter()
try:
    respuesta = urllib.request.urlopen(solicitud, timeout=12)
except urllib.error.HTTPError as e:
    respuesta = e
except urllib.error.URLError as e:
    print(json.dumps({"error": "PUERTA_HTTP_NO_DISPONIBLE", "detalle": str(e.reason)}))
    sys.exit(1)
with respuesta:
    print(f"HTTP {respuesta.status} | replica={respuesta.headers.get('X-Replica','?')} | {(time.perf_counter()-inicio)*1000:.1f} ms")
    cuerpo = respuesta.read().decode()
    try:
        print(json.dumps(json.loads(cuerpo), ensure_ascii=False, indent=2))
    except ValueError:
        print(cuerpo)
    sys.exit(0 if respuesta.status < 400 else 1)
