"""Outbox transaccional: publicación al menos una vez, confirmación durable posterior."""
import os
import time
import grpc
import servicio_pb2 as pb
import servicio_pb2_grpc as rpc
import mensajeria

DESTINO = os.getenv("GRPC_HOST", "grpc") + ":" + os.getenv("GRPC_PORT", "50051")
PAUSA_CONFIRMAR = float(os.getenv("PAUSA_CONFIRMAR", "0"))

def main():
    while True:
        try:
            with grpc.insecure_channel(DESTINO) as canal:
                stub = rpc.RepoSyncStub(canal)
                ids = stub.OutboxPendientes(pb.Vacio(), timeout=2).ids
                for uid in ids:
                    mensajeria.publicar(uid)  # publisher confirm, puede lanzar excepción
                    print(f"[relay] publicado id={uid}; confirm del broker", flush=True)
                    if PAUSA_CONFIRMAR:
                        time.sleep(PAUSA_CONFIRMAR)  # punto de falla opcional tras confirm
                    stub.OutboxConfirmar(pb.TareaId(id=uid), timeout=2)
                    print(f"[relay] outbox confirmado id={uid}", flush=True)
        except Exception as e:
            # No marcar enviado cuando falta confirm/resultado. Repetir mismo ID.
            print(f"[relay] pendiente, reintento: {type(e).__name__}: {e}", flush=True)
        time.sleep(1)

if __name__ == "__main__":
    main()
