"""evento.py, publica un evento del dominio del equipo en el topic exchange.

Uso (desde la carpeta semana14)
    docker compose run --rm evento reposync.push.main 5
    docker compose run --rm evento --n 5 reposync.rama.desarrollo 1

La clave de ruteo tiene tres palabras, <dominio>.<operacion>.<objeto>.
El evento viaja como JSON
    {"id": 1, "clave": "reposync.push.main", "datos": ["5"], "origen": "a1b2c3", "t": 1732...}

Si ninguna cola esta enlazada con una clave que calce, el broker descarta el
evento. Este script lo detecta (publicacion obligatoria con confirmacion) y lo
avisa, para que se vea que en pub/sub "nadie escuchando" significa "se pierde".

Variables de entorno
    EXCHANGE     nombre del exchange (por defecto eventos)
    PERSISTENTE  1 publica mensajes persistentes, 0 transientes (por defecto 1)
"""
import argparse
import os
import time
import uuid

import pika

from cola import conectar, env_bool, log, nombre_nodo
from topico import declarar_exchange, publicar_topico

# Publica avisos de laboratorio; este script no ejecuta PUSH ni altera el dominio.
EXCHANGE = os.environ.get("EXCHANGE", "eventos")


def main():
    p = argparse.ArgumentParser(description="Publica eventos en un topic exchange")
    p.add_argument("--n", type=int, default=1, help="cuantas veces repetir el evento")
    p.add_argument("clave", help="clave de ruteo, por ejemplo reposync.push.main")
    p.add_argument("datos", nargs="*", help="datos del evento")
    a = p.parse_args()

    if a.n < 1:
        p.error("--n debe ser mayor que cero")
    if len(a.clave.split(".")) != 3 or any(not palabra for palabra in a.clave.split(".")):
        p.error("La clave debe tener tres palabras: reposync.operacion.rama")

    persistente = env_bool("PERSISTENTE", "1")
    conexion = conectar()
    canal = conexion.channel()
    declarar_exchange(canal, EXCHANGE)
    canal.confirm_delivery()  # el broker confirma cada publicacion

    entregados = descartados = 0
    for i in range(1, a.n + 1):
        evento = {"uid": uuid.uuid4().hex, "id": i, "clave": a.clave, "datos": a.datos, "origen": nombre_nodo(), "t": time.time()}
        try:
            publicar_topico(canal, EXCHANGE, a.clave, evento, persistente=persistente, obligatorio=True)
            entregados += 1
            log(f"publicado id={i} clave={a.clave} datos={a.datos}")
        except pika.exceptions.UnroutableError:
            descartados += 1
            log(f"id={i} clave={a.clave} -> NADIE estaba suscrito a esa clave, el broker descarto el evento")

    conexion.close()
    log(f"listo, {entregados} enrutado(s) desde el exchange '{EXCHANGE}', {descartados} descartado(s) por no tener suscriptores")


if __name__ == "__main__":
    main()
