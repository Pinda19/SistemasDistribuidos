"""Puerta REST sin estado: consultas/escrituras gRPC y publicaciones por cola."""
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path as Ruta

import grpc
from fastapi import FastAPI, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field
import servicio_pb2 as pb
import servicio_pb2_grpc as rpc

REPLICA = os.getenv("REPLICA", socket.gethostname())
DESTINO = os.getenv("GRPC_HOST", "grpc") + ":" + os.getenv("GRPC_PORT", "50051")
DEADLINE = float(os.getenv("GRPC_DEADLINE", "1.5"))
PUBLICACION_TIMEOUT = float(os.getenv("PUBLICACION_TIMEOUT", "4"))
PATRON = r"^[A-Za-z0-9_-]{1,30}$"
PATRON_ID = r"^[A-Za-z0-9_.:-]{1,80}$"
REPO = Path(pattern=PATRON)
RAMA = Path(pattern=PATRON)
app = FastAPI(title="RepoSync — Evaluación 5", version="5.0")


class Solicitud(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id_solicitud: str = Field(default_factory=lambda: uuid.uuid4().hex, pattern=PATRON_ID)


class Commit(Solicitud):
    base: int = Field(ge=0, le=9223372036854775807)
    mensaje: str = Field(min_length=1, max_length=200)


class Publicacion(Solicitud):
    mensaje: str = Field(min_length=1, max_length=200)


class NuevaRama(Solicitud):
    nueva: str = Field(pattern=PATRON)
    origen: str = Field(default="main", pattern=PATRON)


@app.middleware("http")
async def metadatos(request, call_next):
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    respuesta.headers["X-Replica"] = REPLICA
    respuesta.headers["X-Tiempo-ms"] = f"{(time.perf_counter()-inicio)*1000:.2f}"
    return respuesta


def llamar(nombre, mensaje):
    try:
        # Cada petición resuelve el servicio; una recreación no deja una conexión fija rota.
        with grpc.insecure_channel(DESTINO) as canal:
            return getattr(rpc.RepoSyncStub(canal), nombre)(mensaje, timeout=DEADLINE)
    except grpc.RpcError as e:
        codigo = {grpc.StatusCode.DEADLINE_EXCEEDED: 504,
                  grpc.StatusCode.UNAVAILABLE: 503,
                  grpc.StatusCode.INVALID_ARGUMENT: 422,
                  grpc.StatusCode.NOT_FOUND: 404,
                  grpc.StatusCode.ALREADY_EXISTS: 409,
                  grpc.StatusCode.FAILED_PRECONDITION: 409}.get(e.code(), 502)
        raise HTTPException(codigo, {"error": e.code().name, "detalle": e.details(), "replica": REPLICA})


def estado(r):
    return {"repositorio": r.repositorio, "rama": r.rama, "head": r.head,
            "duplicado": r.duplicado, "replica": REPLICA}


def tarea(r):
    return {"id": r.id, "estado": r.estado, "repositorio": r.repositorio,
            "rama": r.rama, "mensaje": r.mensaje,
            "resultado": {"head": r.head} if r.estado == "COMPLETADA" else None,
            "error": r.error or None, "duplicado": r.duplicado, "replica": REPLICA}


@app.get("/")
def inicio():
    return {"servicio": "RepoSync", "documentacion": "/docs", "replica": REPLICA}


@app.get("/salud")
def salud():
    return {"estado": "ok", "replica": REPLICA, "deadline_grpc_segundos": DEADLINE}


@app.get("/repos/{repo}/ramas/{rama}")
def consultar(repo: str = REPO, rama: str = RAMA):
    return estado(llamar("Clonar", pb.ClonarSolicitud(repo=repo, rama=rama)))


@app.get("/repos/{repo}/ramas/{rama}/historial")
def historial(repo: str = REPO, rama: str = RAMA):
    r = llamar("Historial", pb.HistorialSolicitud(repo=repo, rama=rama))
    return {"revisiones": [{"numero": x.numero, "mensaje": x.mensaje} for x in r.revisiones], "replica": REPLICA}


@app.post("/repos/{repo}/ramas", status_code=201)
def crear_rama(datos: NuevaRama, repo: str = REPO):
    r = llamar("Rama", pb.RamaSolicitud(id_solicitud=datos.id_solicitud, repo=repo, nueva=datos.nueva, origen=datos.origen))
    return dict(estado(r), id_solicitud=datos.id_solicitud)


@app.post("/repos/{repo}/ramas/{rama}/commits", status_code=201)
def commit(datos: Commit, repo: str = REPO, rama: str = RAMA):
    r = llamar("Push", pb.PushSolicitud(id_solicitud=datos.id_solicitud, repo=repo, rama=rama, base=datos.base, mensaje=datos.mensaje))
    return dict(estado(r), id_solicitud=datos.id_solicitud)


@app.post("/repos/{repo}/ramas/{rama}/publicaciones", status_code=202)
def publicar(datos: Publicacion, respuesta: Response, repo: str = REPO, rama: str = RAMA):
    r = llamar("RegistrarTarea", pb.RegistroTareaSolicitud(id=datos.id_solicitud, repo=repo, rama=rama, mensaje=datos.mensaje))
    if r.estado == "PENDIENTE":
        # Un proceso aislado permite cortar también la espera de publisher confirm.
        # Al vencer el plazo se mata el proceso, sin hilos AMQP abandonados.
        try:
            resultado = subprocess.run([sys.executable, str(Ruta(__file__).with_name("mensajeria.py"))],
                input=json.dumps({"id": r.id}), capture_output=True, text=True,
                timeout=PUBLICACION_TIMEOUT, check=False)
            if resultado.returncode != 0:
                raise OSError("publicación sin confirmar")
        except (OSError, subprocess.TimeoutExpired):
            raise HTTPException(503, {"error": "ENVIO_NO_CONFIRMADO", "id": r.id,
                "detalle": "Reintente el mismo ID y contenido; pudo haberse publicado.", "replica": REPLICA})
    respuesta.headers["Location"] = "/tareas/" + r.id
    return dict(tarea(r), consulta="/tareas/" + r.id, envio_confirmado=r.estado == "PENDIENTE")


@app.get("/tareas/{uid}")
def consultar_tarea(uid: str = Path(pattern=PATRON_ID)):
    return tarea(llamar("ConsultarTarea", pb.TareaId(id=uid)))
