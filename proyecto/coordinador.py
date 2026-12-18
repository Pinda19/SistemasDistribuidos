"""Orquestador de transacciones RepoSync. Bitácora durable y recuperación explícita."""
import argparse
import contextlib
import fcntl
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

DB = Path(os.getenv("COORDINADOR_DB", "/datos/coordinador.sqlite3"))
NODOS = {
    "repositorio": os.getenv("REPOSITORIO_URL", "http://grpc:8090"),
    "validador": os.getenv("VALIDADOR_URL", "http://validador:8090"),
}
TIMEOUT = float(os.getenv("TX_TIMEOUT", "2.5"))

def log(*args):
    print("[coordinador]", *args, flush=True)

def http(nodo, ruta, datos=None):
    req = urllib.request.Request(NODOS[nodo]+ruta,
        data=json.dumps(datos).encode() if datos is not None else None,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except (OSError, urllib.error.URLError, ValueError) as e:
        log(nodo, ruta, "sin confirmación:", str(e))
        return None

def abrir():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=5)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=FULL")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS operaciones(
          id TEXT PRIMARY KEY, datos TEXT NOT NULL, fase TEXT NOT NULL,
          decision TEXT, final INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS bitacora(
          sec INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, fase TEXT NOT NULL,
          detalle TEXT NOT NULL, fecha TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    return c

@contextlib.contextmanager
def exclusividad():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with open(str(DB)+".lock", "a") as f:
        # Evita dos instancias dirigiendo o recuperando simultáneamente una tx.
        # El sistema operativo libera el lock al morir el proceso/contenedor.
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)

def fase(c, ident, nombre, detalle="", decision=None, final=False):
    with c:
        c.execute("UPDATE operaciones SET fase=?,decision=COALESCE(?,decision),final=? WHERE id=?",
                  (nombre, decision, int(final), ident))
        c.execute("INSERT INTO bitacora(id,fase,detalle) VALUES(?,?,?)", (ident,nombre,detalle))
    log(ident, nombre, detalle)

def registrar(c, d):
    canon = json.dumps(d, sort_keys=True, ensure_ascii=False)
    fila = c.execute("SELECT * FROM operaciones WHERE id=?", (d["id"],)).fetchone()
    if fila:
        if fila["datos"] != canon:
            raise ValueError("ID_REUTILIZADO")
        return fila
    with c:
        c.execute("INSERT INTO operaciones(id,datos,fase) VALUES(?,?,?)", (d["id"],canon,"INICIADA"))
        c.execute("INSERT INTO bitacora(id,fase,detalle) VALUES(?,?,?)", (d["id"],"INICIADA",canon))
    return None

def esperar(seg, marca):
    if seg:
        log(marca, f"pausa {seg:g}s")
        time.sleep(seg)

def enviar(nodo, accion, d):
    r = http(nodo, "/tx/"+accion, d)
    log(nodo, accion, json.dumps(r,ensure_ascii=False))
    return r

def resolver_2pc(c,d,decision):
    accion = "commit" if decision == "COMMIT" else "abort"
    rs = [enviar(n, accion, d) for n in NODOS]
    esperado = "CONFIRMADA" if decision == "COMMIT" else "ABORTADA"
    ok = all(r and r["ok"] and r["estado"] == esperado for r in rs)
    fase(c,d["id"],esperado if ok else "DECISION_PENDIENTE", "todos acusaron" if ok else "reintentar recuperar",decision,ok)
    return ok

def dos_fases(c,d,pausa=0,pausa_decision=0,recuperando=False):
    ident = d["id"]
    fila = c.execute("SELECT * FROM operaciones WHERE id=?",(ident,)).fetchone()
    if fila["decision"]:
        return resolver_2pc(c,d,fila["decision"])
    if recuperando:
        # Ninguna decisión COMMIT durable: nunca se pudo enviar COMMIT.
        decision = "ABORT"
        fase(c,ident,"DECISION_DURABLE","recuperación sin decisión previa",decision)
        return resolver_2pc(c,d,decision)
    fase(c,ident,"FASE_1","solicitar votos")
    votos = [enviar(n,"preparar",d) for n in NODOS]
    todos = all(r and r["ok"] and r["estado"] == "PREPARADA" for r in votos)
    if todos:
        fase(c,ident,"TODOS_PREPARADOS","ambos sí; participantes en duda")
        esperar(pausa,"TODOS_PREPARADOS")
    decision = "COMMIT" if todos else "ABORT"
    fase(c,ident,"DECISION_DURABLE","fase 2; decisión persistida antes de enviar",decision)
    esperar(pausa_decision,"DECISION_DURABLE")
    return resolver_2pc(c,d,decision)

