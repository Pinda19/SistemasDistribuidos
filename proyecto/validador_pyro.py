import os
import threading
import Pyro5.api
import dominio
import participante
from nombres_pyro import publicar

@Pyro5.api.expose
class Validador:
    def validar(self, repo, rama, mensaje):
        try:
            dominio.validar_textos(repo, rama, mensaje)
            print(f"[validador] validación remota {repo}/{rama} OK mensaje={mensaje}", flush=True)
            return {"ok": True}
        except dominio.ErrorDominio as e:
            return {"ok": False, "error": str(e)}

if __name__ == "__main__":
    participante.iniciar_hilo("validador", int(os.getenv("PARTICIPANTE_PORT", "8090")))
    daemon = publicar(Validador(), "validador")
    threading.Event().wait()
