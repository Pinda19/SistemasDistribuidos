"""RepoSync: HEAD y revisión padre; estado y deduplicación en SQLite.

Evolución del dominio de semana11. Solo el servidor gRPC abre esta base.
Cada escritura confirma su efecto y su resultado por ID en la misma transacción.
"""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DATOS = os.getenv("BASE_DATOS", "/datos/reposync.sqlite3")
IDENTIFICADOR = re.compile(r"^[A-Za-z0-9_-]{1,30}$")
ID_SOLICITUD = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


class ErrorDominio(Exception):
    def __init__(self, codigo, detalle=""):
        self.codigo = codigo
        super().__init__(codigo + (": " + detalle if detalle else ""))


def validar_id(valor):
    if not isinstance(valor, str) or not ID_SOLICITUD.fullmatch(valor):
        raise ErrorDominio("FORMATO", "ID inválido")


def validar_textos(repo, rama, mensaje=None):
    if not isinstance(repo, str) or not isinstance(rama, str) or not IDENTIFICADOR.fullmatch(repo) or not IDENTIFICADOR.fullmatch(rama):
        raise ErrorDominio("FORMATO", "repositorio o rama inválidos")
    if mensaje is not None and (not isinstance(mensaje, str) or not mensaje.strip() or len(mensaje) > 200 or any(c in mensaje for c in "\r\n")):
        raise ErrorDominio("FORMATO", "mensaje inválido")


