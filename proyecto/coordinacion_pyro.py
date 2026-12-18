import os
import threading
import Pyro5.api
from arriendos import CoordinadorRamas
from nombres_pyro import publicar

@Pyro5.api.expose
class Coordinacion:
    def __init__(self):
        self._core = CoordinadorRamas(os.getenv("DB_TOKEN", "/datos/tokens.sqlite3"),
                                     float(os.getenv("ARRIENDO", "3")))
    def pedir(self, recurso, nodo, espera=0.5):
        return self._core.pedir(recurso, nodo, espera)
    def liberar(self, recurso, nodo, token):
        return self._core.liberar(recurso, nodo, token)
    def estado(self):
        return self._core.estado()

if __name__ == "__main__":
    daemon = publicar(Coordinacion(), "coordinador")
    threading.Event().wait()
