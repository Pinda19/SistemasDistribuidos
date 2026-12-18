"""Participantes de 2PC y saga para validar una revisión existente de RepoSync.

Repositorio: usa la misma SQLite del servicio gRPC. Validador: SQLite propia.
Ninguna operación toca los archivos de otro nodo. Locks lógicos durables por
repo/rama; protegen solicitudes de validación, no las revisiones inmutables.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dominio

ROL = os.getenv("ROL", "repositorio")
DB = os.getenv("VALIDADOR_DB", "/datos/validador.sqlite3")

class Rechazo(Exception):
    pass

def conectar(rol):
    if rol == "repositorio":
        return dominio.conectar()
    c = sqlite3.connect(DB, timeout=5)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA synchronous=FULL")
    return c

def iniciar(rol):
    if rol == "repositorio":
        dominio.iniciar()
    else:
        Path(DB).parent.mkdir(parents=True, exist_ok=True)
    c = conectar(rol)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
            CREATE TABLE IF NOT EXISTS validacion_tx (
              id TEXT PRIMARY KEY, modo TEXT NOT NULL, datos TEXT NOT NULL,
              estado TEXT NOT NULL, motivo TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS validacion_locks (
              recurso TEXT PRIMARY KEY, id TEXT NOT NULL UNIQUE);
            CREATE TABLE IF NOT EXISTS validacion_efectos (
              id TEXT PRIMARY KEY, repo TEXT NOT NULL, rama TEXT NOT NULL,
              revision INTEGER NOT NULL, regla TEXT NOT NULL,
              estado TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS validacion_eventos (
              sec INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL,
              accion TEXT NOT NULL, UNIQUE(id,accion));
        """)
        c.commit()
    finally:
        c.close()

@contextmanager
def transaccion(rol):
    c = conectar(rol)
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

def validar_entrada(d):
    if not isinstance(d, dict) or set(d) != {"id", "modo", "repo", "rama", "revision", "regla"}:
        raise Rechazo("formato de transacción inválido")
    try:
        dominio.validar_id(d["id"])
        dominio.validar_textos(d["repo"], d["rama"])
    except (dominio.ErrorDominio, TypeError):
        raise Rechazo("identificador inválido") from None
    if d["modo"] not in ("2pc", "saga"):
        raise Rechazo("modo inválido")
    if type(d["revision"]) is not int or not 0 <= d["revision"] <= 9223372036854775807:
        raise Rechazo("revisión inválida")
    if not isinstance(d["regla"], str) or not 1 <= len(d["regla"]) <= 40:
        raise Rechazo("regla inválida")

def canon(d):
    return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def recurso(d):
    return d["repo"] + "/" + d["rama"]

def comprobar_recurso(c, rol, d):
    ocupado = c.execute("SELECT id FROM validacion_locks WHERE recurso=?", (recurso(d),)).fetchone()
    if ocupado and ocupado["id"] != d["id"]:
        raise Rechazo("RECURSO_BLOQUEADO por " + ocupado["id"])
    if rol == "repositorio":
        # Comprobar que la revisión pertenece al historial de la rama,
        # no solo que existe en otro historial del mismo repositorio.
        try:
            numero = dominio._head(c, d["repo"], d["rama"])
        except dominio.ErrorDominio as e:
            raise Rechazo(str(e)) from None
        while numero is not None:
            rev = c.execute("SELECT padre,mensaje FROM revisiones WHERE repo=? AND numero=?",
                            (d["repo"], numero)).fetchone()
            if rev is None:
                raise Rechazo("HISTORIAL_INCONSISTENTE")
            if numero == d["revision"]:
                if not rev["mensaje"].strip():
                    raise Rechazo("METADATOS_INVALIDOS")
                break
            numero = rev["padre"]
        else:
            raise Rechazo("REVISION_NO_PERTENECE_A_RAMA")
    elif d["regla"] != "metadatos":
        raise Rechazo("REGLA_NO_EXISTE: " + d["regla"])

def registrar(c, d, estado, motivo=""):
    c.execute("INSERT INTO validacion_tx(id,modo,datos,estado,motivo) VALUES(?,?,?,?,?) "
              "ON CONFLICT(id) DO UPDATE SET estado=excluded.estado,motivo=excluded.motivo",
              (d["id"], d["modo"], canon(d), estado, motivo))
    c.execute("INSERT OR IGNORE INTO validacion_eventos(id,accion) VALUES(?,?)", (d["id"], estado))

def efecto(c, d):
    c.execute("INSERT INTO validacion_efectos VALUES(?,?,?,?,?,?)",
              (d["id"], d["repo"], d["rama"], d["revision"], d["regla"], "ACTIVA"))

