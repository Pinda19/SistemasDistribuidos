"""Objetos remotos de RepoSync. CambioEnCurso se devuelve por referencia."""
import threading
import uuid
import Pyro5.api
import dominio
import operaciones

def ejecutar(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except dominio.ErrorDominio as e:
        # RuntimeError tiene una representación segura en el serializador Pyro.
        raise RuntimeError(str(e)) from e

@Pyro5.api.expose
class Repositorio:
    def clonar(self, repo, rama):
        return ejecutar(dominio.clonar, repo, rama)
    def historial(self, repo, rama):
        return ejecutar(dominio.historial, repo, rama)
    def rama(self, uid, repo, nueva, origen="main"):
        return ejecutar(operaciones.modificar, "RAMA", uid, repo, nueva, origen=origen)
    def push(self, uid, repo, rama, base, mensaje):
        return ejecutar(operaciones.modificar, "PUSH", uid, repo, rama, mensaje, base)
    def cerca(self, repo, rama):
        return dominio.estado_cerca(repo, rama)
    def publicar_con_permiso(self, uid, repo, rama, mensaje, token):
        """Operación interna para reproducir un escritor atrasado en el laboratorio."""
        ejecutar(operaciones.validar_remoto, repo, rama, mensaje)
        return ejecutar(dominio.modificar, "PUBLICAR_AUTO", uid, repo, rama, mensaje, token=token)
    def abrir_cambio(self, repo, rama):
        base = self.clonar(repo, rama)["head"]
        cambio = CambioEnCurso(repo, rama, base)
        self._pyroDaemon.register(cambio)
        print(f"[repositorio] abre cambio id={cambio.uid} base={base}", flush=True)
        return cambio

@Pyro5.api.expose
class CambioEnCurso:
    def __init__(self, repo, rama, base):
        self.repo, self.rama, self.base = repo, rama, base
        self.uid = uuid.uuid4().hex
        self._partes = []
        self._lock = threading.Lock()
        self._cerrado = False
    def _vigente(self):
        if self._cerrado:
            raise RuntimeError("CAMBIO_CERRADO")
    def agregar(self, texto):
        with self._lock:
            self._vigente()
            if not isinstance(texto, str) or not texto.strip():
                raise ValueError("texto inválido")
            self._partes.append(texto)
            return len(self._partes)
    def ver(self):
        with self._lock:
            self._vigente()
            return {"id": self.uid, "base": self.base, "partes": list(self._partes)}
    def _cerrar(self):
        self._cerrado = True
        self._pyroDaemon.unregister(self)
        print(f"[repositorio] cierra cambio id={self.uid}", flush=True)
    def confirmar(self, mensaje):
        with self._lock:
            self._vigente()
            texto = mensaje + (": " + " | ".join(self._partes) if self._partes else "")
            r = ejecutar(operaciones.modificar, "PUSH", self.uid, self.repo, self.rama, texto, self.base)
            self._cerrar()
            return r
    def cancelar(self):
        with self._lock:
            self._vigente()
            self._cerrar()
            return True
