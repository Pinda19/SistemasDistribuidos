"""Resolución de objetos por nombre lógico y registro tras caída del NS."""
import os
import threading
import time
import Pyro5.api
import Pyro5.errors
Pyro5.config.COMMTIMEOUT = 1.0
HOST = os.getenv("NS_HOST", "nombres")
PORT = int(os.getenv("NS_PORT", "9090"))
EQUIPO = os.getenv("EQUIPO", "pinda")

def nombre(obj):
    return f"sd.{EQUIPO}.{obj}"

def proxy(obj):
    p = Pyro5.api.Proxy(f"PYRONAME:{nombre(obj)}@{HOST}:{PORT}")
    p._pyroTimeout = 1.5
    return p

def publicar(obj, cual):
    daemon = Pyro5.api.Daemon(host=os.getenv("NODO_HOST", "127.0.0.1"))
    uri = daemon.register(obj)
    def registrar():
        registrado = False
        while True:
            try:
                with Pyro5.api.locate_ns(host=HOST, port=PORT) as ns:
                    try:
                        previa = ns.lookup(nombre(cual))
                    except Pyro5.errors.NamingError:
                        previa = None
                    if previa != uri:
                        ns.register(nombre(cual), uri)
                    if not registrado:
                        print(f"[nombres] {nombre(cual)} -> {uri}", flush=True)
                    registrado = True
            except (Pyro5.errors.PyroError, OSError):
                registrado = False
            time.sleep(1)
    threading.Thread(target=daemon.requestLoop, daemon=True).start()
    threading.Thread(target=registrar, daemon=True).start()
    return daemon