def atender(rol, accion, d):
    validar_entrada(d)
    ident = d["id"]
    if accion not in ({"preparar", "commit", "abort"} if d["modo"] == "2pc" else {"aplicar", "compensar"}):
        raise Rechazo("acción incompatible con modo")
    with transaccion(rol) as c:
        fila = c.execute("SELECT * FROM validacion_tx WHERE id=?", (ident,)).fetchone()
        estado = fila["estado"] if fila else None
        if fila and fila["datos"] != canon(d):
            raise Rechazo("ID_REUTILIZADO")
        def resp(ok=True, repetida=False, motivo=""):
            actual = c.execute("SELECT estado,motivo FROM validacion_tx WHERE id=?", (ident,)).fetchone()
            return {"ok": ok, "rol": rol, "id": ident,
                    "estado": actual["estado"] if actual else "INICIAL",
                    "repetida": repetida, "motivo": motivo or (actual["motivo"] if actual else "")}

        if accion == "preparar":
            if estado:
                return resp(estado in ("PREPARADA", "CONFIRMADA"), True)
            try:
                comprobar_recurso(c, rol, d)
            except Rechazo as e:
                registrar(c, d, "ABORTADA", str(e))
                return resp(False)
            c.execute("INSERT INTO validacion_locks VALUES(?,?)", (recurso(d), ident))
            registrar(c, d, "PREPARADA")
            return resp()
        if accion == "commit":
            if estado == "CONFIRMADA":
                return resp(repetida=True)
            if estado != "PREPARADA":
                raise Rechazo("COMMIT_SIN_PREPARAR")
            efecto(c, d)
            registrar(c, d, "CONFIRMADA")
            c.execute("DELETE FROM validacion_locks WHERE id=?", (ident,))
            return resp()
        if accion == "abort":
            if estado == "CONFIRMADA":
                raise Rechazo("NO_SE_PUEDE_ABORTAR_COMMIT")
            if estado == "ABORTADA":
                return resp(repetida=True)
            # Tombstone: abort aun cuando nunca llegó prepare.
            registrar(c, d, "ABORTADA")
            c.execute("DELETE FROM validacion_locks WHERE id=?", (ident,))
            return resp()
        if accion == "aplicar":
            if estado:
                return resp(estado == "APLICADA", True)
            try:
                comprobar_recurso(c, rol, d)
            except Rechazo as e:
                registrar(c, d, "RECHAZADA", str(e))
                return resp(False)
            efecto(c, d)
            registrar(c, d, "APLICADA")
            return resp()
        # Compensación siempre registrada; no borra efectos ni commits.
        if estado == "COMPENSADA":
            return resp(repetida=True)
        if estado != "APLICADA":
            raise Rechazo("COMPENSACION_SIN_APLICACION")
        c.execute("UPDATE validacion_efectos SET estado='COMPENSADA' WHERE id=?", (ident,))
        registrar(c, d, "COMPENSADA")
        return resp()

def observar(rol):
    c = conectar(rol)
    try:
        c.execute("BEGIN")
        datos = {}
        for nombre, tabla, orden in (
            ("transacciones", "validacion_tx", "id"),
            ("bloqueos", "validacion_locks", "recurso"),
            ("efectos", "validacion_efectos", "id"),
            ("eventos", "validacion_eventos", "sec"),
        ):
            datos[nombre] = [dict(f) for f in c.execute(f"SELECT * FROM {tabla} ORDER BY {orden}")]
        datos["activos"] = sum(x["estado"] == "ACTIVA" for x in datos["efectos"])
        datos["rol"] = rol
        return datos
    finally:
        c.close()

def servidor(rol, puerto):
    iniciar(rol)
    class Handler(BaseHTTPRequestHandler):
        def responder(self, codigo, datos):
            cuerpo = json.dumps(datos, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            if self.path == "/estado":
                self.responder(200, observar(rol))
            elif self.path == "/salud":
                self.responder(200, {"ok": True, "rol": rol})
            else:
                self.responder(404, {"error": "ruta desconocida"})

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 65536:
                    raise Rechazo("longitud inválida")
                datos = json.loads(self.rfile.read(n))
                if not self.path.startswith("/tx/"):
                    return self.responder(404, {"error": "ruta desconocida"})
                self.responder(200, atender(rol, self.path[4:], datos))
            except (Rechazo, ValueError, TypeError) as e:
                self.responder(409, {"error": str(e)})
            except sqlite3.Error as e:
                self.responder(503, {"error": "ALMACENAMIENTO_NO_DISPONIBLE", "detalle": str(e)})
        def log_message(self, fmt, *args):
            print(f"[{rol}] {fmt % args}", flush=True)
    return ThreadingHTTPServer(("0.0.0.0", puerto), Handler)

def iniciar_hilo(rol, puerto):
    http = servidor(rol, puerto)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    print(f"[{rol}] participante HTTP en {puerto}", flush=True)
    return http

if __name__ == "__main__":
    servidor(ROL, int(os.getenv("PARTICIPANTE_PORT", "8090"))).serve_forever()
