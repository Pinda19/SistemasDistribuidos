"""Exclusión mutua centralizada por rama. Un único coordinador activo."""
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from pathlib import Path

class CoordinadorRamas:
    def __init__(self, archivo, arriendo=3.0):
        self.arriendo = float(arriendo)
        if self.arriendo <= 0:
            raise ValueError("arriendo inválido")
        Path(archivo).parent.mkdir(parents=True, exist_ok=True)
        self.archivo = archivo
        self.cv = threading.Condition()
        self.filas = defaultdict(deque)
        self.duenos = {}
        self.concedidos = self.vencidos = 0
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS secuencia(id INTEGER PRIMARY KEY CHECK(id=1), token INTEGER NOT NULL)")
            c.execute("INSERT OR IGNORE INTO secuencia VALUES(1,0)")
            self.token = c.execute("SELECT token FROM secuencia").fetchone()[0]
        # En un reinicio, damos tiempo a que expiren los permisos anteriores.
        self.disponible = time.monotonic() + (self.arriendo if self.token else 0)

    @contextmanager
    def _db(self):
        c = sqlite3.connect(self.archivo)
        try:
            c.execute("PRAGMA synchronous=FULL")
            with c:
                yield c
        finally:
            c.close()

    def _expirar(self):
        ahora = time.monotonic()
        for recurso, (nodo, token, vence) in list(self.duenos.items()):
            if ahora >= vence:
                del self.duenos[recurso]
                self.vencidos += 1
                print(f"[coordinacion] VENCIDO {recurso} {nodo} token={token}", flush=True)
                self.cv.notify_all()

    def pedir(self, recurso, nodo, espera=0.5):
        limite = time.monotonic() + min(max(float(espera), 0), 15)
        peticion = object()
        with self.cv:
            fila = self.filas[recurso]
            fila.append(peticion)
            try:
                while True:
                    self._expirar()
                    ahora = time.monotonic()
                    if ahora >= self.disponible and recurso not in self.duenos and fila[0] is peticion:
                        with self._db() as c:
                            c.execute("BEGIN IMMEDIATE")
                            c.execute("UPDATE secuencia SET token=token+1 WHERE id=1")
                            token = c.execute("SELECT token FROM secuencia").fetchone()[0]
                        self.token = token
                        self.duenos[recurso] = (nodo, token, time.monotonic() + self.arriendo)
                        self.concedidos += 1
                        print(f"[coordinacion] CONCEDE {recurso} {nodo} token={token}", flush=True)
                        return token
                    if ahora >= limite:
                        return 0
                    self.cv.wait(min(limite-ahora, 0.05))
            finally:
                fila.remove(peticion)
                self.cv.notify_all()

    def liberar(self, recurso, nodo, token):
        with self.cv:
            self._expirar()
            actual = self.duenos.get(recurso)
            if actual and actual[:2] == (nodo, token):
                del self.duenos[recurso]
                self.cv.notify_all()
                print(f"[coordinacion] LIBERA {recurso} {nodo} token={token}", flush=True)
                return True
            print(f"[coordinacion] RECHAZA liberación {recurso} token={token}", flush=True)
            return False

    def estado(self):
        with self.cv:
            self._expirar()
            return {"token": self.token, "concedidos": self.concedidos, "vencidos": self.vencidos,
                    "arriendo": self.arriendo, "recuperando": time.monotonic() < self.disponible,
                    "duenos": {r: {"nodo": d[0],"token": d[1]} for r,d in self.duenos.items()},
                    "filas": {r: len(f) for r,f in self.filas.items() if f}}
