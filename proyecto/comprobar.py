"""Cliente de pruebas de la coordinación integrada; se ejecuta en la red Docker."""
import argparse
import json
import time
import uuid
import Pyro5.errors
import Pyro5.api
from nombres_pyro import proxy, HOST, PORT, nombre

def imprimir(d):
    print(json.dumps(d, ensure_ascii=True), flush=True)

def estado():
    with proxy("coordinador") as c:
        imprimir(c.estado())

def nombres():
    with Pyro5.api.locate_ns(host=HOST, port=PORT) as s:
        lista = {n: str(s.lookup(n)) for n in (nombre(x) for x in ("coordinador", "repositorio", "validador"))}
    imprimir(lista)

def ciclo():
    with proxy("repositorio") as r:
        a = r.abrir_cambio("proyecto", "main")
        assert isinstance(a, Pyro5.api.Proxy), "se esperaba referencia remota"
        b = r.abrir_cambio("proyecto", "main")
        assert a._pyroUri != b._pyroUri
        assert a.agregar("contenido") == 1
        assert a.ver()["partes"] == ["contenido"] and b.ver()["partes"] == []
        resultado = a.confirmar("cambio remoto")
        try:
            a.ver()
        except Pyro5.errors.PyroError as e:
            print("Referencia confirmada ya no disponible:", e)
        else:
            raise AssertionError("referencia confirmada sigue viva")
        try:
            b.confirmar("cambio antiguo")
        except RuntimeError as e:
            assert "CONFLICTO" in str(e), str(e)
        else:
            raise AssertionError("base vieja aceptada")
        assert b.cancelar()
        try:
            b.ver()
        except Pyro5.errors.PyroError as e:
            print("Referencia cancelada ya no disponible:", e)
        else:
            raise AssertionError("referencia cancelada sigue viva")
        imprimir({"uri_confirmada": str(a._pyroUri), "uri_cancelada": str(b._pyroUri), "resultado": resultado})
        a._pyroRelease()
        b._pyroRelease()

def competir(uid, base, inicio):
    if inicio:
        time.sleep(max(0, inicio-time.time()))
    with proxy("repositorio") as r:
        for _ in range(15):
            try:
                resultado = r.push(uid, "proyecto", "main", base, uid)
                imprimir({"id": uid, "resultado": "ACEPTADO", "head": resultado["head"]})
                return
            except RuntimeError as e:
                if "CONFLICTO" in str(e):
                    imprimir({"id": uid, "resultado": "CONFLICTO", "detalle": str(e)})
                    return
                if "COORDINADOR_OCUPADO" not in str(e):
                    raise
                time.sleep(.15)
    raise RuntimeError("no se obtuvo permiso")

def cerca():
    recurso = "proyecto/main"
    viejo, nuevo = uuid.uuid4().hex, uuid.uuid4().hex
    with proxy("coordinador") as c, proxy("repositorio") as r:
        inicial = r.clonar("proyecto", "main")["head"]
        t1 = c.pedir(recurso, viejo)
        assert t1 > 0
        assert c.pedir(recurso, nuevo, .1) == 0, "dos dueños en la misma rama"
        otro = c.pedir("proyecto/otra", nuevo)
        assert otro > t1, "otra rama debe poder avanzar en paralelo"
        assert c.liberar("proyecto/otra", nuevo, otro)
        time.sleep(c.estado()["arriendo"] + .3)
        t2 = c.pedir(recurso, nuevo)
        assert t2 > t1
        escrito = r.publicar_con_permiso("cerca-nuevo", "proyecto", "main", "permiso nuevo", t2)
        try:
            r.publicar_con_permiso("cerca-viejo", "proyecto", "main", "escritor atrasado", t1)
        except RuntimeError as e:
            assert "TOKEN_OBSOLETO" in str(e), str(e)
            print("RECHAZADO:", e)
        else:
            raise AssertionError("token antiguo aceptado")
        assert not c.liberar(recurso, viejo, t1)
        assert r.clonar("proyecto", "main")["head"] == escrito["head"]
        assert r.cerca("proyecto", "main") == t2
        assert c.liberar(recurso, nuevo, t2)
        imprimir({"head_inicial": inicial, "head_final": escrito["head"], "token_viejo": t1,
                  "token_nuevo": t2, "rechazo": "TOKEN_OBSOLETO", "estado": c.estado()})

def main():
    p = argparse.ArgumentParser()
    p.add_argument("caso", choices=["estado","nombres","ciclo","competir","cerca"])
    p.add_argument("--id")
    p.add_argument("--base",type=int)
    p.add_argument("--inicio",type=float)
    a = p.parse_args()
    if a.caso == "competir":
        competir(a.id, a.base, a.inicio)
    else:
        globals()[a.caso]()

if __name__ == "__main__":
    main()