def conectar():
    c = sqlite3.connect(BASE_DATOS, timeout=1.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA synchronous=FULL")
    return c


def iniciar():
    Path(BASE_DATOS).parent.mkdir(parents=True, exist_ok=True)
    with conectar() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS revisiones (
          repo TEXT NOT NULL, numero INTEGER NOT NULL, padre INTEGER, mensaje TEXT NOT NULL,
          PRIMARY KEY(repo,numero));
        CREATE TABLE IF NOT EXISTS ramas (
          repo TEXT NOT NULL, nombre TEXT NOT NULL, head INTEGER NOT NULL,
          PRIMARY KEY(repo,nombre), FOREIGN KEY(repo,head) REFERENCES revisiones(repo,numero));
        CREATE TABLE IF NOT EXISTS cercas (
          repo TEXT NOT NULL, rama TEXT NOT NULL, ultimo_token INTEGER NOT NULL, PRIMARY KEY(repo,rama));
        CREATE TABLE IF NOT EXISTS solicitudes (
          id TEXT PRIMARY KEY, huella TEXT NOT NULL, respuesta TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tareas (
          id TEXT PRIMARY KEY, repo TEXT NOT NULL, rama TEXT NOT NULL, mensaje TEXT NOT NULL,
          estado TEXT NOT NULL, head INTEGER, error TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS outbox (
          id TEXT PRIMARY KEY REFERENCES tareas(id), enviado INTEGER NOT NULL DEFAULT 0);
        -- Migración segura de pendientes de la versión anterior.
        INSERT OR IGNORE INTO outbox(id) SELECT id FROM tareas WHERE estado='PENDIENTE';
        INSERT OR IGNORE INTO revisiones VALUES('proyecto',0,NULL,'inicio');
        INSERT OR IGNORE INTO ramas VALUES('proyecto','main',0);
        """)
    c.close()


@contextmanager
def transaccion():
    c = conectar()
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def _head(c, repo, rama):
    fila = c.execute("SELECT head FROM ramas WHERE repo=? AND nombre=?", (repo, rama)).fetchone()
    if fila is None:
        existe = c.execute("SELECT 1 FROM revisiones WHERE repo=? LIMIT 1", (repo,)).fetchone()
        raise ErrorDominio("RAMA_NO_EXISTE" if existe else "REPO_NO_EXISTE")
    return fila["head"]


def clonar(repo, rama):
    validar_textos(repo, rama)
    c = conectar()
    try:
        return {"repositorio": repo, "rama": rama, "head": _head(c, repo, rama)}
    finally:
        c.close()


def historial(repo, rama):
    validar_textos(repo, rama)
    c = conectar()
    try:
        cursor = _head(c, repo, rama)
        resultado = []
        while cursor is not None:
            fila = c.execute("SELECT * FROM revisiones WHERE repo=? AND numero=?", (repo, cursor)).fetchone()
            if fila is None:
                raise ErrorDominio("HISTORIAL_INCONSISTENTE")
            resultado.append({"numero": cursor, "mensaje": fila["mensaje"]})
            cursor = fila["padre"]
        return {"revisiones": resultado}
    finally:
        c.close()


def _registrar(c, repo, rama, mensaje):
    anterior = _head(c, repo, rama)
    siguiente = c.execute("SELECT MAX(numero)+1 FROM revisiones WHERE repo=?", (repo,)).fetchone()[0]
    c.execute("INSERT INTO revisiones VALUES(?,?,?,?)", (repo, siguiente, anterior, mensaje))
    c.execute("UPDATE ramas SET head=? WHERE repo=? AND nombre=?", (siguiente, repo, rama))
    return {"repositorio": repo, "rama": rama, "head": siguiente}


def _cerca(c, repo, rama, token):
    if type(token) is not int or token <= 0:
        raise ErrorDominio("TOKEN_OBSOLETO", "se requiere permiso")
    fila = c.execute("SELECT ultimo_token FROM cercas WHERE repo=? AND rama=?", (repo, rama)).fetchone()
    if fila and token <= fila[0]:
        raise ErrorDominio("TOKEN_OBSOLETO", f"token={token}, ultimo={fila[0]}")
    c.execute("INSERT INTO cercas VALUES(?,?,?) ON CONFLICT(repo,rama) DO UPDATE SET ultimo_token=excluded.ultimo_token",
              (repo, rama, token))

def estado_cerca(repo, rama):
    c = conectar()
    try:
        fila = c.execute("SELECT ultimo_token FROM cercas WHERE repo=? AND rama=?", (repo, rama)).fetchone()
        return fila[0] if fila else 0
    finally:
        c.close()

def modificar(operacion, uid, repo, rama, mensaje="", base=0, origen="main", *, token):
    validar_id(uid)
    validar_textos(repo, rama, mensaje if operacion != "RAMA" else None)
    if operacion == "RAMA":
        validar_textos(repo, origen)
    if base < 0:
        raise ErrorDominio("FORMATO", "base negativa")
    huella = hashlib.sha256(json.dumps([operacion, repo, rama, mensaje, base, origen], ensure_ascii=False).encode()).hexdigest()
    with transaccion() as c:
        if c.execute("SELECT 1 FROM tareas WHERE id=?", (uid,)).fetchone():
            raise ErrorDominio("ID_REUTILIZADO")
        previa = c.execute("SELECT * FROM solicitudes WHERE id=?", (uid,)).fetchone()
        if previa:
            if previa["huella"] != huella:
                raise ErrorDominio("ID_REUTILIZADO", "el ID pertenece a otra solicitud")
            return dict(json.loads(previa["respuesta"]), duplicado=True)
        _cerca(c, repo, rama, token)
        if operacion == "RAMA":
            head = _head(c, repo, origen)
            if c.execute("SELECT 1 FROM ramas WHERE repo=? AND nombre=?", (repo, rama)).fetchone():
                raise ErrorDominio("RAMA_EXISTE")
            c.execute("INSERT INTO ramas VALUES(?,?,?)", (repo, rama, head))
            resultado = {"repositorio": repo, "rama": rama, "head": head}
        else:
            actual = _head(c, repo, rama)
            if operacion == "PUSH" and actual != base:
                raise ErrorDominio("CONFLICTO", f"HEAD={actual}")
            if operacion not in ("PUSH", "PUBLICAR_AUTO"):
                raise ErrorDominio("FORMATO", "operación desconocida")
            resultado = _registrar(c, repo, rama, mensaje)
        c.execute("INSERT INTO solicitudes VALUES(?,?,?)", (uid, huella, json.dumps(resultado)))
        return dict(resultado, duplicado=False)


def _datos_tarea(fila, duplicado=False):
    return {"id": fila["id"], "estado": fila["estado"], "repositorio": fila["repo"],
            "rama": fila["rama"], "mensaje": fila["mensaje"], "head": fila["head"] or 0,
            "error": fila["error"], "duplicado": duplicado}


def _tarea(c, uid):
    fila = c.execute("SELECT * FROM tareas WHERE id=?", (uid,)).fetchone()
    if fila is None:
        raise ErrorDominio("TAREA_NO_EXISTE")
    return fila


def registrar_tarea(uid, repo, rama, mensaje):
    validar_id(uid)
    validar_textos(repo, rama, mensaje)
    with transaccion() as c:
        if c.execute("SELECT 1 FROM solicitudes WHERE id=?", (uid,)).fetchone():
            raise ErrorDominio("ID_REUTILIZADO")
        previa = c.execute("SELECT * FROM tareas WHERE id=?", (uid,)).fetchone()
        if previa:
            if (previa["repo"], previa["rama"], previa["mensaje"]) != (repo, rama, mensaje):
                raise ErrorDominio("ID_REUTILIZADO", "el ID pertenece a otra publicación")
            return _datos_tarea(previa, duplicado=True)
        _head(c, repo, rama)
        c.execute("INSERT INTO tareas(id,repo,rama,mensaje,estado) VALUES(?,?,?,?,?)", (uid, repo, rama, mensaje, "PENDIENTE"))
        c.execute("INSERT INTO outbox(id) VALUES(?)", (uid,))
        return _datos_tarea(_tarea(c, uid))


def consultar_tarea(uid):
    validar_id(uid)
    c = conectar()
    try:
        return _datos_tarea(_tarea(c, uid))
    finally:
        c.close()


def procesar_tarea(uid, *, token):
    validar_id(uid)
    with transaccion() as c:
        tarea = _tarea(c, uid)
        if tarea["estado"] != "PENDIENTE":
            return _datos_tarea(tarea, duplicado=True)
        _cerca(c, tarea["repo"], tarea["rama"], token)
        try:
            resultado = _registrar(c, tarea["repo"], tarea["rama"], tarea["mensaje"])
            c.execute("UPDATE tareas SET estado='COMPLETADA',head=? WHERE id=?", (resultado["head"], uid))
        except ErrorDominio as e:
            c.execute("UPDATE tareas SET estado='ERROR',error=? WHERE id=?", (str(e), uid))
        return _datos_tarea(_tarea(c, uid))


def outbox_pendientes():
    c = conectar()
    try:
        return [r["id"] for r in c.execute(
            "SELECT id FROM outbox WHERE enviado=0 ORDER BY rowid LIMIT 100")]
    finally:
        c.close()


def outbox_confirmar(uid):
    validar_id(uid)
    with transaccion() as c:
        if not c.execute("SELECT 1 FROM outbox WHERE id=?", (uid,)).fetchone():
            raise ErrorDominio("TAREA_NO_EXISTE")
        c.execute("UPDATE outbox SET enviado=1 WHERE id=?", (uid,))
