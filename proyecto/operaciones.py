"""Ruta compartida por gRPC y objetos Pyro: validación remota y permiso por rama."""
import uuid
import Pyro5.errors
import dominio
from nombres_pyro import proxy

def validar_remoto(repo, rama, mensaje):
    try:
        with proxy("validador") as v:
            r = v.validar(repo, rama, mensaje)
    except (Pyro5.errors.PyroError, OSError) as e:
        raise dominio.ErrorDominio("VALIDADOR_NO_DISPONIBLE", str(e)) from e
    if not r["ok"]:
        raise dominio.ErrorDominio("FORMATO", r["error"])

def con_permiso(repo, rama, funcion):
    recurso = f"{repo}/{rama}"
    nodo = uuid.uuid4().hex
    try:
        with proxy("coordinador") as c:
            token = c.pedir(recurso, nodo, 0.5)
    except (Pyro5.errors.PyroError, OSError) as e:
        raise dominio.ErrorDominio("COORDINADOR_NO_DISPONIBLE", str(e)) from e
    if not token:
        raise dominio.ErrorDominio("COORDINADOR_OCUPADO")
    try:
        return funcion(token)
    finally:
        try:
            with proxy("coordinador") as c:
                c.liberar(recurso, nodo, token)
        except (Pyro5.errors.PyroError, OSError):
            print(f"[repositorio] no se pudo liberar token={token}; vence por arriendo", flush=True)

def modificar(operacion, uid, repo, rama, mensaje="", base=0, origen="main"):
    dominio.validar_textos(repo, rama, mensaje if operacion != "RAMA" else None)
    if operacion != "RAMA":
        validar_remoto(repo, rama, mensaje)
    return con_permiso(repo, rama, lambda token: dominio.modificar(operacion, uid, repo, rama, mensaje, base, origen, token=token))

def procesar(uid):
    t = dominio.consultar_tarea(uid)
    if t["estado"] != "PENDIENTE":
        return dict(t, duplicado=True)
    validar_remoto(t["repositorio"], t["rama"], t["mensaje"])
    return con_permiso(t["repositorio"], t["rama"], lambda token: dominio.procesar_tarea(uid, token=token))