def saga(c,d,pausa=0):
    ident = d["id"]
    fila = c.execute("SELECT * FROM operaciones WHERE id=?",(ident,)).fetchone()
    actual = fila["fase"]
    # Se persiste qué se intenta ANTES de enviar; los pasos son idempotentes.
    if actual in ("INICIADA","SAGA_T1"):
        fase(c,ident,"SAGA_T1","registrar solicitud en repositorio")
        r = enviar("repositorio","aplicar",d)
        if r is None:
            return False
        if not r["ok"]:
            fase(c,ident,"RECHAZADA",r["motivo"],"ABORT",True)
            return True
        fase(c,ident,"SAGA_T2","T1 aplicado; ahora validar")
        esperar(pausa,"SAGA_T1_APLICADA")
        actual = "SAGA_T2"
    if actual == "SAGA_T2":
        r = enviar("validador","aplicar",d)
        if r is None:
            # Una respuesta perdida no prueba que T2 falló. Reintentar mismo ID.
            return False
        if r["ok"]:
            fase(c,ident,"COMPLETADA","validación registrada","COMMIT",True)
            return True
        fase(c,ident,"SAGA_COMPENSAR","rechazo explícito T2: "+r["motivo"])
        actual = "SAGA_COMPENSAR"
    if actual == "SAGA_COMPENSAR":
        r = enviar("repositorio","compensar",d)
        if r and r["ok"]:
            fase(c,ident,"COMPENSADA","compensación registrada (no se borra el historial)","ABORT",True)
            return True
        return False
    return False

def ejecutar(c,d,pausa=0,pausa_decision=0,recuperando=False):
    fila = c.execute("SELECT * FROM operaciones WHERE id=?",(d["id"],)).fetchone()
    if fila["final"]:
        log(d["id"],"ya finalizada",fila["fase"])
        return True
    if d["modo"] == "2pc":
        return dos_fases(c,d,pausa,pausa_decision,recuperando)
    return saga(c,d,pausa)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="accion", required=True)
    for modo in ("2pc","saga"):
        s = sub.add_parser(modo)
        s.add_argument("--id",required=True)
        s.add_argument("--repo",default="proyecto")
        s.add_argument("--rama",default="main")
        s.add_argument("--revision",type=int,required=True)
        s.add_argument("--regla",default="metadatos")
        s.add_argument("--pausa",type=float,default=0)
        s.add_argument("--pausa-decision",type=float,default=0)
    s = sub.add_parser("recuperar")
    s.add_argument("--id")
    sub.add_parser("estado")
    sub.add_parser("bitacora")
    s = sub.add_parser("reenviar",help="Repetir un mensaje final idempotente (demostración)")
    s.add_argument("--id",required=True)
    s.add_argument("--nodo",choices=list(NODOS),required=True)
    s.add_argument("--accion",dest="mensaje",choices=["commit","abort","aplicar","compensar"],required=True)
    a = p.parse_args()
    if a.accion in ("estado","bitacora"):
        with abrir() as c:
            tabla = "operaciones" if a.accion == "estado" else "bitacora"
            print(json.dumps([dict(x) for x in c.execute("SELECT * FROM "+tabla)],ensure_ascii=False,indent=2))
        return 0
    with exclusividad(), abrir() as c:
        if a.accion == "recuperar":
            filas = c.execute("SELECT * FROM operaciones WHERE final=0"+(" AND id=?" if a.id else ""),
                              (a.id,) if a.id else ()).fetchall()
            ok = True
            for f in filas:
                ok = ejecutar(c,json.loads(f["datos"]),recuperando=True) and ok
            log("recuperación",len(filas),"operaciones pendientes revisadas")
            return 0 if ok else 2
        if a.accion == "reenviar":
            f = c.execute("SELECT * FROM operaciones WHERE id=? AND final=1",(a.id,)).fetchone()
            if not f:
                p.error("transacción no finalizada")
            # Solo reenvíos coherentes con decisión y efecto previos.
            if f["fase"] == "CONFIRMADA":
                permitido = a.mensaje == "commit"
            elif f["fase"] == "ABORTADA":
                permitido = a.mensaje == "abort"
            elif f["fase"] == "COMPLETADA":
                permitido = a.mensaje == "aplicar"
            elif f["fase"] == "COMPENSADA":
                permitido = a.nodo == "repositorio" and a.mensaje == "compensar"
            else:
                permitido = False
            if not permitido:
                p.error("reenvío no coherente con la decisión final")
            r = enviar(a.nodo,a.mensaje,json.loads(f["datos"]))
            return 0 if r and r.get("ok") and r.get("repetida") else 2
        if a.pausa < 0 or a.pausa_decision < 0:
            p.error("pausa negativa")
        d = {"id":a.id,"modo":a.accion,"repo":a.repo,"rama":a.rama,"revision":a.revision,"regla":a.regla}
        import participante
        participante.validar_entrada(d)
        anterior = registrar(c,d)
        return 0 if ejecutar(c,d,a.pausa,a.pausa_decision,recuperando=anterior is not None) else 2

if __name__ == "__main__":
    raise SystemExit(main())
