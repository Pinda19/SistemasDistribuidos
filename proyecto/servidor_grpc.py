"""Contrato de semana11 ampliado con tareas; SQLite sobre volumen persistente."""
import os
import signal
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import grpc
import dominio
import operaciones
import servicio_pb2 as pb
import servicio_pb2_grpc as rpc


class RepoSync(rpc.RepoSyncServicer):
    def ejecutar(self, context, funcion, respuesta):
        try:
            return respuesta(**funcion())
        except dominio.ErrorDominio as e:
            if e.codigo == "FORMATO":
                codigo = grpc.StatusCode.INVALID_ARGUMENT
            elif e.codigo.endswith("NO_EXISTE"):
                codigo = grpc.StatusCode.NOT_FOUND
            elif e.codigo in ("CONFLICTO", "RAMA_EXISTE", "ID_REUTILIZADO"):
                codigo = grpc.StatusCode.ALREADY_EXISTS
            elif e.codigo in ("TOKEN_OBSOLETO", "COORDINADOR_NO_DISPONIBLE", "COORDINADOR_OCUPADO", "VALIDADOR_NO_DISPONIBLE"):
                codigo = grpc.StatusCode.UNAVAILABLE
            else:
                codigo = grpc.StatusCode.FAILED_PRECONDITION
            context.abort(codigo, str(e))
        except sqlite3.Error:
            context.abort(grpc.StatusCode.UNAVAILABLE, "ALMACENAMIENTO_NO_DISPONIBLE")

    def Clonar(self, r, c):
        return self.ejecutar(c, lambda: dominio.clonar(r.repo, r.rama), pb.EstadoRamaRespuesta)

    def Historial(self, r, c):
        return self.ejecutar(c, lambda: dominio.historial(r.repo, r.rama), pb.HistorialRespuesta)

    def Rama(self, r, c):
        return self.ejecutar(c, lambda: operaciones.modificar("RAMA", r.id_solicitud, r.repo, r.nueva, origen=r.origen), pb.EstadoRamaRespuesta)

    def Push(self, r, c):
        return self.ejecutar(c, lambda: operaciones.modificar("PUSH", r.id_solicitud, r.repo, r.rama, r.mensaje, r.base), pb.EstadoRamaRespuesta)

    def PublicarAuto(self, r, c):
        return self.ejecutar(c, lambda: operaciones.modificar("PUBLICAR_AUTO", r.id_solicitud, r.repo, r.rama, r.mensaje), pb.EstadoRamaRespuesta)

    def RegistrarTarea(self, r, c):
        return self.ejecutar(c, lambda: dominio.registrar_tarea(r.id, r.repo, r.rama, r.mensaje), pb.TareaRespuesta)

    def ConsultarTarea(self, r, c):
        return self.ejecutar(c, lambda: dominio.consultar_tarea(r.id), pb.TareaRespuesta)

    def OutboxPendientes(self, r, c):
        return self.ejecutar(c, lambda: {"ids": dominio.outbox_pendientes()}, pb.OutboxIds)

    def OutboxConfirmar(self, r, c):
        def confirmar():
            dominio.outbox_confirmar(r.id)
            return {}
        return self.ejecutar(c, confirmar, pb.Vacio)

    def ProcesarTarea(self, r, c):
        resultado = self.ejecutar(c, lambda: operaciones.procesar(r.id), pb.TareaRespuesta)
        print(f"[grpc] tarea={r.id} estado={resultado.estado} head={resultado.head} duplicado={resultado.duplicado}", flush=True)
        return resultado


def main():
    import participante
    from repositorio_pyro import Repositorio
    from nombres_pyro import publicar
    participante.iniciar_hilo("repositorio", int(os.getenv("PARTICIPANTE_PORT", "8090")))
    daemon = publicar(Repositorio(), "repositorio")
    server = grpc.server(ThreadPoolExecutor(max_workers=12))
    rpc.add_RepoSyncServicer_to_server(RepoSync(), server)
    puerto = os.getenv("GRPC_PORT", "50051")
    if not server.add_insecure_port("0.0.0.0:" + puerto):
        raise RuntimeError("No se pudo abrir el puerto gRPC")
    server.start()
    signal.signal(signal.SIGTERM, lambda *_: server.stop(1))
    print(f"[grpc] listo puerto={puerto}, base={dominio.BASE_DATOS}", flush=True)
    server.wait_for_termination()


if __name__ == "__main__":
    main()
